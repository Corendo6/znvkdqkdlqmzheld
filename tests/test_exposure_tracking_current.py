"""Exercise the live business service, not the archived desktop implementation."""
import tempfile, pathlib, unittest, sys, json, sqlite3
from datetime import datetime, timedelta
from unittest.mock import patch, Mock
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import business_core as core
import exposure_tracking as tracking

class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        path=pathlib.Path(self.tmp.name)/'test.db'
        conn=sqlite3.connect(path)
        conn.executescript((pathlib.Path(__file__).parent/'fixtures/web_schema.sql').read_text(encoding='utf-8'));conn.close()
        self.db=core.Database(path);self.addCleanup(self.db.close)
        self.db.set_setting('api_vendor_id','TEST');self.db.set_setting('display_multitap_only','0')
        self.service=core.BusinessService(self.db)
        self.db.conn.execute("INSERT INTO products(id,option_id,registered_product_id,exposed_product_id,fulfillment_type,model,product_name,option_name,link) VALUES (1,'101','100','700','로켓그로스','M','멀티탭','화이트',?)",(self.link('700'),))
        self.db.conn.commit()
    def link(self,pid):return f'https://www.coupang.com/vp/products/{pid}?vendorItemId=101'
    def row(self):return self.db.one('SELECT * FROM products WHERE id=1')
    def events(self):return self.db.query("SELECT * FROM product_events WHERE event_type='exposure_id' ORDER BY id")
    def result(self,pid,day='2026-12-20',**extra):return dict(latest={'101':dict(productId=pid,seenDate=day,**extra)},history={'101':{pid:day}})
    def apply(self,pid,day='2026-12-20',current=False):return self.service._apply_revenue_exposure_map(self.db,self.result(pid,day),source_prefix='rg-list' if current else 'revenue')
    def test_saved_id_changes_and_alert_is_unread_without_duplicates(self):
        self.apply('800');self.apply('800')
        self.assertEqual(self.row()['exposed_product_id'],'800');self.assertEqual(self.row()['link'],self.link('800'))
        self.assertEqual(len(self.events()),1);self.assertIsNone(self.events()[0]['acknowledged_at'])
        self.assertEqual(len(self.service._product_event_rows()),1)
        sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'webapp'))
        import dashboard_read
        alert=next(r for r in dashboard_read.build(self.db,self.service)['issues'] if r['key']=='exposure_alerts')
        self.assertEqual(alert['count'],1)
    def test_manual_id_and_link_stay_but_observed_change_alerts(self):
        self.service._record_exposure(self.db,'101','','100','700',source='manual',row_id=1)
        self.apply('800',current=True);self.apply('800',current=True)
        self.assertEqual(self.row()['exposed_product_id'],'700');self.assertEqual(self.row()['link'],self.link('700'))
        self.assertEqual(len(self.events()),1)
    def test_custom_link_is_not_overwritten(self):
        self.db.conn.execute("UPDATE products SET link='https://example.test/manual' WHERE id=1")
        self.apply('800',current=True)
        self.assertEqual(self.row()['link'],'https://example.test/manual');self.assertEqual(len(self.events()),1)
    def test_acknowledged_change_is_not_repeated_and_return_to_previous_id_alerts(self):
        self.apply('800',current=True);self.db.conn.execute("UPDATE product_events SET acknowledged_at=CURRENT_TIMESTAMP")
        self.apply('800',current=True);self.assertEqual(len(self.service._product_event_rows()),0)
        self.apply('700',current=True);self.assertEqual(len(self.events()),2)
        self.assertEqual((self.events()[1]['old_value'],self.events()[1]['new_value']),('800','700'))
    def test_old_revenue_cannot_reverse_current_or_newer_revenue(self):
        self.apply('800','2026-12-20');self.apply('900','2026-12-19');self.apply('900','2026-12-20')
        self.assertEqual(self.row()['exposed_product_id'],'800')
        self.apply('900',current=True);self.apply('700','2026-12-21')
        self.assertEqual(self.row()['exposed_product_id'],'900');self.assertEqual(len(self.events()),2)
    def test_wrong_seller_and_ambiguous_evidence_do_not_change_or_alert(self):
        for result in [self.result('800',sellerProductId='999'),dict(self.result('800'),ambiguous=['101']),dict(self.result('800'),conflicts={'101':['800','900']})]:
            self.service._apply_revenue_exposure_map(self.db,result)
        self.assertEqual(self.row()['exposed_product_id'],'700');self.assertEqual(self.events(),[])
    def test_missing_id_filled_without_initial_change_alert(self):
        self.db.conn.execute("UPDATE products SET exposed_product_id='',link='' WHERE id=1")
        self.apply('800');self.assertEqual(self.row()['exposed_product_id'],'800');self.assertEqual(self.events(),[])
    def test_actual_detail_merge_tracks_new_pair_without_duplicate_alert(self):
        detail=dict(vendorId='TEST',sellerProductId=100,sellerProductName='멀티탭',items=[dict(itemName='화이트',rocketGrowthItemData=dict(vendorItemId=101,productId=800,salePrice=100))])
        self.service._merge_api_products(self.db,[detail]);self.service._merge_api_products(self.db,[detail])
        self.assertEqual(self.row()['exposed_product_id'],'800');self.assertEqual(len(self.events()),1)
    def test_state_survives_service_restart(self):
        self.apply('800',current=True);self.service=core.BusinessService(self.db);self.apply('800',current=True)
        self.assertEqual(len(self.events()),1)
    def test_product_sync_queries_existing_id_and_exposes_unread_alert(self):
        detail=dict(vendorId='TEST',sellerProductId=100,sellerProductName='멀티탭',items=[dict(itemName='화이트',rocketGrowthItemData=dict(vendorItemId=101,salePrice=100))])
        api=Mock(vendor_id='TEST')
        api.get_all_products.return_value=[detail]
        api.get_product.return_value=dict(detail)
        api.get_revenue_exposure_map.return_value=self.result('800')
        with patch.object(self.service,'_auto_repair_model_links',return_value={}),patch.object(self.service,'_refresh_sale_status_from_api',return_value={}):
            self.service._sync_product_data(api,self.db)
        self.assertEqual(api.get_revenue_exposure_map.call_args.args[0],['101'])
        self.assertEqual(self.row()['exposed_product_id'],'800')
        self.assertEqual(self.db.setting('api_last_exposure_changed'),'1')
        self.assertEqual(len(self.service._product_event_rows()),1)
    def test_other_option_and_business_ledgers_are_not_rewritten(self):
        self.db.conn.execute("INSERT INTO products(id,option_id,registered_product_id,exposed_product_id,model) VALUES (2,'102','100','999','OTHER')")
        before={table:[tuple(r) for r in self.db.query('SELECT * FROM '+table)] for table in ['sales','rg_order_items','rg_inventory_snapshots','inbounds']}
        self.apply('800',current=True)
        self.assertEqual(self.db.one('SELECT exposed_product_id FROM products WHERE id=2')[0],'999')
        for table,rows in before.items():self.assertEqual(rows,[tuple(r) for r in self.db.query('SELECT * FROM '+table)])

if __name__=='__main__':unittest.main()
