"""Shared local price rules. Never sends price mutations to Coupang."""
import math
import re

def amount(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and n>=0 else None
    except (TypeError,ValueError):return None

def effective_price(sale,coupon):
    c=amount(coupon);s=amount(sale)
    return c if c is not None and c>0 and (s is None or c<=s) else s

def price_diff(sale,coupon,guide):
    price=effective_price(sale,coupon);guide=amount(guide)
    return price-guide if price is not None and guide is not None else None

def normalized_model(value):
    return re.sub(r'\s+','',str(value or ''))

def exact_model(db,value):
    matches=[r['model'] for r in db.query('SELECT model FROM model_master') if normalized_model(r['model'])==normalized_model(value)]
    return matches[0] if len(matches)==1 else ''

def new_guide(db,model,delivery):
    model=exact_model(db,model)
    if not model:return None,None,'모델 확인 필요'
    row=db.one('SELECT coupang_price FROM model_master WHERE model=?',(model,))
    base=amount(row['coupang_price'])
    if base is None or base<=0:return None,None,'기본 지도가 확인 필요'
    if delivery not in ('FREE','NOT_FREE','CHARGE_RECEIVED'):return base,None,'배송 조건 확인 필요'
    return base,base+(3000 if delivery=='FREE' else 0),'model_master.coupang_price'

def display(row):
    row=dict(row)
    row['effective_price']=effective_price(row.get('sale_price'),row.get('coupon_price'))
    row['price_diff']=price_diff(row.get('sale_price'),row.get('coupon_price'),row.get('map_price'))
    c=amount(row.get('coupon_price'))
    sale=amount(row.get('sale_price'))
    row['coupon_state']='판매가 초과 · 확인 필요' if c is not None and sale is not None and c>sale else '입력 금액 사용' if c is not None and c>0 else '0원 · 적용 여부 확인 필요' if c==0 else '미수집'
    return row


def audit_models(db):
    conflicts=[dict(r) for r in db.query("SELECT option_id,GROUP_CONCAT(DISTINCT model) AS models FROM products WHERE option_id<>'' AND model<>'' GROUP BY option_id HAVING COUNT(DISTINCT model)>1")]
    manual=[dict(r) for r in db.query("SELECT p.id,p.option_id,p.model,m.model AS confirmed_model FROM products p JOIN option_model_map m ON p.option_id=m.option_id WHERE m.source='manual' AND p.model<>m.model")]
    return {'option_model_conflicts':conflicts,'manual_model_conflicts':manual}

def mark(db,row_id,source,**values):
    import json
    key='price_provenance:'+str(row_id)
    current=json.loads(db.setting(key,'{}') or '{}')
    current.update(values)
    current['last_source']=source
    db.conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)',(key,json.dumps(current,ensure_ascii=False)))

def enrich(db,row):
    import json
    row=display(row)
    meta=json.loads(db.setting('price_provenance:'+str(row['id']),'{}') or '{}')
    row.update(meta)
    if 'manual_sale_price' in meta:
        row['observed_sale_price']=meta.get('observed_sale_price',row['sale_price'])
        row['sale_price']=meta['manual_sale_price']
        row['sale_source']='수동'
        row=display(row)
    row.setdefault('coupon_source','기존 입력값' if row.get('coupon_price') is not None else '미수집')
    row.setdefault('map_source','기존 입력값 보존' if row.get('map_price') is not None else '확인 필요')
    return row
