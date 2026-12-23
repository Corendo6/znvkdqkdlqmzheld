"""Option-scoped local margin management; no remote price mutations."""
import json
from datetime import datetime, timezone
import gross_margin
import pricing

METHODS = ('로켓그로스', '판매자배송')
COST_KEYS = ('shipping', 'received_shipping', 'order_quantity', 'packaging', 'commission')
# Optional seller costs: used only for calculation when blank, never stored as user input.
OPTIONAL_DEFAULTS = {'received_shipping': 0, 'order_quantity': 1, 'packaging': 0}


def metadata(db, row_id):
    return json.loads(db.setting('price_provenance:'+str(row_id), '{}') or '{}')


def inputs(db, row):
    return json.loads(db.setting('seller_margin:'+str(row['id']), '{}') or '{}')


def calculate(db, row, context):
    p = dict(row)
    meta = metadata(db, p['id'])
    listed = meta.get('manual_sale_price', p.get('sale_price'))
    sale = pricing.effective_price(listed, p.get('coupon_price'))
    product = dict(p, sale_price=sale)
    result = gross_margin.evaluate(product, context, allow_reference_price=False)
    method = p['fulfillment_type']
    if method == '판매자배송':
        costs = inputs(db, p)
        model = result['model']
        profile = context['profiles'].get(model, {})
        # Do not borrow Rocket Growth reference costs or logistics.
        cost = gross_margin.number(profile.get('manual_cost'))
        refs = db.query("SELECT * FROM margin_refs WHERE method='판매자배송' AND model=?", (model,))
        if cost is None and len(refs) == 1:
            cost = gross_margin.number(refs[0]['cost'])
        if cost is not None and cost <= 0: cost = None
        values = {key: gross_margin.number(costs.get(key)) for key in COST_KEYS}
        comm = values['commission']
        used = {key: OPTIONAL_DEFAULTS.get(key) if value is None else value for key, value in values.items()}
        logistics = (used['shipping']-used['received_shipping'])/used['order_quantity']+used['packaging'] if used['shipping'] is not None else None
        settlement = round(sale*(1-comm*1.1/100)) if sale and comm is not None else None
        margin = settlement-cost-logistics if settlement is not None and cost is not None and logistics is not None else None
        missing = ([] if model else ['모델']) + ([] if sale else ['판매가']) + ([] if cost is not None else ['원가'])
        missing += [label for key,label in (('shipping','배송비'),('commission','수수료')) if values[key] is None]
        result.update(cost=cost, cost_source='모델 원가' if profile.get('manual_cost') else '판매자배송 마진표' if cost is not None else '미입력',
                      size='', size_source='', size_desc='', weight=None, inout=None, shipping=values['shipping'], commission=comm,
                      received_shipping=values['received_shipping'], order_quantity=values['order_quantity'], packaging=values['packaging'],
                      estimated_cost=round(sale-settlement+logistics) if settlement is not None and logistics is not None else None,
                      logistics=logistics, settlement=settlement, margin=margin,
                      margin_rate=margin/sale*100 if margin is not None and sale else None,
                      commission_fee=sale-settlement if settlement is not None else None, missing=missing)
        result['seller_costs'] = costs
    result.update(fulfillment_type=method, sale_price=listed, coupon_price=p.get('coupon_price'), sale=sale if sale and sale>0 else None,
                  sale_source='수동' if 'manual_sale_price' in meta else meta.get('sale_source','확인되지 않음'),
                  price_checked_at=meta.get('manual_price_at',meta.get('sale_checked_at','')) if 'manual_sale_price' in meta else meta.get('sale_checked_at',''), observed_sale_price=meta.get('observed_sale_price',p.get('sale_price')),
                  profile=context['profiles'].get(result['model'],{}), link=p.get('link',''))
    return result


def snapshot(db, row, fingerprint):
    context = gross_margin.load_context(db)
    result = calculate(db,row,context)
    profile=db.one('SELECT * FROM gross_margin_profiles WHERE model=?',(result['model'],))
    result['_profile_version']=fingerprint(profile) if profile else 'absent'
    # Plain dicts: a sqlite3.Row would be hashed by memory address, so the version would never match.
    references = [dict(r) for r in db.query("SELECT * FROM margin_refs WHERE method='판매자배송' AND model=? ORDER BY id",(result['model'],))] if row['fulfillment_type']=='판매자배송' else context['refs'].get(result['model'])
    result['_version']=fingerprint(dict(product=dict(row), meta=metadata(db,row['id']), costs=inputs(db,row),
        profile=dict(profile) if profile else None, references=references,
        model_map=context['manual_models'].get(result['option_id']), mapped_model=context['model_map'].get(result['option_id']),
        rates=context['rates'], commission=context['commission']))
    return result


def edit(app, payload, fingerprint, finite, save=False):
    with app.connection(True) as (db, service):
        row=db.one('SELECT * FROM products WHERE id=?',(payload.get('id'),))
        if not row or row['fulfillment_type'] not in METHODS: raise ValueError('상품 행을 확인하세요.')
        before=snapshot(db,row,fingerprint)
        if payload.get('_version') != before['_version']: raise ValueError('상품 또는 계산 기준이 변경됐습니다. 창을 다시 열어 주세요.')
        changes=payload.get('changes',{})
        if set(changes)-{'sale_price','manual_cost','size_type','copied_size',*COST_KEYS}: raise ValueError('수정할 수 없는 항목입니다.')
        profile={}
        for key in ('sale_price','manual_cost'):
            if key in changes:
                value=finite(changes[key],False)
                if value<=0: raise ValueError('판매가·원가는 0보다 커야 합니다.')
                if key=='sale_price': changes=dict(changes,sale_price=value)
                else: profile.update(manual_cost=value,cost_source='수동 입력')
        if 'size_type' in changes or changes.get('copied_size'):
            size=gross_margin.parse_coupang_size(changes.get('copied_size')) or gross_margin.normalize_size(changes.get('size_type'))
            if not size: raise ValueError('사이즈형을 확인하세요.')
            profile.update(size_type=size,source='manual')
        costs=inputs(db,row)
        if row['fulfillment_type']=='판매자배송':
            for key in COST_KEYS:
                if key in changes:
                    value=finite(changes[key],False,integer=key=='order_quantity')
                    if key=='order_quantity' and value<=0: raise ValueError('주문당 수량은 1 이상입니다.')
                    if key=='commission' and value>100: raise ValueError('수수료는 100% 이하입니다.')
                    costs[key]=value
        elif any(k in changes for k in COST_KEYS): raise ValueError('로켓그로스 비용은 기존 요금표를 사용합니다.')
        if profile and not before['model']: raise ValueError('모델 연결을 먼저 확인하세요.')
        # A savepoint permits identical calculation for preview and commit, without helper commits.
        db.conn.execute('SAVEPOINT margin_preview')
        try:
            if save: app.backup()
            if 'sale_price' in changes:
                pricing.mark(db,row['id'],'manual',manual_sale_price=changes['sale_price'],observed_sale_price=metadata(db,row['id']).get('observed_sale_price',row['sale_price']),sale_source='수동',manual_price_at=datetime.now(timezone.utc).isoformat())
            if profile:
                fields=['model',*profile]
                db.conn.execute('INSERT INTO gross_margin_profiles('+','.join(fields)+') VALUES ('+','.join('?' for _ in fields)+') ON CONFLICT(model) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in profile)+',updated_at=CURRENT_TIMESTAMP',[before['model'],*profile.values()])
            if any(k in changes for k in COST_KEYS):
                db.conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)',('seller_margin:'+str(row['id']),json.dumps(costs)))
            after=snapshot(db,row,fingerprint)
            if save and 'sale_price' in changes:
                db.conn.execute('UPDATE products SET sale_price=?,price_diff=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(changes['sale_price'],pricing.price_diff(changes['sale_price'],row['coupon_price'],row['map_price']),row['id']))
                service._record_product_event(db,'sale_price',row,before['sale_price'],changes['sale_price'],'manual-margin')
            if not save: db.conn.execute('ROLLBACK TO margin_preview')
        except Exception:
            db.conn.execute('ROLLBACK TO margin_preview')
            raise
        finally: db.conn.execute('RELEASE margin_preview')
        return {'before':before,'after':after,'saved':save}
