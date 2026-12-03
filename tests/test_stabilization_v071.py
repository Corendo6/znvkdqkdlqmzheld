import unittest, sqlite3, io
import test_inbound_v070 as base
LONG_NO=base.LONG_NO
from contextlib import closing
import inbound_core as inc
from service import Application

class Stabilization071(unittest.TestCase):
    setUp=base.InboundTests.setUp
    def test_conflict_blocks_whole_shipment(self):
        for field,a,b in [('expected_date','2026-12-10','2026-12-11'),('center','A','B'),('arrived_date','2026-12-10','2026-12-11'),('box_count',1,2)]:
            rows=[['shipment_no','option_id',field],[LONG_NO,'111',a],[LONG_NO,'222',b],['OTHER','111',a]]
            with closing(sqlite3.connect(self.path)) as c, c:
                groups,errors=inc.parse_table(rows)
                self.assertTrue(groups[LONG_NO].get('invalid'),field)
                self.assertIn('line',errors[0])
                out=inc.commit_import(c,rows,{},'test')
                self.assertEqual(out['created'],1 if field=='expected_date' else 0)
                self.assertEqual(c.execute('select count(*) from inbound_shipments where shipment_no=?',(LONG_NO,)).fetchone()[0],0)

    def test_bad_item_invalidates_before_and_after_rows(self):
        for bad_first in (True,False):
            good=[LONG_NO,'111',1];bad=[LONG_NO,'222',-1]
            groups,errors=inc.parse_table([['shipment_no','option_id','planned_qty'],*([bad,good] if bad_first else [good,bad])])
            self.assertTrue(groups[LONG_NO].get('invalid'))

    def test_precision_numeric_and_exponent_rejected(self):
        for value in (int(LONG_NO),float(LONG_NO),'1e18','1E+18'):
            with self.subTest(value=value),self.assertRaises(ValueError):inc.shipment_number(value)
        self.assertEqual(inc.shipment_number(LONG_NO),LONG_NO)

    def test_csv_repeat_keeps_legitimate_equal_rows(self):
        raw=b'sale_date,model,revenue,orders,quantity\n2026-12-01,M,100,1,1\n2026-12-01,M,100,1,1'
        first=self.c.post('/api/import/csv',content=raw)
        self.assertEqual(first.status_code,200,first.text)
        second=self.c.post('/api/import/csv',content=raw)
        self.assertTrue(second.json().get('duplicate'))
        with closing(sqlite3.connect(self.path)) as c, c:self.assertEqual(c.execute('select count(*),sum(revenue) from sales').fetchone(),(2,200))

    def test_csv_invalid_rows_abort_without_import_marker(self):
        for bad in ['bad,M,1,1,1,로켓그로스','2026-12-01,M,-1,1,1,로켓그로스','2026-12-01,M,1,1.5,1,로켓그로스','2026-12-01,M,1,1,1,UNKNOWN']:
            raw=('sale_date,model,revenue,orders,quantity,method\n2026-12-01,M,1,1,1,로켓그로스\n'+bad).encode()
            response=self.c.post('/api/import/csv',content=raw)
            self.assertEqual(response.status_code,400,response.text)
            self.assertIn('3행',response.json()['detail'])
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('select count(*) from sales').fetchone()[0],0)
            self.assertEqual(c.execute("select count(*) from settings where key like 'sales_csv_import:%'").fetchone()[0],0)

    def test_csv_storage_failure_rolls_back_all_rows(self):
        from unittest.mock import patch
        from service import rocket_sales
        calls=[]
        def fail(*args):
            calls.append(1)
            if len(calls)==2:raise ValueError('test failure')
        with patch.object(rocket_sales,'prefer_external_sale',side_effect=fail):
            r=self.c.post('/api/import/csv',content=b'sale_date,model,revenue,orders,quantity\n2026-12-01,M,1,1,1\n2026-12-01,N,1,1,1')
        self.assertEqual(r.status_code,400)
        with closing(sqlite3.connect(self.path)) as c:self.assertEqual(c.execute('select count(*) from sales').fetchone()[0],0)

    def test_xlsx_conflicting_import_revalidates_and_preserves_existing(self):
        from openpyxl import Workbook
        with closing(sqlite3.connect(self.path)) as c,c:
            inc.create(c,{'shipment_no':LONG_NO,'center':'original','items':[{'model':'M','planned_qty':7}]})
        w=Workbook();w.active.append(['shipment_no','model','expected_date'])
        w.active.append([LONG_NO,'M','2026-12-10']);w.active.append([LONG_NO,'N','2026-12-11'])
        out=io.BytesIO();w.save(out);w.close()
        rows=Application.table_rows(out.getvalue(),'test.xlsx')
        with closing(sqlite3.connect(self.path)) as c,c:
            before=c.execute('select * from inbound_shipments').fetchall()
            result=inc.commit_import(c,rows,{LONG_NO:'update'})
            self.assertEqual(result['updated'],[])
            self.assertEqual(c.execute('select * from inbound_shipments').fetchall(),before)

    def test_all_bad_group_is_visible_and_line_numbers_preserved(self):
        rows=[[],['shipment_no','model','planned_qty'],[],[LONG_NO,'M',-1],['','M',2]]
        with closing(sqlite3.connect(self.path)) as c:
            p=inc.preview(c,rows)
        self.assertTrue(p['groups'][0]['invalid'])
        self.assertEqual([e['line'] for e in p['errors']],[4,5])

class Protection071(unittest.TestCase):
    def test_startup_preserves_mapping_and_link_and_rejects_ambiguity(self):
        import tempfile
        from service import core
        with tempfile.TemporaryDirectory() as folder:
            path=__import__('pathlib').Path(folder)/'db.sqlite'
            with closing(sqlite3.connect(path)) as c:
                c.executescript((base.ROOT/'tests/fixtures/web_schema.sql').read_text(encoding='utf-8'))
            db=core.Database(path)
            db.conn.execute("INSERT INTO products(option_id,model,exposed_product_id,link) VALUES ('100','OLD','900','https://www.coupang.com/vp/products/900?vendorItemId=100&manual=1')")
            db.conn.execute("INSERT INTO products(option_id,model) VALUES ('200','A'),('200','B')")
            db.conn.execute("INSERT OR REPLACE INTO option_model_map(option_id,model,source) VALUES ('100','NEW','manual')")
            db.conn.commit();db.close()
            db=core.Database(path)
            try:
                self.assertEqual(db.one("SELECT model FROM option_model_map WHERE option_id='100'")[0],'NEW')
                self.assertIsNone(db.one("SELECT model FROM option_model_map WHERE option_id='200'"))
                self.assertTrue(db.one("SELECT link FROM products WHERE option_id='100'")[0].endswith('&manual=1'))
                import gross_margin
                context=gross_margin.load_context(db)
                self.assertEqual(gross_margin.evaluate({'option_id':'100','model':'OLD','sale_price':1000},context)['model'],'NEW')
            finally:db.close()

    def test_xlsx_text_preserved_numeric_refused(self):
        from openpyxl import Workbook
        for number,valid in [(LONG_NO,True),(int(LONG_NO),False),(float(LONG_NO),False)]:
            w=Workbook();w.active.append(['shipment_no','model']);w.active.append([number,'M'])
            out=io.BytesIO();w.save(out);w.close()
            groups,errors=inc.parse_table(Application.table_rows(out.getvalue(),'test.xlsx'))
            self.assertEqual(not bool(errors),valid)
            if valid:self.assertIn(LONG_NO,groups)

if __name__=='__main__':unittest.main()
