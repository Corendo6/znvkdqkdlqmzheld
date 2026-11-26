"""Headless migration contracts. Isolated synthetic SQLite; never call Coupang."""
import ast
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
os.environ['COUPANG_MANAGER_PORTABLE']='1'
sys.path.insert(0,str(ROOT/'webapp'))
from backend import create_app
from service import Application,core,fingerprint,rocket_inventory
from fastapi.testclient import TestClient


@contextmanager
def database(*args,**kwargs):
    conn=sqlite3.connect(*args,**kwargs)
    try:
        with conn:yield conn
    finally:conn.close()


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'test.db'
        with database(self.path) as c:
            c.executescript((ROOT/'tests/fixtures/web_schema.sql').read_text(encoding='utf-8'))
            c.executemany('INSERT INTO settings VALUES (?,?)',[('api_vendor_id','TEST'),('display_multitap_only','0'),('product_hide_rocket','0')])
            c.executemany('INSERT INTO products(id,model,product_name,option_name,option_id,registered_product_id,exposed_product_id,fulfillment_type,sale_status,sale_price,map_price,link) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',[
                (1,'HMP43','개별 메인 멀티탭','화이트 3m','96180763733','16352926853','9717567691','로켓그로스','판매중',16200,15000,'https://www.coupang.com/vp/products/9717567691?vendorItemId=96180763733'),
                (2,'HMP32','개별 멀티탭','화이트 1.5m','96294832572','16407315252','','로켓그로스','미확인',9820,None,''),
                (3,'C50','USB 메모리','64GB','333','300','','로켓그로스','판매중',5000,None,'')])
            c.execute("INSERT INTO fulfillment_rates(tier_label,min_price,max_price,size_type,shipping_current,inout_current) VALUES ('기본',0,NULL,'극소형',2000,1500)")
            rocket_inventory.save_snapshot(c,'TEST',[
                {'option_id':oid,'orderable_quantity':5,'sales_30':30,'external_sku_id':''}
                for oid in ('96180763733','96294832572','333')])
        self.app=create_app(self.path,'test-token')
        self.svc=self.app.state.service
        self.c=TestClient(self.app)
        self.addCleanup(self.c.close)
        self.c.headers['Authorization']='Bearer test-token'

    def rows(self,table='products'):return self.c.get('/api/rows/'+table).json()

    def test_read_routes_leave_every_table_and_file_unchanged(self):
        before=self.path.read_bytes()
        for path in ('dashboard','rows/products','inventory','margin','sales/coverage','sales/compare?base=2026-10-02&previous=2026-10-01','settings','jobs','logs','products/1/history','products/fields','export/products'):
            with self.subTest(path=path):self.assertEqual(self.c.get('/api/'+path).status_code,200)
        self.assertEqual(before,self.path.read_bytes())

    def test_auth_origin_host_checks(self):
        self.assertEqual(self.c.get('/api/settings',headers={'Authorization':''}).status_code,401)
        self.assertEqual(self.c.post('/api/products',json={},headers={'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.c.get('/api/dashboard',headers={'Host':'evil.example'}).status_code,400)
        self.assertEqual(self.c.get('/api/settings',headers={'Origin':'http://testserver'}).status_code,200)

    def test_edit_tracks_exact_option_without_changing_other_rows(self):
        old=self.rows();target=old[1]
        result=self.c.post('/api/products',json={**target,'exposed_product_id':'9876543210','sale_status':'판매중'})
        self.assertEqual(result.status_code,200,result.text)
        current={r['id']:r for r in self.rows()}
        for r in old:
            if r['id']!=target['id']:self.assertEqual(current[r['id']],r)
        self.assertEqual(self.c.get('/api/products/2/history').json()['link'],'https://www.coupang.com/vp/products/9876543210?vendorItemId=96294832572')
        with database(self.path) as c:
            history=c.execute('SELECT option_id,exposed_product_id,source FROM product_exposure_history').fetchone()
            self.assertEqual(history,('96294832572','9876543210','manual'))
        self.assertEqual(self.c.post('/api/products',json=target).status_code,400)

    def test_preserve_manual_link_when_editing_price(self):
        with database(self.path) as c:
            c.execute("UPDATE products SET link=link||'&itemId=123' WHERE id=1")
        row=self.rows()[0];link=row['link']
        self.assertEqual(self.c.post('/api/products',json={**row,'coupon_price':15000}).status_code,200)
        self.assertEqual(self.rows()[0]['link'],link)

    def test_cross_option_link_is_rejected(self):
        row=self.rows()[1];before=self.path.read_bytes()
        result=self.c.post('/api/products',json={**row,'exposed_product_id':'9717567691','link':'https://www.coupang.com/vp/products/9717567691?vendorItemId=96180763733'})
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.path.read_bytes(),before)

    def test_missing_link_stays_unknown(self):
        self.assertEqual(self.c.get('/api/products/2/history').json()['link'],'')

    def test_status_history_and_acknowledgment(self):
        row=self.rows()[0]
        self.assertEqual(self.c.post('/api/products',json={**row,'sale_status':'품절'}).status_code,200)
        events=self.c.get('/api/dashboard').json()['events']
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['new_value'],'품절')
        self.assertEqual(self.c.post('/api/events/acknowledge',json={'ids':[events[0]['id']]}).status_code,200)
        self.assertFalse(self.c.get('/api/dashboard').json()['events'])

    def test_filter_applies_inventory_and_margin(self):
        self.c.post('/api/settings',json={'display_multitap_only':'1'})
        for path in ('rows/products','inventory','margin'):
            with self.subTest(path=path):self.assertNotIn('333',{r['option_id'] for r in self.c.get('/api/'+path).json()})

    def test_pending_input_is_atomic(self):
        result=self.c.post('/api/inventory/pending',json={'option_ids':['96180763733',''],'quantity':5})
        self.assertEqual(result.status_code,400)
        with database(self.path) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM rg_replenishment').fetchone()[0],0)
        result=self.c.post('/api/inventory/pending',json={'option_ids':['96180763733'],'quantity':12,'pack':3})
        self.assertEqual(result.status_code,200,result.text)
        row=next(r for r in self.c.get('/api/inventory').json() if r['option_id']=='96180763733')
        self.assertEqual(row['pending'],12)

    def test_profile_copied_size_and_calculator_parity(self):
        result=self.c.post('/api/margin/profile',json={'model':'HMP43','manual_cost':10000,'copied_size':'극소형 - 182*311*49(mm), 455g'})
        self.assertEqual(result.status_code,200,result.text)
        row=next(r for r in self.c.get('/api/margin').json() if r['model']=='HMP43')
        self.assertEqual(row['size'],'극소형')
        expected=round(16200*(1-7.8*1.1/100))-10000-3500*1.1
        self.assertAlmostEqual(row['margin'],expected)
        calculated=self.c.post('/api/margin/calculate',json={'method':'로켓그로스','sale':16200,'cost':10000,'shipping':2000,'inout':1500,'commission':7.8}).json()
        self.assertAlmostEqual(calculated['margin'],expected)

    def test_blank_profile_preserves_values_and_stale_form_is_rejected(self):
        old=self.c.get('/api/margin').json()[0]
        self.assertEqual(self.c.post('/api/margin/profile',json={'model':old['model'],'manual_cost':10000,'size_type':'극소형','_profile_version':old['_profile_version']}).status_code,200)
        self.assertEqual(self.c.post('/api/margin/profile',json={'model':old['model'],'manual_cost':20000,'_profile_version':old['_profile_version']}).status_code,400)
        self.assertEqual(self.c.post('/api/margin/profile',json={'model':old['model'],'manual_cost':'','size_type':''}).status_code,200)
        current=next(r for r in self.c.get('/api/margin').json() if r['model']==old['model'])
        self.assertEqual((current['cost'],current['size']),(10000,'극소형'))

    def test_urgent_stock_matches_existing_rule(self):
        with database(self.path) as c:
            rocket_inventory.save_snapshot(c,'TEST',[{'option_id':'96180763733','orderable_quantity':0,'sales_30':50}])
        row=self.c.get('/api/inventory').json()[0]
        self.assertEqual(row['state'],'품절')
        self.assertTrue(row['urgent'])

    def test_backend_is_headless(self):
        import subprocess
        proc=subprocess.run([sys.executable,'-c',"import sys;sys.path.insert(0,'webapp');import backend;assert 'tkinter' not in sys.modules;print('headless')"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_csv_rollback_on_later_bad_row(self):
        content='sale_date,model,revenue,orders,quantity\n2026-11-01,M,100,1,1\nbad,M,200,1,2'.encode()
        self.assertEqual(self.c.post('/api/import/csv',content=content).status_code,400)
        self.assertEqual(self.rows('sales'),[])
        self.assertEqual(len(list((self.path.parent/'backups').glob('*.db'))),1)

    def test_nested_legacy_commits_cannot_partially_save_import(self):
        from openpyxl import Workbook
        w=Workbook();w.active.title='one';w.create_sheet('two');b=io.BytesIO();w.save(b)
        def fake(service,ws,*args):
            service.db.conn.execute("INSERT INTO inbounds(inbound_date,model,quantity) VALUES ('2026-11-01','M',2)")
            service.db.conn.commit()
            if ws.title=='two':raise ValueError('late failure')
            return {'inserted':1}
        with patch.object(core.BusinessService,'_import_model_master_sheet',fake):
            self.assertEqual(self.c.post('/api/import/models',content=b.getvalue()).status_code,400)
        self.assertEqual(self.rows('inbounds'),[])

    def test_model_mapping_materializes_only_selected_option(self):
        with database(self.path) as c:
            c.execute("INSERT INTO sales_pending(sale_date,option_id,method,revenue,orders,quantity) VALUES ('2026-11-01','111','로켓그로스',100,1,1)")
            c.execute("INSERT INTO sales_pending(sale_date,option_id,method,revenue,orders,quantity) VALUES ('2026-11-01','222','로켓그로스',200,1,2)")
        result=self.c.post('/api/mapping/assign',json={'option_ids':['111'],'model':'MODEL'})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual([r['option_id'] for r in self.rows('sales')],['111'])
        self.assertEqual([r['option_id'] for r in self.rows('sales_pending')],['222'])

    def test_negative_sales_and_unrelated_data_preserved(self):
        before=self.rows()
        r=self.c.post('/api/sales',json={'sale_date':'2026-11-01','model':'HMP43','method':'로켓그로스','revenue':-100,'orders':-1,'quantity':-1})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.rows('sales')[0]['quantity'],-1)
        self.assertEqual(before,self.rows())

    def test_delete_is_versioned_and_backed_up(self):
        r=self.rows()[0]
        self.assertEqual(self.c.post('/api/delete/products',json={'items':[{'id':r['id'],'_version':'old'}]}).status_code,400)
        self.assertEqual(self.c.post('/api/delete/products',json={'items':[r]}).status_code,200)
        backup=next((self.path.parent/'backups').glob('*.db'))
        with database(backup) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0],3)
        with database(self.path) as c:self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_settings_keys_are_never_returned(self):
        with patch.object(core,'protect_secret',side_effect=lambda x:'enc:'+x):
            self.assertEqual(self.c.post('/api/settings',json={'access_key':'TOPACCESS','secret_key':'TOPSECRET'}).status_code,200)
        response=self.c.get('/api/settings')
        self.assertTrue(response.json()['access_key_saved'])
        self.assertNotIn('TOP',response.text)
        self.assertEqual(self.c.post('/api/settings',json={'unexpected':'value'}).status_code,400)

    def test_date_limits_and_unknown_days(self):
        for path in ('sales/compare?base=2026-11-01&previous=2026-11-01','sales/compare?base=bad&previous=2026-10-01'):
            self.assertEqual(self.c.get('/api/'+path).status_code,400)
        report=self.c.get('/api/sales/compare?base=2026-11-02&previous=2026-11-01').json()
        self.assertFalse(report['comparable']);self.assertIsNone(report['base']['quantity'])

    def test_sales_search_uses_exact_option_and_multitap_filter(self):
        with database(self.path) as c:
            c.executemany('INSERT INTO sales(sale_date,model,method,revenue,quantity,option_id) VALUES (?,?,?,?,?,?)',[
                ('2026-11-01','HMP43','로켓그로스',100,1,'96180763733'),
                ('2026-11-01','HMP43','로켓그로스',100,1,'999999'),
                ('2026-11-01','C50','로켓그로스',100,1,'333')])
        self.c.post('/api/settings',json={'display_multitap_only':'1'})
        rows=self.rows('sales')
        self.assertEqual(len(rows),2)
        self.assertIn('9717567691',rows[0]['_search_fields']['exposed_product_id'])
        self.assertEqual(rows[1]['_search_fields']['exposed_product_id'],'')

    def test_api_job_failure_releases_busy_state(self):
        with patch.object(core.BusinessService,'_credentials_from_db',return_value=('TEST','a','b')),patch.object(core,'CoupangAPI',side_effect=RuntimeError('failed')):
            result=self.c.post('/api/jobs',json={'scope':'test'})
            self.assertEqual(result.status_code,200)
            for _ in range(100):
                if not self.svc.job['busy']:break
                time.sleep(.01)
            self.assertFalse(self.svc.job['busy'])
            self.assertEqual(self.svc.job['message'],'조회 실패')

    def test_job_cancellation_and_single_writer(self):
        entered=threading.Event()
        class FakeAPI:
            def __init__(this,*args):this.vendor_id='TEST'
            def check_cancelled(this):
                if this.cancel_event.is_set():raise core.CoupangAPICancelled()
            def test_connection(this):
                entered.set();this.cancel_event.wait(3);this.check_cancelled()
        with patch.object(core.BusinessService,'_credentials_from_db',return_value=('TEST','a','b')),patch.object(core,'CoupangAPI',FakeAPI):
            self.assertEqual(self.c.post('/api/jobs',json={'scope':'test'}).status_code,200)
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.c.post('/api/jobs',json={'scope':'test'}).status_code,400)
            self.assertEqual(self.c.post('/api/settings',json={'commission_rate':9}).status_code,400)
            self.assertEqual(self.c.get('/api/dashboard').status_code,200)
            self.c.post('/api/jobs/cancel')
            for _ in range(100):
                if not self.svc.job['busy']:break
                time.sleep(.01)
            self.assertFalse(self.svc.job['busy'])
            self.assertIn('취소',self.svc.job['message'])

    def test_reset_requires_confirmation_and_missing_seed_preserves_data(self):
        before=self.path.read_bytes()
        with patch.object(core,'STARTER_DB',self.path.parent/'missing.db'):
            self.assertEqual(self.c.post('/api/reset',json={'confirmation':'초기화'}).status_code,400)
        self.assertEqual(self.path.read_bytes(),before)


class ReuseContractTests(unittest.TestCase):
    def test_extracted_methods_and_api_match_frozen_v050(self):
        source=ROOT/'legacy_backup/coupang_manager.pyw'
        if not source.exists():source=ROOT/'coupang_manager.pyw'
        old=ast.parse(source.read_text(encoding='utf-8-sig'))
        new=ast.parse((ROOT/'business_core.py').read_text(encoding='utf-8-sig'))
        old_cls={n.name:n for n in old.body if isinstance(n,ast.ClassDef)}
        new_cls={n.name:n for n in new.body if isinstance(n,ast.ClassDef)}
        self.assertEqual(ast.dump(old_cls['CoupangAPI']),ast.dump(new_cls['CoupangAPI']))
        methods={n.name:n for n in old_cls['CoupangManager'].body if isinstance(n,ast.FunctionDef)}
        for node in new_cls['BusinessService'].body:
            if isinstance(node,ast.FunctionDef) and node.name!='__init__':
                # v0.6.1 intentionally replaces these rules; behavioral contracts live in test_stabilization.
                if node.name in {'_resolve_model_for_option','_infer_model_from_text','_import_model_master_sheet','_import_excel_products','_merge_api_products','_sync_option_model_map_from_products','_merge_failed_list_products'}:continue
                with self.subTest(method=node.name):self.assertEqual(ast.dump(node),ast.dump(methods[node.name]))

    def test_inventory_pure_functions_match(self):
        old_path=ROOT/'legacy_backup/rocket_inventory.py'
        if not old_path.exists():old_path=ROOT/'rocket_inventory.py'
        old={n.name:ast.dump(n) for n in ast.parse(old_path.read_text(encoding='utf-8-sig')).body if isinstance(n,ast.FunctionDef)}
        for n in ast.parse((ROOT/'inventory_core.py').read_text(encoding='utf-8')).body:
            if isinstance(n,ast.FunctionDef):self.assertEqual(ast.dump(n),old[n.name])

if __name__=='__main__':unittest.main()
