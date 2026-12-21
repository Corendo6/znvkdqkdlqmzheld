# -*- coding: utf-8 -*-
"""Headless Rocket Growth inventory and replenishment calculations.

The inventory API supplies stock and 30-day sales; recent orders remain provisional.
Missing observations remain unknown; inbound quantities are explicitly manual.
"""
import csv
import api_query
import gross_margin
import product_search
import read_models
import rocket_sales
import hashlib
import io
import math
import queue
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from collections import OrderedDict
from pathlib import Path

KST = timezone(timedelta(hours=9))
INVENTORY_PATH = '/v2/providers/rg_open_api/apis/api/v1/vendors/{vendorId}/rg/inventory/summaries'
BG, INK, MUTED, BLUE = '#ffffff', '#172b4d', '#8293a8', '#346bdb'
BORDER, PALE, ORANGE, GREEN = '#dce2e9', '#eef8fa', '#e87d15', '#20964f'
RED = '#c62828'


def urgent_stock(row):
    return row.get('state') in ('품절', '품절 임박')


def now_kst():
    return datetime.now(KST)


def ensure_schema(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS rg_inventory_snapshots(
        vendor_id TEXT NOT NULL, option_id TEXT NOT NULL, external_sku_id TEXT,
        orderable_quantity INTEGER, sales_30 INTEGER, fetched_at TEXT NOT NULL,
        in_latest_response INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY(vendor_id,option_id))''')
    conn.execute('''CREATE TABLE IF NOT EXISTS rg_replenishment(
        vendor_id TEXT NOT NULL, option_id TEXT NOT NULL,
        pending_quantity INTEGER CHECK(pending_quantity >= 0),
        pack_quantity INTEGER NOT NULL DEFAULT 1 CHECK(pack_quantity >= 1),
        note TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
        PRIMARY KEY(vendor_id,option_id))''')
    cols = {r[1] for r in conn.execute('PRAGMA table_info(products)')}
    if 'image_url' not in cols:
        conn.execute('ALTER TABLE products ADD COLUMN image_url TEXT')


def whole_number(value, name='수량', nullable=True, allow_negative=False):
    message = name + ('은 정수여야 합니다.' if allow_negative else '은 0 이상의 정수여야 합니다.')
    if value is None or value == '':
        if nullable:
            return None
        raise ValueError(name + '을 입력하세요.')
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        number = Decimal(str(value).replace(',', '').strip())
        if not number.is_finite() or (number < 0 and not allow_negative) or number != number.to_integral_value():
            raise ValueError()
        return int(number)
    except Exception:
        raise ValueError(message) from None


def fetch_inventory(api, progress=None, vendor_item_id=None):
    """Fetch all pages without accepting a partial / malformed snapshot."""
    path = INVENTORY_PATH.format(vendorId=urllib.parse.quote(api.vendor_id, safe=''))
    token, seen, collected = None, set(), {}
    for page in range(1, 10001):
        params = []
        if vendor_item_id:
            params.append(('vendorItemId', str(vendor_item_id)))
        elif token is not None:
            params.append(('nextToken', token))
        result = api_query.request_json(api, 'GET', path, params, progress=progress)
        if not isinstance(result, dict) or str(result.get('code', '')).upper() not in ('200', 'SUCCESS'):
            raise ValueError((result.get('message') if isinstance(result, dict) else '') or '재고 API 조회에 실패했습니다.')
        rows = result.get('data')
        if not isinstance(rows, list):
            raise ValueError('재고 목록이 누락되었거나 올바른 형식이 아닙니다. 이전 조회 결과를 유지합니다.')
        for item in rows:
            if not isinstance(item, dict):
                raise ValueError('재고 응답의 상품 정보가 올바르지 않습니다.')
            if str(item.get('vendorId') or '') != api.vendor_id:
                raise ValueError('재고 응답의 판매자 번호가 요청한 판매자와 다릅니다.')
            oid = str(item.get('vendorItemId') or '').strip()
            if not oid or (vendor_item_id and oid != str(vendor_item_id)):
                raise ValueError('재고 응답의 옵션 번호가 올바르지 않습니다.')
            inventory = item.get('inventoryDetails')
            sales = item.get('salesCountMap')
            if inventory is not None and not isinstance(inventory, dict):
                raise ValueError('재고 상세 응답 형식이 올바르지 않습니다.')
            if sales is not None and not isinstance(sales, dict):
                raise ValueError('판매량 응답 형식이 올바르지 않습니다.')
            row = dict(option_id=oid, external_sku_id=str(item.get('externalSkuId') or ''),
                       orderable_quantity=whole_number((inventory or {}).get('totalOrderableQuantity'), f'옵션 {oid} 판매가능재고'),
                       sales_30=whole_number((sales or {}).get('SALES_COUNT_LAST_THIRTY_DAYS'), f'옵션 {oid} API 30일 판매량', allow_negative=True))
            if oid in collected and collected[oid] != row:
                raise ValueError('같은 옵션의 재고가 중복 응답에서 서로 다릅니다. 다시 조회해 주세요.')
            collected[oid] = row
        if progress:
            progress(f'로켓그로스 재고 {page}페이지 · {len(collected):,}개 옵션 확인')
        next_token = result.get('nextToken')
        if vendor_item_id or next_token in (None, '', 0, '0'):
            return list(collected.values())
        token = str(next_token)
        if token in seen:
            raise ValueError('재고 목록의 다음 페이지가 반복됩니다. 이전 조회 결과를 유지합니다.')
        seen.add(token)
    raise ValueError('재고 목록 페이지가 너무 많습니다. 이전 조회 결과를 유지합니다.')


def save_snapshot(conn, vendor, rows, stamp=None):
    """Replace the membership only after a complete, validated fetch; never infer 0."""
    stamp = stamp or now_kst().isoformat(timespec='seconds')
    checked = [(vendor, r['option_id'], r.get('external_sku_id', ''),
                whole_number(r.get('orderable_quantity'), f"옵션 {r['option_id']} 판매가능재고"),
                whole_number(r.get('sales_30'), f"옵션 {r['option_id']} API 30일 판매량", allow_negative=True), stamp)
               for r in rows]
    with conn:
        conn.execute('UPDATE rg_inventory_snapshots SET in_latest_response=0 WHERE vendor_id=?', (vendor,))
        conn.executemany('''INSERT INTO rg_inventory_snapshots
            (vendor_id,option_id,external_sku_id,orderable_quantity,sales_30,fetched_at,in_latest_response)
            VALUES (?,?,?,?,?,?,1) ON CONFLICT(vendor_id,option_id) DO UPDATE SET
            external_sku_id=excluded.external_sku_id,orderable_quantity=excluded.orderable_quantity,
            sales_30=excluded.sales_30,fetched_at=excluded.fetched_at,in_latest_response=1''', checked)
        conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)', ('rg_last_sync:' + vendor, stamp))
        conn.execute('DELETE FROM settings WHERE key=?', ('rg_last_error:' + vendor,))
    return stamp


def replenishment(stock, sales_30, pending, lead=5, target=14, safety=3, pack=1):
    """Return a unit-rounded estimate, or None if a required observation is unknown."""
    if stock is None or sales_30 is None or pending is None:
        return None
    # Preserve signed API sales in storage, but never treat a nonpositive count
    # as positive demand. The API does not document what negative sales mean.
    sales_30 = whole_number(sales_30, nullable=False, allow_negative=True)
    if sales_30 <= 0:
        return None
    stock, pending = [whole_number(v, nullable=False) for v in (stock, pending)]
    lead, target, safety = [whole_number(v, nullable=False) for v in (lead, target, safety)]
    pack = whole_number(pack, nullable=False)
    if pack < 1:
        raise ValueError('입고 단위는 1 이상이어야 합니다.')
    needed = Decimal(sales_30) * (lead + target + safety) / Decimal(30) - stock - pending
    return max(0, int((needed / pack).to_integral_value(rounding=ROUND_CEILING)) * pack)


def inventory_state(stock, sales_30, fetched_at, present=True, lead=5, safety=3, now=None):
    if not fetched_at:
        return '조회 전', None, False
    if not present:
        return '응답 없음', None, False
    try:
        stamp = datetime.fromisoformat(fetched_at)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=KST)
        stale = (now or now_kst()) - stamp > timedelta(hours=24)
    except (ValueError, TypeError):
        stale = True
    if stale:
        return '재조회 필요', None, False
    if stock is None:
        return '재고 미확인', None, False
    if stock == 0:
        return '품절', 0.0, True
    if sales_30 is None or sales_30 <= 0:
        return '판매량 확인', None, True
    days = stock * 30 / sales_30
    return ('품절 임박' if days <= lead + safety else '양호'), days, True


def decision_metrics(stock, sales_30, pending, fetched_at, present=True,
                     lead=5, target=14, safety=3, pack=1, last7=None, now=None):
    """One set of decision values for both views and exports; unknown stays unknown."""
    state, days, usable = inventory_state(stock, sales_30, fetched_at, present, lead, safety, now)
    recommended = replenishment(stock, sales_30, pending, lead, target, safety, pack) if usable else None
    gap7 = (last7 * 2.5 - stock - pending
            if usable and all(value is not None for value in (last7, stock, pending)) else None)
    return dict(state=state, days=days, usable=usable, recommended=recommended, gap7=gap7)


def product_image_url(item):
    images = [x for x in (item.get('images') or []) if isinstance(x, dict)]
    images.sort(key=lambda x: (x.get('imageType') != 'REPRESENTATION', str(x.get('imageOrder', '0'))))
    for image in images:
        for key in ('cdnPath', 'vendorPath'):
            url = str(image.get(key) or '').strip()
            if url.startswith(('https://', 'http://')):
                return url
            if url.startswith('//'):
                return 'https:' + url
            if key == 'cdnPath' and url.startswith('vendor_inventory/'):
                return 'https://image.coupangcdn.com/image/' + url
    return ''


def estimated_costs(app, products):
    """Compatibility helper: fees use the same batch context as every margin view."""
    context = gross_margin.load_context(app.db)
    return {p.get('id'): result['estimated_cost'] for p in products
            if (result := gross_margin.evaluate(p, context, allow_reference_price=False))['estimated_cost'] is not None}


def build_rows(app, now=None):
    now = now or now_kst()
    now = now.replace(tzinfo=KST) if now.tzinfo is None else now.astimezone(KST)
    vendor = app.db.setting('api_vendor_id', '').strip()
    lead = whole_number(app.db.setting('rg_lead_days', '5'), nullable=False)
    target = whole_number(app.db.setting('rg_target_days', '14'), nullable=False)
    safety = whole_number(app.db.setting('rg_safety_days', '3'), nullable=False)
    pending = {r['option_id']: dict(r) for r in app.db.query('SELECT * FROM rg_replenishment WHERE vendor_id=?', (vendor,))}
    # Catalog enrollment alone is not evidence that an option is in RG inventory.
    # Zero-stock filtering follows daily-sales aggregation below.
    snapshots = {r['option_id']: dict(r) for r in app.db.query(
        'SELECT * FROM rg_inventory_snapshots WHERE vendor_id=? AND in_latest_response=1', (vendor,))}
    products = {}
    for row in read_models.catalog_snapshot(app.db.conn)['products'].values():
        p = dict(row)
        oid = str(p.get('option_id') or '').strip()
        if oid in snapshots and oid not in products:
            products[oid] = p
    for oid, snapshot in snapshots.items():
        if oid not in products:
            products[oid] = dict(option_id=oid, product_name='상품정보 연결 필요', model='', id=None)
    if hasattr(app, 'multitap_only_enabled') and app.multitap_only_enabled():
        allowed = {str(r['option_id'] or '').strip() for r in app.db.query(
            'SELECT p.option_id FROM products p WHERE ' + app._multitap_product_clause('p'))}
        products = {oid: product for oid, product in products.items() if oid in allowed}
    daily = rocket_sales.daily_quantities(app.db.conn, vendor, now.date())
    context = gross_margin.load_context(app.db)
    rows = []
    for key, p in products.items():
        gross = gross_margin.evaluate(p, context, allow_reference_price=False)
        p = dict(p, model=gross['model'])
        oid = str(p.get('option_id') or '').strip()
        snap, manual = snapshots.get(oid, {}), pending.get(oid, {})
        history = daily['by_option'].get(oid, daily['empty'])
        # Use Coupang's inventory summary unchanged, not a different order-ledger
        # aggregate. Missing direct observations must not look like official 0s.
        stock, sales = snap.get('orderable_quantity'), snap.get('sales_30')
        if stock == 0 and sales == 0 and not manual.get('pending_quantity'):
            continue
        quantity = manual.get('pending_quantity')
        pack = manual.get('pack_quantity', 1)
        metrics = decision_metrics(stock, sales, quantity, snap.get('fetched_at'),
                                   bool(snap.get('in_latest_response')), lead, target, safety,
                                   pack, history['last7'], now)
        rows.append(dict(p, key=key, vendor_id=vendor, stock=stock, sales_30=sales,
                         pending=quantity, pack=pack, pending_note=manual.get('note', ''),
                         pending_updated=manual.get('updated_at'), **metrics, checked_at=snap.get('fetched_at'),
                         external_sku_id=snap.get('external_sku_id', ''),
                         yesterday=history['yesterday'], last7=history['last7'],
                         order_yesterday=history['yesterday'], order_last7=history['last7'],
                         order_sales_30=history['sales_30'],
                         sales_30_source='쿠팡 재고 API' if sales is not None else '미수집',
                         recent_sales_source='출고 주문 · 잠정',
                         yesterday_status=('재확인 필요' if daily['status'][1].get('unverified_dates') else '미수집') if history['yesterday'] is None else '잠정',
                         last7_status=('재확인 필요' if daily['status'][7].get('unverified_dates') else '미수집') if history['last7'] is None else '잠정',
                         sales_30_status='미수집' if sales is None else '쿠팡 제공 · 음수 확인' if sales < 0 else '쿠팡 제공',
                         yesterday_fetched_at=daily['status'][1]['latest_fetched_at'],
                         last7_fetched_at=daily['status'][7]['oldest_fetched_at'],
                         sales_missing_dates=', '.join(daily['status'][30]['missing_dates']),
                         sales_unverified_dates=', '.join(daily['status'][30].get('unverified_dates', [])),
                         recorded_days=daily['coverage'][7], sales_recorded_days=daily['coverage'][30],
                         gross=gross, estimated_cost=gross['estimated_cost'],
                         unit_cost=gross['cost'], logistics=gross['logistics'],
                         margin=gross['margin'], margin_rate=gross['margin_rate'],
                         margin_missing=', '.join(gross['missing']),
                         search_text=' '.join(str(p.get(k) or '') for k in ('model', 'product_name', 'display_name',
                             'option_name', 'option_id', 'registered_product_id', 'exposed_product_id')).casefold()))
    return rows


def format_number(value):
    return '—' if value is None else f'{value:,.0f}'


def format_sales(value, status='미수집'):
    """Unknown sales must be visibly distinct from a successfully collected zero."""
    return status if value is None else format_number(value)


def save_pending(conn, vendor, option_ids, quantity, pack=1, note=''):
    if not vendor:
        raise ValueError('데이터 · 설정에서 판매자 번호를 먼저 저장하세요.')
    quantity = whole_number(quantity, '입고중 수량', nullable=False)
    pack = whole_number(pack, '입고 단위', nullable=False)
    if pack < 1:
        raise ValueError('입고 단위는 1 이상이어야 합니다.')
    stamp = now_kst().isoformat(timespec='seconds')
    with conn:
        for oid in option_ids:
            if not oid or str(oid).startswith('unmapped:'):
                raise ValueError('옵션 번호가 없는 상품은 상품정보를 먼저 연결하세요.')
            conn.execute('''INSERT INTO rg_replenishment
                    (vendor_id,option_id,pending_quantity,pack_quantity,note,updated_at) VALUES (?,?,?,?,?,?)
                    ON CONFLICT(vendor_id,option_id) DO UPDATE SET pending_quantity=excluded.pending_quantity,
                    pack_quantity=excluded.pack_quantity,note=excluded.note,updated_at=excluded.updated_at''',
                         (vendor, oid, quantity, pack, note, stamp))
