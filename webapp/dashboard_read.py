"""Read-only v0.6.3 projections. No collection, migrations or ledger correction."""
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlsplit, parse_qs
import re
import daily_comparison
import rocket_sales
import read_models
import pricing


def verified_link(row):
    """Accept exact stored option links; reject conflicts without rewriting storage."""
    oid=str(row.get('option_id') or '').strip()
    pid=str(row.get('exposed_product_id') or '').strip()
    if not oid.isdigit():return ''
    link=str(row.get('link') or '').strip()
    if not link:
        return f'https://www.coupang.com/vp/products/{pid}?vendorItemId={oid}' if pid.isdigit() else ''
    try:
        u=urlsplit(link);match=re.fullmatch(r'/vp/products/(\d+)/?',u.path)
        ids=parse_qs(u.query).get('vendorItemId',[])
        if u.scheme!='https' or u.hostname not in ('www.coupang.com','coupang.com','m.coupang.com') or u.username or u.password or u.port not in (None,443):return ''
        if not match or ids!=[oid] or (pid and match[1]!=pid):return ''
        return link
    except ValueError:return ''


def candidates(db, oid, method='로켓그로스'):
    oid=str(oid).strip()
    if not re.fullmatch(r'\d+',oid):raise ValueError('옵션 ID를 정확하게 입력하세요.')
    rows=db.query('SELECT * FROM products WHERE option_id=?'+(' AND fulfillment_type=?' if method else '')+' ORDER BY id',(oid,method) if method else (oid,))
    return [dict(pricing.enrich(db,r),verified_link=verified_link(dict(r))) for r in rows]


def enrich_report(db, result):
    catalog={}
    for row in db.query("SELECT * FROM products WHERE fulfillment_type='로켓그로스'"):
        catalog.setdefault(str(row['option_id'] or ''),[]).append(dict(row))
    for r in result['rows']:
        matches=catalog.get(r['option_id'],[])
        r.update(method='로켓그로스',candidate_count=len(matches),verified_link=verified_link(matches[0]) if len(matches)==1 else '')
    return result


def compare(db,s,base,previous):
    options={str(r['option_id']) for r in s._visible_product_rows()} if s.multitap_only_enabled() else None
    return enrich_report(db,daily_comparison.build_report(db.conn,db.setting('api_vendor_id'),base,previous,options))


def ledger_check(db, vendor, day, options):
    """Compare only exact API source/date/method/options. Report differences, never fix."""
    raw=read_models.daily_api_totals(db.conn,vendor,day,day,options)
    ledger={}
    for row in db.query("SELECT option_id,quantity,revenue FROM sales WHERE sale_date=? AND method='로켓그로스' AND source=?",(day,rocket_sales.SOURCE_PREFIX+vendor)):
        oid=str(row['option_id'] or '')
        if options is not None and oid not in options:continue
        r=ledger.setdefault(oid,dict(quantity=0,revenue=Decimal(0)))
        r['quantity']+=row['quantity'] or 0;r['revenue']+=Decimal(str(row['revenue'] or 0))
    api={oid:dict(quantity=r['quantity'],revenue=r['revenue']) for (_,oid),r in raw.items()}
    differs=[oid for oid in sorted(set(api)|set(ledger)) if api.get(oid)!=ledger.get(oid)]
    return dict(date=day,matches=not differs,differing_options=differs,api_options=len(api),ledger_options=len(ledger),
        api_quantity=sum(r['quantity'] for r in api.values()),ledger_quantity=sum(r['quantity'] for r in ledger.values()),
        api_revenue=sum((r['revenue'] for r in api.values()),Decimal(0)),ledger_revenue=sum((r['revenue'] for r in ledger.values()),Decimal(0)))


def build(db,s,today=None):
    today=today or rocket_sales.today_kst();last=today-timedelta(days=1);first=last-timedelta(days=29)
    vendor=db.setting('api_vendor_id');products=[pricing.enrich(db,r) for r in s._visible_product_rows()]
    options={str(r['option_id']) for r in products} if s.multitap_only_enabled() else None
    result=enrich_report(db,daily_comparison.build_report(db.conn,vendor,last.isoformat(),(last-timedelta(days=1)).isoformat(),options,today=today))
    coverage=rocket_sales.coverage_status(db.conn,vendor,first.isoformat(),last.isoformat())
    coverage['percent']=coverage['count']/coverage['total']*100
    events=s._product_event_rows(False,100000)
    mappings=read_models.option_models(db.conn)
    master={r['model'] for r in db.query('SELECT model FROM model_master')}
    audit=pricing.audit_models(db)
    conflicts={str(r['option_id']) for r in audit['option_model_conflicts']+audit['manual_model_conflicts']}
    issue_ids={
        'missing_model':[r['id'] for r in products if not str(r['model'] or '').strip()],
        'unmatched':[r['id'] for r in products if str(r['option_id']) in conflicts or not r['option_id'] or not (mappings.get(str(r['option_id'])) or r['model']) or (mappings.get(str(r['option_id'])) or r['model']) not in master],
        'missing_exposure':[r['id'] for r in products if not str(r['exposed_product_id'] or '').strip()],
        'api_errors':[r['id'] for r in products if r['sale_status_error']],
        'under_price':[r['id'] for r in products if r['price_diff'] is not None and r['price_diff']<0],
        'unknown_price':[r['id'] for r in products if r['price_diff'] is None],
    }
    catalog=read_models.catalog_snapshot(db.conn)['products']
    totals=read_models.daily_api_totals(db.conn,vendor,first.isoformat(),last.isoformat(),options)
    unmapped=sorted({oid for _,oid in totals if not (mappings.get(oid) or catalog.get(oid,{}).get('model'))})
    descriptors=[('missing_model','모델명 미등록'),('unmatched','옵션·모델 확인 필요'),('missing_exposure','노출 ID 미확인'),('api_errors','판매상태 조회 오류'),('under_price','지도가 미달'),('unknown_price','가격 정보 미확인')]
    issues=[dict(key=k,label=label,count=len(issue_ids[k]),page='products.manage',row_ids=issue_ids[k]) for k,label in descriptors]
    issues += [dict(key='exposure_alerts',label='노출 ID 변경 알림',count=sum(e['event_type']=='exposure_id' for e in events),page='products.overview',filter='events'),
        dict(key='sales_unmapped',label='매출 옵션 모델 미매칭',count=len(unmapped),page='products.models',filter='unmatched_options',option_ids=unmapped,rows=[dict(option_id=oid,method='로켓그로스',product_name=catalog.get(oid,{}).get('product_name') or next((g['product'] for (_,o),g in totals.items() if o==oid),''),option_name=catalog.get(oid,{}).get('option_name',''),registered_product_id=catalog.get(oid,{}).get('registered_product_id','')) for oid in unmapped]),
        dict(key='missing_days',label='매출 미수집 날짜',count=len(coverage['never_collected_dates']),page='sales.daily',filter='coverage'),
        dict(key='unverified_days',label='매출 검증 필요 날짜',count=len(coverage['unverified_dates']),page='sales.daily',filter='coverage')]
    return dict(comparison=result,coverage=coverage,issues=issues,counts=dict(total=len(products),
        selling=sum(r['sale_status']=='판매중' and not r['sale_status_error'] for r in products),
        soldout=sum(r['sale_status']=='품절' and not r['sale_status_error'] for r in products)),
        product_sync=db.setting('api_last_sync','없음'),status_sync=db.setting('api_last_sale_status_sync','없음'),
        reconciliation=ledger_check(db,vendor,last.isoformat(),options) if result['base']['complete'] else None,
        scope='멀티탭 표시 대상 옵션' if s.multitap_only_enabled() else '전체 옵션',source=rocket_sales.SOURCE_PREFIX+vendor)
