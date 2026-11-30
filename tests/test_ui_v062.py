"""Read-only UI additions, exact identities, and preservation of stored records."""
import unittest
import test_web_application as webtests
from test_web_application import database

class UiV062Tests(unittest.TestCase):
    setUp=webtests.WebTests.setUp
    rows=webtests.WebTests.rows

    def test_export_scope_does_not_change_display_settings(self):
        with database(self.path) as c:
            c.execute("UPDATE settings SET value='1' WHERE key='product_hide_rocket'")
        before=self.path.read_bytes()
        self.assertEqual(self.rows(),[])
        result=self.c.get('/api/rows/products?export=true')
        self.assertEqual(result.status_code,200)
        self.assertEqual(len(result.json()),3)
        self.assertEqual(before,self.path.read_bytes())

    def test_detail_exact_option_and_version_preserved(self):
        before=self.path.read_bytes()
        data=self.c.get('/api/products/2/history').json()
        self.assertEqual(data['product']['option_id'],'96294832572')
        self.assertEqual(data['product']['exposed_product_id'],'')
        self.assertFalse(data['link'])
        self.assertEqual(data['product']['_version'],self.rows()[1]['_version'])
        self.assertEqual(before,self.path.read_bytes())

    def test_detail_edit_conflict_still_detected(self):
        old=self.c.get('/api/products/1/history').json()['product']
        self.assertEqual(self.c.post('/api/products',json={**old,'note':'first'}).status_code,200)
        before=self.path.read_bytes()
        self.assertEqual(self.c.post('/api/products',json={**old,'note':'stale'}).status_code,400)
        self.assertEqual(before,self.path.read_bytes())

    def test_option_search_metadata_never_uses_sibling(self):
        with database(self.path) as c:
            c.execute("UPDATE products SET seller_product_item_id='11111' WHERE id=1")
            c.execute("UPDATE products SET seller_product_item_id='22222' WHERE id=2")
        rows=[{'option_id':'96294832572','model':'HMP43'}]
        with self.svc.connection() as (db,s):self.svc.search_metadata(db,rows)
        self.assertIn('22222',rows[0]['_search_fields']['seller_product_item_id'])
        self.assertNotIn('11111',rows[0]['_search_fields']['seller_product_item_id'])

if __name__=='__main__':unittest.main()
