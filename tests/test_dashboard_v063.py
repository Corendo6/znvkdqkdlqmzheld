"""v0.6.3 read-only dashboard, ledger equality and exact product navigation contracts."""
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch
import test_web_application as webtests
from test_web_application import database
import dashboard_read
import rocket_sales

class DashboardTests(unittest.TestCase):
    setUp=webtests.WebTests.setUp
    rows=webtests.WebTests.rows

    def cover(self,*days,legacy=False):
        with database(self.path) as c:c.executemany('INSERT OR REPLACE INTO '+('rg_sales_legacy_coverage' if legacy else 'rg_sales_coverage')+' VALUES (?,?,?)',[('TEST',d,'2026-11-30T12:00:00+09:00') for d in days])

    def raw(self,day,qty,amount,oid='96180763733',order='1'):
        with database(self.path) as c:c.execute('INSERT INTO rg_order_items VALUES (?,?,?,?,?,?,?,?)',('TEST',order,oid,day,'동일 상품명',qty,str(amount),'2026-11-30T12:00:00+09:00'))

    def dashboard(self):
        with patch('rocket_sales.today_kst',return_value=date(2026,12,1)):
            response=self.c.get('/api/operations-dashboard');self.assertEqual(response.status_code,200,response.text);return response.json()

    def test_missing_is_not_zero_even_when_partial_orders_exist(self):
        self.raw('2026-11-30',30,3000)
        r=self.dashboard();self.assertIsNone(r['comparison']['base']['revenue']);self.assertIsNone(r['reconciliation']);self.assertEqual(r['coverage']['percent'],0)

    def test_completed_zero_and_unverified_are_distinct(self):
        self.cover('2026-11-30');self.cover('2026-11-29',legacy=True)
        r=self.dashboard();self.assertEqual(r['comparison']['base']['quantity'],0);self.assertFalse(r['comparison']['comparable'])
        self.assertEqual(len(r['coverage']['never_collected_dates']),28);self.assertEqual(len(r['coverage']['unverified_dates']),1)

    def test_totals_deltas_trend_and_ledger_exactly_match(self):
        self.cover('2026-11-29','2026-11-30');self.raw('2026-11-29',2,'200',order='old');self.raw('2026-11-30',5,'500')
        with self.svc.connection(write=True) as (db,s):rocket_sales.rebuild_sales(db.conn,'TEST')
        before=self.path.read_bytes();r=self.dashboard();d=r['comparison']
        existing=self.c.get('/api/sales/compare?base=2026-11-30&previous=2026-11-29').json()
        self.assertEqual(d,existing);self.assertEqual(d['base']['revenue'],500);self.assertEqual(d['quantity_delta'],3);self.assertEqual(d['revenue_percent'],150)
        self.assertEqual(len(d['trend']),5);self.assertEqual(d['trend'][0]['date'],'2026-11-26');self.assertTrue(r['reconciliation']['matches']);self.assertEqual(before,self.path.read_bytes())

    def test_manual_other_source_never_double_counted(self):
        self.cover('2026-11-30');self.raw('2026-11-30',1,100)
        with database(self.path) as c:c.execute("INSERT INTO sales(sale_date,model,method,quantity,revenue,option_id,source) VALUES ('2026-11-30','HMP43','로켓그로스',999,99999,'96180763733','manual')")
        r=self.dashboard();self.assertEqual(r['comparison']['base']['revenue'],100);self.assertFalse(r['reconciliation']['matches']);self.assertEqual(r['reconciliation']['ledger_revenue'],0)

    def test_top_options_never_merge_same_names(self):
        self.cover('2026-11-29','2026-11-30');self.raw('2026-11-30',5,500);self.raw('2026-11-29',9,900,oid='96294832572',order='old')
        d=self.dashboard()['comparison'];self.assertEqual(d['increases'][0]['option_id'],'96180763733');self.assertEqual(d['decreases'][0]['option_id'],'96294832572');self.assertFalse(d['decreases'][0]['verified_link'])

    def test_coverage_thirty_day_boundary(self):
        self.cover('2026-10-31','2026-11-01','2026-11-30','2026-12-01')
        c=self.dashboard()['coverage'];self.assertEqual(c['total'],30);self.assertEqual(c['count'],2);self.assertAlmostEqual(c['percent'],100/15)

    def test_dashboard_does_not_write_or_collect(self):
        before=self.path.read_bytes()
        with patch('rocket_sales.collect_orders',side_effect=AssertionError('Unexpected collection')):self.dashboard()
        self.assertEqual(before,self.path.read_bytes())

    def test_option_navigation_ignores_display_hiding_but_exact_id_only(self):
        with database(self.path) as c:c.execute("UPDATE settings SET value='1' WHERE key='product_hide_rocket'")
        r=self.c.get('/api/product-candidates?option_id=96294832572').json();self.assertEqual(len(r),1);self.assertEqual(r[0]['id'],2);self.assertFalse(r[0]['verified_link'])
        self.assertEqual(self.c.get('/api/product-candidates?option_id=9629').json(),[])

    def test_duplicate_candidates_no_arbitrary_link(self):
        with database(self.path) as c:c.execute("INSERT INTO products(model,product_name,option_name,option_id,fulfillment_type) VALUES ('HMP43','다른 관리 행','3m','96180763733','로켓그로스')")
        self.cover('2026-11-29','2026-11-30');self.raw('2026-11-30',1,100)
        r=self.c.get('/api/product-candidates?option_id=96180763733').json();self.assertEqual(len(r),2)
        d=self.dashboard()['comparison']['rows'][0];self.assertEqual(d['candidate_count'],2);self.assertFalse(d['verified_link'])

    def test_status_errors_not_counted_as_normal(self):
        with database(self.path) as c:c.execute("UPDATE products SET sale_status_error='429' WHERE id=1")
        d=self.dashboard();self.assertEqual(d['counts']['selling'],1);issues={r['key']:r for r in d['issues']};self.assertEqual(issues['api_errors']['row_ids'],[1])

    def test_issue_counts_and_sales_unmapped_unique_options(self):
        with database(self.path) as c:c.execute("UPDATE products SET model='',sale_price=NULL,map_price=NULL WHERE id=2")
        self.raw('2026-11-30',2,20,oid='96294832572');self.raw('2026-11-29',2,20,oid='96294832572',order='old')
        d=self.dashboard();issues={r['key']:r for r in d['issues']};self.assertEqual(issues['missing_model']['row_ids'],[2]);self.assertEqual(issues['sales_unmapped']['option_ids'],['96294832572'])

    def test_auth_required(self):
        self.c.headers.clear();self.assertEqual(self.c.get('/api/operations-dashboard').status_code,401);self.assertEqual(self.c.get('/api/product-candidates?option_id=1').status_code,401)

class LinkTests(unittest.TestCase):
    def test_valid_manual_link_preserved(self):
        url='https://www.coupang.com/vp/products/123?vendorItemId=456&itemId=789'
        row=dict(option_id='456',exposed_product_id='123',link=url);self.assertEqual(dashboard_read.verified_link(row),url);self.assertEqual(row['link'],url)
    def test_foreign_option_conflict_invalid_domain_duplicate_ids_rejected(self):
        for url in ['https://www.coupang.com/vp/products/123?vendorItemId=999','https://www.coupang.com/vp/products/999?vendorItemId=456','https://evil.test/vp/products/123?vendorItemId=456','https://www.coupang.com/vp/products/123?vendorItemId=456&vendorItemId=999','javascript:alert(1)']:
            self.assertEqual(dashboard_read.verified_link(dict(option_id='456',exposed_product_id='123',link=url)),'')
    def test_no_registered_id_fallback(self):
        self.assertEqual(dashboard_read.verified_link(dict(option_id='456',registered_product_id='123')),'')
    def test_correct_exposure_can_generate_exact_option_link(self):
        self.assertEqual(dashboard_read.verified_link(dict(option_id='456',exposed_product_id='123')),'https://www.coupang.com/vp/products/123?vendorItemId=456')

if __name__=='__main__':unittest.main()
