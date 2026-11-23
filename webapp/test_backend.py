import json
import os
import sqlite3
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from backend import snapshot,create_app,legacy_dashboard,ReadDB


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ['WEB_TEST_DB'])
        cls.before=cls.path.read_bytes()
    def test_counts_match_existing_dashboard(self):
        data=snapshot(self.path)
        self.assertEqual(data['counts']['total'],len(data['products']))
        self.assertEqual(data['counts']['selling'],sum(p['sale_status']=='판매중' for p in data['products']))
        with sqlite3.connect(self.path) as conn:
            conn.row_factory=sqlite3.Row
            old=legacy_dashboard()();old.db=ReadDB(conn)
            self.assertEqual([p['id'] for p in data['products']],[p['id'] for p in old._visible_product_rows()])
            self.assertEqual([e['id'] for e in data['events']],[e['id'] for e in old._product_event_rows(limit=500)])
        self.assertNotIn('secret',json.dumps(data).lower())
        self.assertEqual(self.before,self.path.read_bytes())
    def test_access_and_write_routes(self):
        client=TestClient(create_app(self.path,'test-session'))
        self.assertEqual(client.get('/api/dashboard').status_code,401)
        headers={'Authorization':'Bearer test-session'}
        self.assertEqual(client.get('/api/dashboard',headers=headers).status_code,200)
        self.assertEqual(client.get('/api/dashboard',headers={**headers,'Origin':'https://example.com'}).status_code,403)
        self.assertEqual(client.get('/api/dashboard',headers={**headers,'Host':'evil.example'}).status_code,400)
        self.assertEqual(client.post('/api/dashboard',headers=headers).status_code,405)
        self.assertEqual(client.get('/api/settings',headers=headers).status_code,404)
        self.assertEqual(client.get('/').status_code,200)
    def test_ack_and_missing_database(self):
        self.assertGreaterEqual(len(snapshot(self.path,True)['events']),len(snapshot(self.path)['events']))
        missing=self.path.parent/'nonexistent-web-test.db'
        client=TestClient(create_app(missing,'t'))
        self.assertEqual(client.get('/api/dashboard',headers={'Authorization':'Bearer t'}).status_code,503)
        self.assertFalse(missing.exists())

if __name__=='__main__': unittest.main()
