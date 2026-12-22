"""Keep API observations separate from protected manual product links."""
import json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit, parse_qs


def automatic_link(link, pid, oid):
    if not link:
        return True
    try:
        u = urlsplit(link)
        q = parse_qs(u.query)
        return (u.scheme == 'https' and u.hostname in ('www.coupang.com', 'coupang.com')
                and u.path == '/vp/products/' + pid and q.get('vendorItemId') == [oid]
                and set(q) <= {'vendorItemId', 'itemId'} and not u.fragment)
    except ValueError:
        return False


def observe(service, db, row, pid, source, seen_date=None, current=False):
    """Caller has verified an unambiguous same-option pair; no commits here.

    Return stored ID/link and whether an alert was added. settings contains the
    last *observation*, so manual links need not be overwritten to dedupe alerts.
    """
    row = dict(row)
    oid, old = str(row.get('option_id') or ''), str(row.get('exposed_product_id') or '')
    link = str(row.get('link') or '')
    if not oid.isdigit() or not str(pid).isdigit() or int(pid) <= 0:
        return old, link, False
    key = 'exposure_observation:v088:' + str(row['id'])
    saved = db.one('SELECT value FROM settings WHERE key=?', (key,))
    previous = json.loads(saved['value']) if saved else {}
    identity = [oid, str(row.get('registered_product_id') or '')]
    if previous.get('identity') != identity:
        previous = {}
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    day = today if current else str(seen_date or '')
    if not current:
        try:
            if datetime.strptime(day, '%Y-%m-%d').date().isoformat() != day or day > today:
                return old, link, False
        except ValueError:
            return old, link, False
        barrier = previous.get('day', '')
        if not previous and old:
            proof = db.one("""SELECT MAX(last_seen) AS stamp FROM product_exposure_history
                WHERE option_key=? AND exposed_product_id=?
                AND source NOT IN ('api-list','sibling','api-single')""", ('v:' + oid, old))
            barrier = str(proof['stamp'] or '')[:10] if proof else ''
        if day < barrier or (day == barrier and pid != previous.get('pid', old)):
            return old, link, False
    prior_pid = previous.get('pid') or old
    changed = bool(prior_pid and prior_pid != pid)
    if changed:
        service._record_product_event(db, 'exposure_id', row, prior_pid, pid, source)
    service._record_exposure(db, oid, row.get('seller_product_item_id'), row.get('registered_product_id'),
                             pid, row.get('model'), row.get('option_name'), source, row['id'])
    db.conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)',
                    (key, json.dumps(dict(identity=identity, pid=pid, day=day, source=source))))
    manual = db.one("SELECT 1 FROM product_exposure_history WHERE option_key=? AND exposed_product_id=? AND source='manual'",
                    ('v:' + oid, old)) if old else None
    if manual or not automatic_link(link, old, oid):
        return old, link, changed
    return pid, service._coupang_product_link(pid, '', oid), changed
