# -*- coding: utf-8 -*-
"""Rocket Growth inbound shipments (v0.7.0). Headless; no UI and no Coupang API calls.

Shipments (입고 건) and their items live in their own tables. The legacy ``inbounds``
ledger is never modified or converted: its ``inbound_date`` keeps its original meaning
and is never treated as an expected arrival date.

Nothing here invents data. Shipment numbers, centers, statuses and box rules are
stored only as entered or imported. Expected box counts are derived values and never
replace a box count the user entered. Planned inbound quantities are reported apart from
the inventory screen's manual "입고중" value and are never added to sellable stock.
"""
import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
STATUSES = ('입고 예정', '입고 진행', '입고 완료', '입고 취소')
OPEN_STATUSES = ('입고 예정', '입고 진행')
# Status text seen in real WING inbound exports, mapped to this app's statuses.
# Add only values confirmed in actual files; unknown text stays an error instead of a guess.
WING_STATUSES = {
    '입고생성완료': '입고 예정',  # WING: 입고 요청 생성 완료(아직 센터 도착 전), 2026-12-03 실제 파일 확인
}
SOURCES = ('manual', 'file', 'api')
SOURCE_LABELS = {'manual': '수동 입력', 'file': '파일 가져오기', 'api': 'API'}
HEADER_FIELDS = ('shipment_no', 'center', 'expected_date', 'arrived_date', 'status', 'needs_review', 'box_count', 'memo')
ITEM_FIELDS = ('product_name', 'model', 'option_id', 'planned_qty', 'confirmed_qty', 'units_per_box', 'actual_boxes', 'memo')
NUMBER_PATTERN = re.compile(r'^[0-9A-Za-z][0-9A-Za-z_-]*$')


def ensure_schema(conn):
    """Additive and idempotent. Never alters or rewrites existing tables."""
    conn.execute('''CREATE TABLE IF NOT EXISTS inbound_shipments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        shipment_no TEXT,
        center TEXT NOT NULL DEFAULT '',
        expected_date TEXT,
        arrived_date TEXT,
        status TEXT NOT NULL DEFAULT '입고 예정'
            CHECK(status IN ('입고 예정','입고 진행','입고 완료','입고 취소')),
        needs_review INTEGER NOT NULL DEFAULT 0 CHECK(needs_review IN (0,1)),
        box_count INTEGER CHECK(box_count IS NULL OR box_count >= 0),
        memo TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'manual' CHECK(source IN ('manual','file','api')),
        source_ref TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)''')
    conn.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_inbound_shipments_no
        ON inbound_shipments(shipment_no) WHERE shipment_no IS NOT NULL''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_inbound_shipments_expected ON inbound_shipments(expected_date)')
    conn.execute('''CREATE TABLE IF NOT EXISTS inbound_items(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        shipment_id INTEGER NOT NULL REFERENCES inbound_shipments(id) ON DELETE CASCADE,
        product_name TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL DEFAULT '',
        option_id TEXT NOT NULL DEFAULT '',
        planned_qty INTEGER CHECK(planned_qty IS NULL OR planned_qty >= 0),
        confirmed_qty INTEGER CHECK(confirmed_qty IS NULL OR confirmed_qty >= 0),
        units_per_box INTEGER CHECK(units_per_box IS NULL OR units_per_box >= 1),
        actual_boxes INTEGER CHECK(actual_boxes IS NULL OR actual_boxes >= 0),
        memo TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_inbound_items_shipment ON inbound_items(shipment_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_inbound_items_option ON inbound_items(option_id)')
    conn.execute('''CREATE TABLE IF NOT EXISTS inbound_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        shipment_id INTEGER NOT NULL,
        field TEXT NOT NULL,
        old_value TEXT,
        new_value TEXT,
        source TEXT NOT NULL DEFAULT 'manual',
        changed_at TEXT NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_inbound_events_shipment ON inbound_events(shipment_id)')
    conn.execute('''CREATE TABLE IF NOT EXISTS inbound_pack_rules(
        model TEXT PRIMARY KEY,
        units_per_box INTEGER NOT NULL CHECK(units_per_box >= 1),
        memo TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL)''')


def now_kst():
    return datetime.now(KST)


def today_kst():
    return now_kst().date()


def stamp():
    return now_kst().isoformat(timespec='seconds')


# ---------------------------------------------------------------- normalizers

def text(value):
    return '' if value is None else str(value).strip()


def shipment_number(value):
    """Keep long Coupang numbers as exact strings. Reject Excel float/exponent damage."""
    if value is None:
        return None
    if isinstance(value, (float, bool)) or (isinstance(value, int) and len(str(abs(value))) > 15):
        raise ValueError('입고번호가 숫자(소수)로 저장되어 자릿수가 손실됐을 수 있습니다. 파일에서 입고번호 열을 텍스트로 바꾸세요.')
    raw = re.sub(r'\s+', '', str(value))
    if not raw:
        return None
    if re.fullmatch(r'[+-]?\d+(?:\.\d+)?[eE][+-]?\d+', raw):
        raise ValueError('입고번호 형식 오류: 지수표기는 허용하지 않습니다. Excel 열을 텍스트로 지정하세요.')
    if re.fullmatch(r'\d+\.0+', raw):
        raw = raw.split('.')[0]
    if not NUMBER_PATTERN.fullmatch(raw):
        raise ValueError(f'입고번호 형식을 확인하세요: {raw}')
    return raw


def iso_date(value, name='날짜'):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    match = re.fullmatch(r'(\d{4})[-./](\d{1,2})[-./](\d{1,2})\.?', raw) or re.fullmatch(r'(\d{4})(\d{2})(\d{2})', raw)
    if not match:
        raise ValueError(f'{name} 형식을 확인하세요(예: 2026-12-10): {raw}')
    try:
        return date(*map(int, match.groups())).isoformat()
    except ValueError:
        raise ValueError(f'존재하지 않는 {name}입니다: {raw}') from None


def whole(value, name, minimum=0):
    """None stays None (미입력). Zero stays zero."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f'{name}은(는) 숫자로 입력하세요.')
    try:
        number = float(str(value).replace(',', '').strip())
    except ValueError:
        raise ValueError(f'{name}은(는) 숫자로 입력하세요: {value}') from None
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f'{name}은(는) 정수로 입력하세요: {value}')
    if number < minimum:
        raise ValueError(f'{name}은(는) {minimum} 이상이어야 합니다: {value}')
    return int(number)


def flag(value):
    if isinstance(value, str):
        return 1 if value.strip().lower() in ('1', 'true', 'y', 'yes', '예', '확인 필요') else 0
    return 1 if value else 0


def expected_boxes(quantity, per_box):
    """Ceiling of quantity / units per box. Unknown inputs stay unknown."""
    if quantity is None or not per_box:
        return None
    return math.ceil(quantity / per_box)


# ---------------------------------------------------------------- validation

def status_value(raw):
    """App status for raw text: exact status, the same without spaces (입고예정), or a known WING status."""
    value = text(raw)
    if not value:
        return '입고 예정'
    compact = value.replace(' ', '')
    for status in STATUSES:
        if compact == status.replace(' ', ''):
            return status
    if compact in WING_STATUSES:
        return WING_STATUSES[compact]
    raise ValueError(f'입고 상태를 확인하세요: {value} (사용 가능: {", ".join(STATUSES + tuple(WING_STATUSES))})')


def clean_header(payload):
    status = status_value(payload.get('status'))
    return {
        'shipment_no': shipment_number(payload.get('shipment_no')),
        'center': text(payload.get('center')),
        'expected_date': iso_date(payload.get('expected_date'), '도착예정일'),
        'arrived_date': iso_date(payload.get('arrived_date'), '실제 입고일'),
        'status': status,
        'needs_review': flag(payload.get('needs_review')),
        'box_count': whole(payload.get('box_count'), '박스 수'),
        'memo': text(payload.get('memo')),
    }


def clean_item(item, position):
    label = f'{position}번째 품목'
    cleaned = {
        'id': whole(item.get('id'), label + ' 번호', 1),
        'product_name': text(item.get('product_name')),
        'model': text(item.get('model')),
        'option_id': text(item.get('option_id')),
        'planned_qty': whole(item.get('planned_qty'), label + ' 입고 예정 수량'),
        'confirmed_qty': whole(item.get('confirmed_qty'), label + ' 실제 확인 수량'),
        'units_per_box': whole(item.get('units_per_box'), label + ' 박스당 수량', 1),
        'actual_boxes': whole(item.get('actual_boxes'), label + ' 실제 박스 수'),
        'memo': text(item.get('memo')),
    }
    if cleaned['option_id'] and not re.fullmatch(r'\d+', cleaned['option_id']):
        raise ValueError(f'{label}의 옵션 ID는 숫자여야 합니다: {cleaned["option_id"]}')
    if not (cleaned['product_name'] or cleaned['model'] or cleaned['option_id']):
        raise ValueError(f'{label}에 상품명·모델명·옵션 ID 중 하나를 입력하세요.')
    return cleaned


def clean_items(items):
    if not isinstance(items, list):
        raise ValueError('입고 상품 목록을 확인하세요.')
    cleaned = [clean_item(item or {}, i + 1) for i, item in enumerate(items)]
    seen = {}
    for item in cleaned:
        key = ('option', item['option_id']) if item['option_id'] else ('model', item['model'], item['product_name'])
        if key in seen:
            raise ValueError(f'같은 입고 건에 같은 상품이 두 번 있습니다: {item["option_id"] or item["model"] or item["product_name"]}')
        seen[key] = True
    return cleaned


def duplicate_of(conn, shipment_no, own_id=None):
    if not shipment_no:
        return None
    row = conn.execute('SELECT id FROM inbound_shipments WHERE shipment_no=?', (shipment_no,)).fetchone()
    if row and row[0] != own_id:
        return row[0]
    return None


# ---------------------------------------------------------------- catalog

def catalog(conn):
    """option_id -> exact product identity. Never matches by name similarity."""
    rows = conn.execute('''SELECT option_id, product_name, option_name, model, fulfillment_type FROM products
                           WHERE COALESCE(TRIM(option_id),'')<>'' ORDER BY id''').fetchall()
    mapped = {r[0]: r[1] for r in conn.execute("SELECT option_id, model FROM option_model_map WHERE COALESCE(TRIM(model),'')<>''")}
    result = {}
    for oid, name, option_name, model, fulfillment in rows:
        oid = str(oid).strip()
        entry = result.setdefault(oid, {'names': [], 'models': set(), 'rocket': False})
        label = ' '.join(x for x in (text(name), text(option_name)) if x)
        if label and label not in entry['names']:
            entry['names'].append(label)
        if text(model):
            entry['models'].add(text(model))
        entry['rocket'] = entry['rocket'] or fulfillment == '로켓그로스'
    for oid, entry in result.items():
        if not entry['models'] and text(mapped.get(oid)):
            entry['models'].add(text(mapped[oid]))
        entry['model'] = next(iter(entry['models'])) if len(entry['models']) == 1 else ''
        entry['name'] = entry['names'][0] if len(entry['names']) == 1 else ''
    return result


def fill_from_catalog(item, known):
    """Fill only blank fields, from an exact option ID match with one unambiguous value."""
    entry = known.get(item['option_id']) if item['option_id'] else None
    if not entry:
        return item
    if not item['model'] and entry['model']:
        item['model'] = entry['model']
    if not item['product_name'] and entry['name']:
        item['product_name'] = entry['name']
    return item


# ---------------------------------------------------------------- reads

def pack_rules(conn):
    return {r[0]: r[1] for r in conn.execute('SELECT model, units_per_box FROM inbound_pack_rules')}


def fingerprint(header, items):
    payload = {'header': dict(header), 'items': [dict(i) for i in items]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def _rows(conn, sql, args=()):
    cur = conn.execute(sql, args)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def shipment_version(conn, shipment_id):
    header = _rows(conn, 'SELECT * FROM inbound_shipments WHERE id=?', (shipment_id,))
    if not header:
        return None
    items = _rows(conn, 'SELECT * FROM inbound_items WHERE shipment_id=? ORDER BY id', (shipment_id,))
    return fingerprint(header[0], items)


def describe(header, items, rules, known, today, duplicates=()):
    """Derived values and checks. Reports only; never changes stored status."""
    day = today.isoformat()
    open_ = header['status'] in OPEN_STATUSES
    detailed = []
    for raw in items:
        item = dict(raw)
        per_box = item['units_per_box'] or rules.get(item['model'])
        item['effective_units_per_box'] = per_box
        item['units_source'] = '품목 지정' if item['units_per_box'] else ('모델 기준' if per_box else '미등록')
        item['expected_boxes'] = expected_boxes(item['planned_qty'], per_box)
        entry = known.get(item['option_id']) if item['option_id'] else None
        item['option_state'] = '미입력' if not item['option_id'] else ('확인됨' if entry else '미확인')
        item['model_conflict'] = bool(entry and item['model'] and entry['models'] and item['model'] not in entry['models'])
        item['quantity_gap'] = (item['confirmed_qty'] - item['planned_qty']
                                if item['confirmed_qty'] is not None and item['planned_qty'] is not None else None)
        detailed.append(item)
    planned = [i['planned_qty'] for i in detailed]
    boxes = [i['expected_boxes'] for i in detailed]
    checks = []
    if header['needs_review']:
        checks.append('확인 필요 표시')
    if header['status'] != '입고 취소':
        if open_ and header['expected_date'] and header['expected_date'] < day:
            checks.append('예정일 경과')
        if open_ and not header['expected_date']:
            checks.append('도착예정일 미지정')
        if not header['center']:
            checks.append('센터 미등록')
        if not detailed:
            checks.append('품목 없음')
        if any(q is None for q in planned):
            checks.append('수량 미입력')
        if any(i['option_state'] != '확인됨' for i in detailed):
            checks.append('옵션 ID 미확인')
        if any(i['model_conflict'] for i in detailed):
            checks.append('옵션·모델 불일치')
        if any(i['quantity_gap'] not in (None, 0) for i in detailed):
            checks.append('예정·확인 수량 차이')
        if header['shipment_no'] and header['shipment_no'] in duplicates:
            checks.append('중복 입고번호')
    result = dict(header)
    result.update(
        items=detailed,
        item_count=len(detailed),
        planned_total=sum(q for q in planned if q is not None) if detailed else None,
        planned_complete=bool(detailed) and all(q is not None for q in planned),
        confirmed_total=(sum(i['confirmed_qty'] for i in detailed)
                         if detailed and all(i['confirmed_qty'] is not None for i in detailed) else None),
        expected_boxes=sum(b for b in boxes if b is not None) if any(b is not None for b in boxes) else None,
        expected_boxes_complete=bool(detailed) and all(b is not None for b in boxes),
        models=list(dict.fromkeys(i['model'] for i in detailed if i['model'])),
        option_ids=[i['option_id'] for i in detailed if i['option_id']],
        overdue='예정일 경과' in checks,
        checks=checks,
        attention=bool(checks),
        source_label=SOURCE_LABELS.get(header['source'], header['source']),
    )
    return result


def list_shipments(conn, today=None):
    today = today or today_kst()
    rules, known = pack_rules(conn), catalog(conn)
    headers = _rows(conn, 'SELECT * FROM inbound_shipments ORDER BY COALESCE(expected_date, \'9999-12-31\'), id')
    items = {}
    for item in _rows(conn, 'SELECT * FROM inbound_items ORDER BY shipment_id, id'):
        items.setdefault(item['shipment_id'], []).append(item)
    numbers = [h['shipment_no'] for h in headers if h['shipment_no']]
    duplicates = {n for n in numbers if numbers.count(n) > 1}
    result = []
    for header in headers:
        own = items.get(header['id'], [])
        row = describe(header, own, rules, known, today, duplicates)
        row['_version'] = fingerprint(header, own)
        result.append(row)
    return result


def week_range(today):
    start = today - timedelta(days=(today.weekday() + 1) % 7)  # Sunday-first, like the calendar
    return start, start + timedelta(days=6)


def summary(shipments, today=None):
    today = today or today_kst()
    day = today.isoformat()
    week_start, week_end = (d.isoformat() for d in week_range(today))
    scheduled = [s for s in shipments if s['status'] in OPEN_STATUSES]
    today_rows = [s for s in scheduled if s['expected_date'] == day]
    week_rows = [s for s in scheduled if s['expected_date'] and week_start <= s['expected_date'] <= week_end]
    centers = {}
    for s in week_rows:
        key = s['center'] or '센터 미확인'
        entry = centers.setdefault(key, {'center': key, 'count': 0, 'quantity': 0})
        entry['count'] += 1
        entry['quantity'] += s['planned_total'] or 0
    return {
        'today': day, 'week_start': week_start, 'week_end': week_end,
        'today_count': len(today_rows), 'today_quantity': sum(s['planned_total'] or 0 for s in today_rows),
        'week_count': len(week_rows), 'week_quantity': sum(s['planned_total'] or 0 for s in week_rows),
        'week_centers': sorted(centers.values(), key=lambda c: (c['center'] == '센터 미확인', c['center'])),
        'in_progress': sum(s['status'] == '입고 진행' for s in shipments),
        'overdue': sum(s['overdue'] for s in shipments),
        'attention': sum(s['attention'] for s in shipments),
        'undated': sum(1 for s in scheduled if not s['expected_date']),
        'incomplete_quantity': sum(1 for s in week_rows + today_rows if not s['planned_complete']),
    }


def events(conn, shipment_id):
    return _rows(conn, 'SELECT * FROM inbound_events WHERE shipment_id=? ORDER BY id DESC', (shipment_id,))


# ---------------------------------------------------------------- writes

def _event(conn, shipment_id, field, old, new, source, when):
    conn.execute('INSERT INTO inbound_events(shipment_id,field,old_value,new_value,source,changed_at) VALUES (?,?,?,?,?,?)',
                 (shipment_id, field, None if old is None else str(old), None if new is None else str(new), source, when))


def _insert_item(conn, shipment_id, item, when):
    conn.execute('''INSERT INTO inbound_items(shipment_id,product_name,model,option_id,planned_qty,confirmed_qty,
                    units_per_box,actual_boxes,memo,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                 (shipment_id, *[item[k] for k in ITEM_FIELDS], when, when))


def create(conn, payload, source='manual', source_ref=''):
    if source not in SOURCES:
        raise ValueError('자료 출처를 확인하세요.')
    header = clean_header(payload)
    items = clean_items(payload.get('items') or [])
    existing = duplicate_of(conn, header['shipment_no'])
    if existing:
        raise ValueError(f'입고번호 {header["shipment_no"]}는 이미 등록된 입고 건(#{existing})입니다. 기존 건을 수정하세요.')
    known, when = catalog(conn), stamp()
    cur = conn.execute('''INSERT INTO inbound_shipments(shipment_no,center,expected_date,arrived_date,status,needs_review,
                          box_count,memo,source,source_ref,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (*[header[k] for k in HEADER_FIELDS], source, text(source_ref), when, when))
    shipment_id = cur.lastrowid
    for item in items:
        _insert_item(conn, shipment_id, fill_from_catalog(item, known), when)
    _event(conn, shipment_id, 'created', None, header['status'], source, when)
    return shipment_id


def update(conn, shipment_id, payload, version, source='manual'):
    current = _rows(conn, 'SELECT * FROM inbound_shipments WHERE id=?', (shipment_id,))
    if not current:
        raise ValueError('입고 건을 찾을 수 없습니다. 새로고침하세요.')
    if shipment_version(conn, shipment_id) != version:
        raise ValueError('다른 창에서 이 입고 건이 변경됐습니다. 창을 닫고 다시 열어 수정하세요.')
    old = current[0]
    header = clean_header(payload)
    items = clean_items(payload.get('items') or [])
    existing = duplicate_of(conn, header['shipment_no'], shipment_id)
    if existing:
        raise ValueError(f'입고번호 {header["shipment_no"]}는 다른 입고 건(#{existing})에 이미 등록되어 있습니다.')
    known, when = catalog(conn), stamp()
    changed = {k: header[k] for k in HEADER_FIELDS if header[k] != old[k]}
    for field, value in changed.items():
        _event(conn, shipment_id, field, old[field], value, source, when)
    stored = {i['id']: i for i in _rows(conn, 'SELECT * FROM inbound_items WHERE shipment_id=?', (shipment_id,))}
    kept = set()
    for item in items:
        item = fill_from_catalog(item, known)
        if item['id'] is not None:
            if item['id'] not in stored:
                raise ValueError('이 입고 건에 없는 품목입니다. 새로고침하세요.')
            kept.add(item['id'])
            before = stored[item['id']]
            diff = {k: item[k] for k in ITEM_FIELDS if item[k] != before[k]}
            if diff:
                conn.execute('UPDATE inbound_items SET ' + ','.join(k + '=?' for k in diff) + ',updated_at=? WHERE id=?',
                             (*diff.values(), when, item['id']))
                for k, v in diff.items():
                    _event(conn, shipment_id, f'item:{item["id"]}:{k}', before[k], v, source, when)
        else:
            _insert_item(conn, shipment_id, item, when)
            _event(conn, shipment_id, 'item_added', None, item['option_id'] or item['model'] or item['product_name'], source, when)
    for item_id, before in stored.items():
        if item_id not in kept:
            conn.execute('DELETE FROM inbound_items WHERE id=?', (item_id,))
            _event(conn, shipment_id, 'item_removed', before['option_id'] or before['model'] or before['product_name'], None, source, when)
    conn.execute('UPDATE inbound_shipments SET ' + ','.join(k + '=?' for k in HEADER_FIELDS) + ',updated_at=? WHERE id=?',
                 (*[header[k] for k in HEADER_FIELDS], when, shipment_id))
    return {'id': shipment_id, 'changed': sorted(changed)}


def set_status(conn, targets, status, arrived_date=None, source='manual'):
    """Bulk status change chosen by the user. All-or-nothing: any stale or missing row aborts the whole call.
    arrived_date only fills a blank 실제 입고일 when marking 입고 완료; an entered date is never overwritten."""
    status = status_value(status)
    arrived = iso_date(arrived_date, '실제 입고일') if text(arrived_date) else None
    if arrived and status != '입고 완료':
        raise ValueError('실제 입고일은 입고 완료로 바꿀 때만 입력할 수 있습니다.')
    if not targets:
        raise ValueError('상태를 바꿀 입고 건을 선택하세요.')
    ids = []
    for target in targets:
        shipment_id = int(target.get('id') or 0)
        if shipment_id in ids:
            raise ValueError('같은 입고 건이 두 번 선택됐습니다. 새로고침하세요.')
        if shipment_version(conn, shipment_id) != target.get('_version'):
            raise ValueError('선택한 입고 건 중 다른 창에서 변경됐거나 삭제된 건이 있습니다. 새로고침 후 다시 선택하세요.')
        ids.append(shipment_id)
    when, changed, unchanged, dated = stamp(), [], [], []
    for shipment_id in ids:
        old = _rows(conn, 'SELECT status, arrived_date FROM inbound_shipments WHERE id=?', (shipment_id,))[0]
        updates = {}
        if old['status'] != status:
            updates['status'] = status
        if arrived and not old['arrived_date']:
            updates['arrived_date'] = arrived
            dated.append(shipment_id)
        if not updates:
            unchanged.append(shipment_id)
            continue
        for field, value in updates.items():
            _event(conn, shipment_id, field, old[field], value, source, when)
        conn.execute('UPDATE inbound_shipments SET ' + ','.join(k + '=?' for k in updates) + ',updated_at=? WHERE id=?',
                     (*updates.values(), when, shipment_id))
        changed.append(shipment_id)
    return {'status': status, 'changed': changed, 'unchanged': unchanged, 'arrived_filled': dated}


def delete(conn, shipment_id, version):
    if shipment_version(conn, shipment_id) != version:
        raise ValueError('입고 건이 변경됐거나 없습니다. 새로고침하세요.')
    conn.execute('DELETE FROM inbound_items WHERE shipment_id=?', (shipment_id,))
    conn.execute('DELETE FROM inbound_shipments WHERE id=?', (shipment_id,))
    _event(conn, shipment_id, 'deleted', None, None, 'manual', stamp())


def save_rule(conn, model, units, memo=''):
    model = text(model)
    if not model:
        raise ValueError('모델명을 입력하세요.')
    units = whole(units, '박스당 포장 수량', 1)
    if units is None:
        raise ValueError('박스당 포장 수량을 입력하세요.')
    conn.execute('''INSERT INTO inbound_pack_rules(model,units_per_box,memo,updated_at) VALUES (?,?,?,?)
                    ON CONFLICT(model) DO UPDATE SET units_per_box=excluded.units_per_box,memo=excluded.memo,
                    updated_at=excluded.updated_at''', (model, units, text(memo), stamp()))


def delete_rule(conn, model):
    conn.execute('DELETE FROM inbound_pack_rules WHERE model=?', (text(model),))


def rules(conn):
    return _rows(conn, 'SELECT * FROM inbound_pack_rules ORDER BY model')


# ---------------------------------------------------------------- history and inventory

def history(conn):
    """Legacy ledger rows and completed shipment items, each with its own date meaning."""
    rows = []
    for r in _rows(conn, 'SELECT * FROM inbounds ORDER BY inbound_date DESC, id DESC'):
        rows.append({'key': 'legacy:%s' % r['id'], 'record_type': '기존 수동 입고 기록', 'date': r['inbound_date'],
                     'date_kind': '기존 입고일', 'model': r['model'], 'product_name': '', 'option_id': '',
                     'quantity': r['quantity'], 'category': r['category'], 'memo': r['memo'], 'shipment_no': '',
                     'center': '', 'legacy_id': r['id']})
    shipments = _rows(conn, "SELECT * FROM inbound_shipments WHERE status='입고 완료'")
    by_id = {s['id']: s for s in shipments}
    if by_id:
        marks = ','.join('?' for _ in by_id)
        for item in _rows(conn, f'SELECT * FROM inbound_items WHERE shipment_id IN ({marks}) ORDER BY id', tuple(by_id)):
            s = by_id[item['shipment_id']]
            quantity = item['confirmed_qty'] if item['confirmed_qty'] is not None else item['planned_qty']
            rows.append({'key': 'item:%s' % item['id'], 'record_type': '입고 완료', 'shipment_id': s['id'],
                         'date': s['arrived_date'] or s['expected_date'],
                         'date_kind': '실제 입고일' if s['arrived_date'] else '도착예정일(실제 입고일 미입력)',
                         'model': item['model'], 'product_name': item['product_name'], 'option_id': item['option_id'],
                         'quantity': quantity,
                         'quantity_kind': '실제 확인 수량' if item['confirmed_qty'] is not None else '예정 수량',
                         'category': '', 'memo': item['memo'], 'shipment_no': s['shipment_no'] or '', 'center': s['center']})
    rows.sort(key=lambda r: (r['date'] or '', r['key']), reverse=True)
    return rows


def planned_by_option(conn):
    """Open shipments' planned quantity per option. Shown separately; never summed into stock or 입고중."""
    result = {}
    for r in conn.execute(f'''SELECT i.option_id, i.planned_qty, s.expected_date, s.id FROM inbound_items i
                              JOIN inbound_shipments s ON s.id=i.shipment_id
                              WHERE s.status IN ({','.join('?' for _ in OPEN_STATUSES)}) AND COALESCE(i.option_id,'')<>''
                           ''', OPEN_STATUSES):
        entry = result.setdefault(r[0], {'quantity': 0, 'complete': True, 'shipments': set(), 'next_date': None})
        if r[1] is None:
            entry['complete'] = False
        else:
            entry['quantity'] += r[1]
        entry['shipments'].add(r[3])
        if r[2] and (entry['next_date'] is None or r[2] < entry['next_date']):
            entry['next_date'] = r[2]
    for entry in result.values():
        entry['shipments'] = len(entry['shipments'])
    return result


# ---------------------------------------------------------------- import

IMPORT_COLUMNS = {
    'shipment_no': ('입고번호', '입고 번호', 'shipment_no'),
    'expected_date': ('도착예정일', '입고예정일', '입고 예정일', 'expected_date'),
    'arrived_date': ('실제 입고일', '입고완료일', 'arrived_date'),
    'center': ('입고센터', '센터', 'center'),
    'status': ('입고 상태', '상태', 'status'),
    'product_name': ('상품명', 'product_name'),
    'option_id': ('옵션 ID', '옵션ID', 'option_id', 'vendorItemId'),
    'model': ('모델명', 'model'),
    'planned_qty': ('입고 수량', '입고수량', '입고 예정 수량', '입고예정수량', '예정 수량', '예정수량', '수량', 'planned_qty'),
    'confirmed_qty': ('실제 확인 수량', '확인 수량', 'confirmed_qty'),
    # WING/양식의 '박스 수'는 품목(행)별 박스 수입니다(사용자 확인 2026-12-07). 입고 건 전체 값은 영문 box_count 열만 받습니다.
    'box_count': ('box_count',),
    'actual_boxes': ('박스 수', '박스수', '품목 박스 수', '품목박스수', 'actual_boxes'),
    'memo': ('비고', '메모', 'memo'),
}


def map_columns(headers):
    names = {text(h): i for i, h in enumerate(headers) if text(h)}
    mapping = {}
    for field, options in IMPORT_COLUMNS.items():
        for option in options:
            if option in names:
                mapping[field] = names[option]
                break
    missing = [IMPORT_COLUMNS[f][0] for f in ('shipment_no',) if f not in mapping]
    if missing:
        raise ValueError('필수 열이 없습니다: ' + ', '.join(missing) + '. 파일 가져오기는 입고번호로 입고 건을 묶습니다.')
    if not any(f in mapping for f in ('option_id', 'model', 'product_name')):
        raise ValueError('옵션 ID, 모델명, 상품명 중 하나의 열이 필요합니다.')
    return mapping


def ignored_columns(headers):
    """Header names the import does not recognise; shown in the preview so nothing is dropped silently."""
    known = {option for options in IMPORT_COLUMNS.values() for option in options}
    return [text(h) for h in headers if text(h) and text(h) not in known]


def parse_table(rows):
    """rows: list of raw value lists; first non-empty row is the header. Returns preview groups."""
    numbered = [(n, list(r)) for n, r in enumerate(rows, 1) if any(text(v) for v in r)]
    rows = [r for _, r in numbered]
    if not rows:
        raise ValueError('가져올 자료가 없습니다.')
    mapping = map_columns(rows[0])
    groups, errors, invalid_numbers = {}, [], set()
    for line, raw in numbered[1:]:
        number = None
        value = {f: (raw[i] if i < len(raw) else None) for f, i in mapping.items()}
        try:
            number = shipment_number(value.get('shipment_no'))
            if not number:
                raise ValueError('입고번호가 없습니다.')
            header = clean_header({k: value.get(k) for k in ('shipment_no', 'center', 'expected_date', 'arrived_date', 'status', 'box_count', 'memo')}
                                  | {'shipment_no': number})
            header.pop('memo')
            item = clean_item({k: value.get(k) for k in ('product_name', 'option_id', 'model', 'planned_qty', 'confirmed_qty', 'actual_boxes')}
                              | {'memo': value.get('memo')}, line - 1)
        except ValueError as exc:
            errors.append({'line': line, 'shipment_no': number, 'error': str(exc)})
            if number:
                invalid_numbers.add(number)
                groups.setdefault(number, {'header': clean_header({'shipment_no': number}), 'items': [], 'lines': []})
                groups[number]['lines'].append(line)
            continue
        group = groups.setdefault(number, {'header': header, 'items': [], 'lines': []})
        for key in ('center', 'expected_date', 'arrived_date', 'box_count', 'status'):
            mine, theirs = group['header'][key], header[key]
            if mine in (None, ''):
                group['header'][key] = theirs
            elif theirs not in (None, '') and theirs != mine:
                invalid_numbers.add(number)
                errors.append({'line': line, 'other_lines': list(group['lines']), 'field': key, 'stored': mine, 'incoming': theirs, 'error': f'입고번호 {number}의 {IMPORT_COLUMNS.get(key, (key,))[0]} 값이 다른 행({group["lines"]})과 다릅니다: {mine} / {theirs}'})
        if header['status'] != '입고 예정' and group['header']['status'] == '입고 예정':
            group['header']['status'] = header['status']
        group['items'].append(item)
        group['lines'].append(line)
    for number, group in groups.items():
        group['invalid'] = number in invalid_numbers
        try:
            clean_items(group['items'])
        except ValueError as exc:
            errors.append({'line': group['lines'][0], 'error': f'입고번호 {number}: {exc}'})
            group['invalid'] = True
    return groups, errors


def preview(conn, rows):
    groups, errors = parse_table(rows)
    headers = next((list(r) for r in rows if any(text(v) for v in r)), [])
    known = catalog(conn)
    result = []
    for number, group in groups.items():
        existing = duplicate_of(conn, number)
        unknown = [i['option_id'] for i in group['items'] if i['option_id'] and i['option_id'] not in known]
        result.append({'shipment_no': number, **{k: group['header'][k] for k in ('center', 'expected_date', 'arrived_date', 'status', 'box_count')},
                       'item_count': len(group['items']),
                       'planned_total': sum(i['planned_qty'] or 0 for i in group['items']),
                       'existing_id': existing, 'action': 'skip' if existing else 'create',
                       'invalid': bool(group.get('invalid')), 'unknown_options': unknown,
                       'items': group['items'], 'lines': group['lines']})
    return {'groups': result, 'errors': errors, 'ignored_columns': ignored_columns(headers),
            'counts': {'groups': len(result), 'new': sum(1 for g in result if not g['existing_id'] and not g['invalid']),
                       'existing': sum(1 for g in result if g['existing_id']), 'errors': len(errors)}}


def merge_existing(conn, shipment_id, group, source_ref):
    """Fill blanks only. Values the user already entered are never overwritten."""
    when = stamp()
    current = _rows(conn, 'SELECT * FROM inbound_shipments WHERE id=?', (shipment_id,))[0]
    filled, conflicts = [], []
    for key in ('center', 'expected_date', 'arrived_date', 'box_count'):
        new = group['header'].get(key)
        if new in (None, ''):
            continue
        if current[key] in (None, ''):
            conn.execute(f'UPDATE inbound_shipments SET {key}=?, updated_at=? WHERE id=?', (new, when, shipment_id))
            _event(conn, shipment_id, key, None, new, 'file', when)
            filled.append(key)
        elif current[key] != new:
            conflicts.append({'field': key, 'stored': current[key], 'file': new})
    stored = _rows(conn, 'SELECT * FROM inbound_items WHERE shipment_id=?', (shipment_id,))
    known = catalog(conn)
    for item in group['items']:
        match = next((s for s in stored if item['option_id'] and s['option_id'] == item['option_id']), None)
        if match is None and not item['option_id']:
            match = next((s for s in stored if not s['option_id'] and s['model'] == item['model'] and s['product_name'] == item['product_name']), None)
        if match is None:
            _insert_item(conn, shipment_id, fill_from_catalog(item, known), when)
            _event(conn, shipment_id, 'item_added', None, item['option_id'] or item['model'] or item['product_name'], 'file', when)
            filled.append('item')
            continue
        for key in ('product_name', 'model', 'planned_qty', 'confirmed_qty', 'actual_boxes'):
            new = item.get(key)
            if new in (None, ''):
                continue
            if match[key] in (None, ''):
                conn.execute(f'UPDATE inbound_items SET {key}=?, updated_at=? WHERE id=?', (new, when, match['id']))
                _event(conn, shipment_id, f'item:{match["id"]}:{key}', None, new, 'file', when)
                filled.append(key)
            elif match[key] != new:
                conflicts.append({'field': f'{match["option_id"] or match["model"]} {key}', 'stored': match[key], 'file': new})
    if filled:
        conn.execute('UPDATE inbound_shipments SET source_ref=CASE WHEN source_ref=\'\' THEN ? ELSE source_ref END WHERE id=?',
                     (text(source_ref), shipment_id))
    return filled, conflicts


def commit_import(conn, rows, decisions, source_ref=''):
    """decisions: {shipment_no: 'create'|'update'|'skip'}. Existing shipments default to skip."""
    groups, errors = parse_table(rows)
    created, updated, skipped, conflicts = [], [], [], []
    for number, group in groups.items():
        if group.get('invalid'):
            skipped.append(number)
            continue
        existing = duplicate_of(conn, number)
        choice = decisions.get(number, 'skip' if existing else 'create')
        if existing:
            if choice != 'update':
                skipped.append(number)
                continue
            filled, found = merge_existing(conn, existing, group, source_ref)
            updated.append({'shipment_no': number, 'id': existing, 'filled': len(filled)})
            conflicts += [{'shipment_no': number, **c} for c in found]
        elif choice == 'skip':
            skipped.append(number)
        else:
            created.append(create(conn, {**group['header'], 'items': group['items']}, 'file', source_ref))
    return {'created': len(created), 'updated': updated, 'skipped': skipped, 'conflicts': conflicts, 'errors': errors}
