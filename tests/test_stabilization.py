import unittest,sys,os,logging,ctypes
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_web_application as webtests
from test_web_application import database,core
import pricing
class StabilizationTests(unittest.TestCase):
    setUp=webtests.WebTests.setUp
    rows=webtests.WebTests.rows
    def test_price_cases(self):
        for coupon,expected in [(None,2000),(12000,-1000),(16000,2000),(0,2000),(-1,2000),(float('nan'),2000)]:
            with self.subTest(coupon=coupon):self.assertEqual(pricing.price_diff(15000,coupon,13000),expected)
    def test_manual_save_and_display(self):
        row=self.rows()[0];row.update(sale_price=15000,coupon_price=12000,map_price=13000)
        self.assertEqual(self.c.post('/api/products',json=row).status_code,200)
        actual=self.rows()[0]
        self.assertEqual(actual['price_diff'],-1000);self.assertEqual(actual['effective_price'],12000)
        self.assertEqual(actual['coupon_source'],'manual')
    def seed_models(self):
        with database(self.path) as c:
            c.executemany('INSERT INTO model_master(model,coupang_price,coupon_price) VALUES (?,13000,11000)',[(x,) for x in ['HMP 42','HMP 410','HMP 2','HMP2L','HDCB-305W','HDCB-315W']])
    def test_exact_matching(self):
        self.seed_models()
        with self.svc.connection() as (db,s):
            for model in ['HMP 42','HMP 410','HMP 2','HMP2L','HDCB-305W','HDCB-315W']:
                self.assertEqual(s._infer_model_from_text(product_name='상품 ('+model+')')[0],model)
            self.assertEqual(s._infer_model_from_text(product_name='비슷한 멀티탭 4구')[0],'')
            self.assertEqual(s._infer_model_from_text(product_name='HMP 42 HMP 410')[0],'')
    def test_shipping_guide(self):
        self.seed_models()
        with self.svc.connection() as (db,s):
            for delivery,expected in [('FREE',16000),('NOT_FREE',13000),('CHARGE_RECEIVED',13000),('CONDITIONAL_FREE',None),(None,None)]:
                self.assertEqual(pricing.new_guide(db,'HMP42',delivery)[1],expected)
            self.assertIsNone(pricing.new_guide(db,'UNKNOWN','FREE')[1])
    def test_api_repeat_manual_model_and_coupon_preserved(self):
        self.seed_models()
        with self.svc.connection(True) as (db,s):
            db.conn.execute("UPDATE products SET coupon_price=12000,map_price=13000 WHERE id=1")
            db.conn.execute("INSERT INTO option_model_map(option_id,model,source) VALUES ('96180763733','HMP 42','manual')")
            details=[{'vendorId':'TEST','sellerProductId':16352926853,'items':[{'itemName':'화이트 3m','rocketGrowthItemData':{'vendorItemId':96180763733,'modelNo':'HMP 410','salePrice':15000}}]}]
            for _ in range(3):s._merge_api_products(db,details)
            row=db.one('SELECT * FROM products WHERE id=1')
            self.assertEqual(row['model'],'HMP 42');self.assertEqual(row['map_price'],13000);self.assertEqual(row['price_diff'],-1000)
            self.assertEqual(row['exposed_product_id'],'9717567691')
    def test_new_api_no_sibling_coupon_or_id(self):
        self.seed_models()
        with self.svc.connection(True) as (db,s):
            details=[{'vendorId':'TEST','sellerProductId':99,'deliveryChargeType':'FREE','items':[{'itemName':'same','vendorItemId':777,'modelNo':'HMP 42','salePrice':15000},{'itemName':'same','vendorItemId':778,'modelNo':'UNKNOWN','salePrice':15000}]}]
            for _ in range(2):s._merge_api_products(db,details)
            row=db.one("SELECT * FROM products WHERE option_id='777'")
            self.assertEqual(row['map_price'],16000);self.assertIsNone(row['coupon_price']);self.assertFalse(row['exposed_product_id'])
            unknown=db.one("SELECT * FROM products WHERE option_id='778'")
            self.assertFalse(unknown['model']);self.assertIsNone(unknown['map_price'])
            self.assertIsNotNone(db.one("SELECT * FROM unmatched_options WHERE option_id='778'"))
    @unittest.skipUnless(os.name=='nt','Windows DPAPI')
    def test_dpapi_roundtrip_and_failure(self):
        secret='synthetic-test-secret'
        value=core.protect_secret(secret);self.assertTrue(value.startswith('dpapi:'));self.assertEqual(core.unprotect_secret(value),secret)
        with patch.object(ctypes.windll.crypt32,'CryptProtectData',return_value=0):
            with self.assertRaisesRegex(ValueError,'암호화'):core.protect_secret(secret)
            response=self.c.post('/api/settings',json={'secret_key':secret,'api_vendor_id':'changed'})
            self.assertEqual(response.status_code,400);self.assertNotIn(secret,response.text)
        self.assertEqual(self.c.get('/api/settings').json()['api_vendor_id'],'TEST')
    def test_legacy_compatibility_and_redaction(self):
        self.assertEqual(core.unprotect_secret('plain64:dGVzdC1zZWNyZXQ='),'test-secret')
        rec=logging.LogRecord('test',40,'',0,'key=%s',('test-secret',),None)
        self.assertNotIn('test-secret',core.SecretFormatter().format(rec))
    def test_legacy_migration(self):
        with database(self.path) as c:c.execute("INSERT INTO settings VALUES ('api_secret_key_enc','plain64:dGVzdC1zZWNyZXQ=')")
        core.migrate_legacy_secrets(self.path)
        with database(self.path) as c:self.assertTrue(c.execute("SELECT value FROM settings WHERE key='api_secret_key_enc'").fetchone()[0].startswith('dpapi:'))
    def test_excel_preserves_missing_coupon_and_uses_shared_calculation(self):
        from openpyxl import Workbook
        wb=Workbook();ws=wb.active
        ws.append(['옵션ID','모델명','판매가','쿠폰적용가','지도가','배송방식'])
        ws.append(['96180763733','HMP43',15000,None,13000,'로켓그로스'])
        with self.svc.connection(True) as (db,service):
            db.conn.execute('UPDATE products SET coupon_price=12000 WHERE id=1')
            service._import_excel_products(ws)
            row=db.one('SELECT * FROM products WHERE id=1')
            self.assertEqual(row['coupon_price'],12000);self.assertEqual(row['price_diff'],-1000)
    def test_guide_column_selected_by_meaning_not_position(self):
        from openpyxl import Workbook
        wb=Workbook();ws=wb.active
        ws.append(['품명','색상 / 모델명','쿠폰적용 등록가','쿠폰적용\n제외 등록가 (네이버/쿠팡/자체몰)'])
        ws.append(['멀티탭','화이트 HMP42',11000,13000])
        with self.svc.connection(True) as (db,service):
            service._import_model_master_sheet(ws,'synthetic.xlsx')
            row=db.one('SELECT * FROM model_master')
            self.assertEqual(row['coupang_price'],13000);self.assertEqual(row['coupon_price'],11000)
    def test_conflicting_option_models_are_reported_without_rebuild(self):
        with self.svc.connection(True) as (db,service):
            db.conn.execute("INSERT INTO products(option_id,model) VALUES ('333','DIFFERENT')")
            before=[tuple(r) for r in db.query('SELECT * FROM products')]
            service._sync_option_model_map_from_products()
            self.assertIsNone(db.one("SELECT * FROM option_model_map WHERE option_id='333'"))
            self.assertEqual(len(pricing.audit_models(db)['option_model_conflicts']),1)
            self.assertEqual(before,[tuple(r) for r in db.query('SELECT * FROM products')])
    def test_hybrid_option_exposure_isolated(self):
        with self.svc.connection(True) as (db,service):
            detail={'vendorId':'TEST','sellerProductId':123,'items':[{'itemName':'same','marketPlaceItemData':{'vendorItemId':701,'productId':801,'salePrice':1000},'rocketGrowthItemData':{'vendorItemId':702,'productId':802,'salePrice':2000}}]}
            service._merge_api_products(db,[detail])
            a=db.one("SELECT * FROM products WHERE option_id='701'");b=db.one("SELECT * FROM products WHERE option_id='702'")
            self.assertEqual(a['exposed_product_id'],'801');self.assertEqual(b['exposed_product_id'],'802')
            self.assertIn('vendorItemId=701',a['link']);self.assertIn('vendorItemId=702',b['link'])
if __name__=='__main__':unittest.main()
