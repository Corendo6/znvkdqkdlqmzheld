import unittest,sqlite3
from contextlib import closing
import test_web_application as base
from service import fingerprint
from unittest.mock import patch
import gross_margin

class Margin080(unittest.TestCase):
    setUp=base.WebTests.setUp
    def rows(self,method='로켓그로스'):
        response=self.c.get('/api/margin',params={'method':method})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()
    def edit(self,row,changes,save=False):
        return self.c.post('/api/margin/'+('save' if save else 'preview'),json={'id':row['id'],'_version':row['_version'],'changes':changes})
    def test_price_preview_and_save_are_option_scoped(self):
        row=self.rows()[0]
        with closing(sqlite3.connect(self.path)) as c: before=c.execute('select * from products order by id').fetchall()
        p=self.edit(row,{'sale_price':18000})
        self.assertEqual(p.status_code,200,p.text)
        self.assertEqual(p.json()['after']['sale'],18000)
        self.assertEqual(self.rows()[0]['sale'],row['sale'])
        self.assertEqual(self.edit(row,{'sale_price':18000},True).status_code,200)
        self.assertEqual(self.rows()[0]['sale'],18000)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('select * from products order by id').fetchall()[1:],before[1:])
            self.assertEqual(c.execute('select sale_price from products where id=1').fetchone()[0],18000)
            self.assertEqual(c.execute('select count(*) from gross_margin_profiles').fetchone()[0],0)
            self.assertEqual(c.execute("select count(*) from product_events where event_type='sale_price'").fetchone()[0],1)
    def test_coupon_and_tier_preview(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('update products set coupon_price=15000 where id=1')
            c.execute("insert into gross_margin_profiles(model,manual_cost,size_type) values ('HMP43',7000,'극소형')")
        row=self.rows()[0];p=self.edit(row,{'sale_price':19000}).json()
        self.assertEqual(p['after']['sale'],15000)
        self.assertEqual(p['before']['margin'],p['after']['margin'])
        self.assertAlmostEqual(p['after']['logistics'],3850)
    def test_profile_only_changes_requested_fields_and_atomic_conflicts(self):
        row=self.rows()[0];r=self.edit(row,{'manual_cost':6000,'size_type':'소형'},True)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.edit(row,{'sale_price':19000},True).status_code,400)
        fresh=self.rows()[0];self.edit(fresh,{'sale_price':19000},True)
        with closing(sqlite3.connect(self.path)) as c:self.assertEqual(c.execute("select manual_cost,size_type from gross_margin_profiles where model='HMP43'").fetchone(),(6000,'소형'))
    def test_zero_nan_and_identifiers_are_rejected(self):
        row=self.rows()[0]
        for change in [{'sale_price':0},{'sale_price':'NaN'},{'manual_cost':-1},{'model':'WRONG'},{'option_id':'2'}]:
            self.assertEqual(self.edit(row,change,True).status_code,400)
    def test_seller_costs_do_not_use_fulfillment(self):
        with closing(sqlite3.connect(self.path)) as c,c:c.execute("update products set fulfillment_type='판매자배송' where id=1")
        row=self.rows('판매자배송')[0];self.assertIsNone(row['margin']);self.assertIn('배송비',row['missing'])
        r=self.edit(row,{'manual_cost':6000,'shipping':3000,'received_shipping':0,'order_quantity':2,'packaging':100,'commission':10})
        self.assertEqual(r.status_code,200,r.text)
        after=r.json()['after'];self.assertEqual(after['logistics'],1600);self.assertEqual(after['margin'],round(16200*.89)-6000-1600)
        self.assertNotIn(1,[v['id'] for v in self.rows()])
    def test_seller_margin_needs_only_price_cost_shipping_commission(self):
        with closing(sqlite3.connect(self.path)) as c,c:c.execute("update products set fulfillment_type='판매자배송' where id=1")
        row=self.rows('판매자배송')[0]
        self.assertEqual(row['missing'],['원가','배송비','수수료'])
        needed={'manual_cost':6000,'shipping':2000,'commission':7.8}
        for key in needed:
            after=self.edit(row,{k:v for k,v in needed.items() if k!=key}).json()['after']
            self.assertIsNone(after['margin']);self.assertEqual(len(after['missing']),1)
        self.assertEqual(self.edit(row,needed,True).status_code,200)
        saved=self.rows('판매자배송')[0]
        self.assertEqual(saved['missing'],[]);self.assertEqual(saved['logistics'],2000)
        self.assertEqual(saved['margin'],round(16200*(1-7.8*1.1/100))-6000-2000)
        # Defaults are calculation-only: blank inputs stay blank and are not stored.
        self.assertEqual(set(saved['seller_costs']),{'shipping','commission'})
        for key in ('received_shipping','order_quantity','packaging'):self.assertIsNone(saved[key])
        after=self.edit(saved,{'received_shipping':500,'order_quantity':3,'packaging':100}).json()['after']
        self.assertEqual(after['logistics'],600)
    def test_seller_row_with_reference_cost_can_be_previewed_and_saved(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("update products set fulfillment_type='판매자배송' where id=1")
            c.execute("insert into margin_refs(method,model,cost) values ('판매자배송','HMP43',7000)")
        row=self.rows('판매자배송')[0];self.assertEqual(row['cost'],7000)
        self.assertEqual(self.rows('판매자배송')[0]['_version'],row['_version'])
        r=self.edit(row,{'shipping':2000,'commission':7.8},True)
        self.assertEqual(r.status_code,200,r.text);self.assertIsNotNone(r.json()['after']['margin'])
        stale=self.rows('판매자배송')[0]
        with closing(sqlite3.connect(self.path)) as c,c:c.execute("update margin_refs set cost=8000 where method='판매자배송'")
        self.assertEqual(self.edit(stale,{'shipping':2500}).status_code,400)
    def test_manual_price_survives_observed_api_or_excel_changes(self):
        row=self.rows()[0];self.edit(row,{'sale_price':20000},True)
        with self.svc.connection(True) as (db,svc):
            db.conn.execute('update products set sale_price=13000 where id=1')
            __import__('pricing').mark(db,1,'api',observed_sale_price=13000,sale_source='API')
        row=self.rows()[0];self.assertEqual(row['sale'],20000);self.assertEqual(row['observed_sale_price'],13000);self.assertEqual(row['sale_source'],'수동')
    def test_stale_price_version_is_rejected(self):
        row=self.rows()[0]
        with closing(sqlite3.connect(self.path)) as c,c:c.execute('update products set coupon_price=9000 where id=1')
        self.assertEqual(self.edit(row,{'sale_price':18000},True).status_code,400)

    def test_price_tier_and_shared_calculation(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("insert into gross_margin_profiles(model,manual_cost,size_type) values ('HMP43',7000,'극소형')")
            c.execute('update fulfillment_rates set max_price=18000')
            c.execute("insert into fulfillment_rates(tier_label,min_price,size_type,shipping_current,inout_current) values ('상위',18000,'극소형',2500,2000)")
        row=self.rows()[0]
        with self.svc.connection() as (db,_):
            expected=gross_margin.evaluate(db.one('select * from products where id=1'),gross_margin.load_context(db),False)
        for key in ('sale','settlement','logistics','margin','margin_rate'):
            self.assertEqual(row[key],expected[key])
        after=self.edit(row,{'sale_price':18000}).json()['after']
        self.assertAlmostEqual(after['logistics'],4950)
        self.assertNotEqual(row['margin'],after['margin'])

    def test_error_rolls_back_price_profile_metadata_and_history(self):
        row=self.rows()[0]
        with closing(sqlite3.connect(self.path)) as c:before=list(c.iterdump())
        with patch.object(base.core.BusinessService,'_record_product_event',side_effect=ValueError('injected failure')):
            self.assertEqual(self.edit(row,{'sale_price':18000,'manual_cost':5000,'size_type':'소형'},True).status_code,400)
        with closing(sqlite3.connect(self.path)) as c:self.assertEqual(list(c.iterdump()),before)

    def test_missing_price_does_not_fall_back_to_another_option(self):
        with closing(sqlite3.connect(self.path)) as c,c:c.execute('update products set sale_price=NULL,coupon_price=NULL where id=1')
        row=self.rows()[0]
        self.assertIsNone(row['sale']);self.assertIsNone(row['margin']);self.assertIn('판매가',row['missing'])

    def test_real_api_merge_keeps_manual_override(self):
        row=self.rows()[0];self.edit(row,{'sale_price':20000},True)
        with self.svc.connection(True) as (db,service):
            detail={'vendorId':'TEST','sellerProductId':16352926853,'items':[{'itemName':'화이트 3m','rocketGrowthItemData':{'vendorItemId':96180763733,'salePrice':14000}}]}
            service._merge_api_products(db,[detail])
        row=self.rows()[0]
        self.assertEqual(row['sale'],20000);self.assertEqual(row['observed_sale_price'],14000)
        self.assertEqual(row['sale_source'],'수동')

    def test_duplicate_option_rows_are_not_bulk_updated(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("update products set option_id='96180763733',model='HMP43' where id=2")
        row=next(r for r in self.rows() if r['id']==1)
        self.assertEqual(self.edit(row,{'sale_price':20000},True).status_code,200)
        other=next(r for r in self.rows() if r['id']==2)
        self.assertEqual(other['sale_price'],9820)

    def test_excel_import_keeps_manual_price_and_coupon(self):
        from openpyxl import Workbook
        row=self.rows()[0];self.edit(row,{'sale_price':20000},True)
        wb=Workbook();ws=wb.active
        ws.append(['옵션ID','모델명','판매가','쿠폰적용가','지도가','배송방식'])
        ws.append(['96180763733','HMP43',14000,None,15000,'로켓그로스'])
        with self.svc.connection(True) as (db,service):service._import_excel_products(ws)
        row=self.rows()[0]
        self.assertEqual(row['sale_price'],20000);self.assertEqual(row['observed_sale_price'],14000)
        self.assertEqual(row['sale_source'],'수동')

    def test_reference_cost_change_invalidates_preview_version(self):
        row=self.rows()[0]
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("insert into margin_refs(method,model,cost) values ('로켓그로스','HMP43',7000)")
        self.assertEqual(self.edit(row,{'sale_price':19000},True).status_code,400)
