"""v0.7.0 inbound shipment contracts. Isolated synthetic SQLite; never calls Coupang."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
os.environ['COUPANG_MANAGER_PORTABLE'] = '1'
sys.path.insert(0, str(ROOT / 'webapp'))
sys.path.insert(0, str(ROOT))
from backend import create_app
from service import rocket_inventory
import inbound_core
from fastapi.testclient import TestClient

TODAY = date(2026, 12, 9)  # Wednesday; week (Sunday-first) is 12-06 .. 12-12
LONG_NO = '1129602885290557440'


def table_dump(path, table):
    with closing(sqlite3.connect(path)) as c:
        return c.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()


class InboundTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'test.db'
        with closing(sqlite3.connect(self.path)) as c, c:
            c.executescript((ROOT / 'tests/fixtures/web_schema.sql').read_text(encoding='utf-8'))
            c.executemany('INSERT INTO settings VALUES (?,?)', [('api_vendor_id', 'TEST'), ('display_multitap_only', '0'), ('product_hide_rocket', '0')])
            c.executemany('INSERT INTO products(id,model,product_name,option_name,option_id,fulfillment_type,sale_status) VALUES (?,?,?,?,?,?,?)', [
                (1, 'HMP3L', '멀티탭', '화이트 1.5m', '111', '로켓그로스', '판매중'),
                (2, 'HMP4L', '멀티탭', '화이트 3m', '222', '로켓그로스', '판매중'),
                (3, 'HMP3L', '멀티탭 유사상품', '화이트 1.5m', '999', '판매자배송', '판매중')])
            c.executemany('INSERT INTO inbounds(inbound_date,category,model,quantity,memo) VALUES (?,?,?,?,?)', [
                ('2026-10-01', '멀티탭', 'HMP3L', 120, None), ('2026-09-20', '케이블', 'C50', -1, 'Excel 가져오기')])
            rocket_inventory.save_snapshot(c, 'TEST', [{'option_id': oid, 'orderable_quantity': 5, 'sales_30': 30, 'external_sku_id': ''} for oid in ('111', '222')])
        self.legacy_before = table_dump(self.path, 'inbounds')
        patcher = patch.object(inbound_core, 'today_kst', return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = create_app(self.path, 'test-token')
        self.c = TestClient(self.app)
        self.addCleanup(self.c.close)
        self.c.headers['Authorization'] = 'Bearer test-token'

    def save(self, body, status=200):
        r = self.c.post('/api/inbound/shipments', json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def overview(self):
        return self.c.get('/api/inbound/overview').json()

    def shipment(self, sid):
        return next(s for s in self.overview()['shipments'] if s['id'] == sid)

    def base(self, **kw):
        body = {'shipment_no': LONG_NO, 'center': 'A센터', 'expected_date': '2026-12-10', 'status': '입고 예정',
                'items': [{'option_id': '111', 'planned_qty': 250}, {'option_id': '222', 'planned_qty': 200}, {'product_name': '벨크로 타이', 'planned_qty': 500}]}
        body.update(kw)
        return body

    # 17.1 ---------------------------------------------------------------
    def test_create_multi_item_shipment_keeps_long_number_and_links_exact_option(self):
        sid = self.save(self.base())['id']
        s = self.shipment(sid)
        self.assertEqual(s['shipment_no'], LONG_NO)
        self.assertEqual(s['item_count'], 3)
        self.assertEqual(s['planned_total'], 950)
        first = s['items'][0]
        self.assertEqual((first['model'], first['product_name'], first['option_state']), ('HMP3L', '멀티탭 화이트 1.5m', '확인됨'))
        self.assertEqual(s['items'][2]['option_state'], '미입력')
        self.assertEqual(s['items'][2]['model'], '')  # never guessed from the name
        self.assertIn('옵션 ID 미확인', s['checks'])
        self.assertEqual(s['source'], 'manual')

    def test_duplicate_number_is_rejected_on_create_and_update(self):
        self.save(self.base())
        self.assertIn('이미 등록된', self.save(self.base(), 400)['detail'])
        other = self.save(self.base(shipment_no='777'))['id']
        s = self.shipment(other)
        r = self.save({**s, 'shipment_no': LONG_NO, 'id': other}, 400)
        self.assertIn('다른 입고 건', r['detail'])

    def test_shipment_without_external_number_can_be_created_twice(self):
        a = self.save(self.base(shipment_no=''))['id']
        b = self.save(self.base(shipment_no=None))['id']
        self.assertNotEqual(a, b)
        self.assertIsNone(self.shipment(a)['shipment_no'])

    def test_float_or_exponent_number_is_rejected(self):
        with self.assertRaises(ValueError):
            inbound_core.shipment_number(1.1296028852905574e18)
        self.assertIn('형식', self.save(self.base(shipment_no='1.12E+18'), 400)['detail'])

    def test_update_fields_records_events_and_keeps_identity(self):
        sid = self.save(self.base())['id']
        s = self.shipment(sid)
        items = [{**i} for i in s['items']]
        items[0]['planned_qty'] = 260
        body = {**s, 'id': sid, 'center': 'B센터', 'expected_date': '2026-12-15', 'status': '입고 진행', 'items': items}
        result = self.save(body)
        self.assertEqual(result['changed'], ['center', 'expected_date', 'status'])
        after = self.shipment(sid)
        self.assertEqual((after['center'], after['expected_date'], after['status'], after['shipment_no']), ('B센터', '2026-12-15', '입고 진행', LONG_NO))
        self.assertEqual([i['id'] for i in after['items']], [i['id'] for i in s['items']])
        self.assertEqual(after['items'][0]['planned_qty'], 260)
        fields = {e['field'] for e in self.c.get(f'/api/inbound/shipments/{sid}/events').json()}
        self.assertTrue({'center', 'expected_date', 'status', 'created'} <= fields)
        self.assertTrue(any(f.endswith(':planned_qty') for f in fields))

    def test_stale_version_is_rejected(self):
        sid = self.save(self.base())['id']
        s = self.shipment(sid)
        self.save({**s, 'id': sid, 'center': 'B센터'})
        self.assertIn('변경', self.save({**s, 'id': sid, 'center': 'C센터'}, 400)['detail'])

    def test_header_and_items_are_atomic(self):
        bad = self.base(items=[{'option_id': '111', 'planned_qty': 10}, {'option_id': '111', 'planned_qty': 5}])
        self.save(bad, 400)
        bad = self.base(items=[{'option_id': '111', 'planned_qty': 10}, {'option_id': 'abc', 'planned_qty': 5}])
        self.save(bad, 400)
        self.assertEqual(self.overview()['shipments'], [])
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM inbound_items').fetchone()[0], 0)

    def test_validation_messages(self):
        for item, word in [({'option_id': '111', 'planned_qty': 1.5}, '정수'), ({'option_id': '111', 'planned_qty': -3}, '이상'),
                           ({'option_id': '111', 'planned_qty': '열개'}, '숫자'), ({}, '하나')]:
            with self.subTest(item=item):
                self.assertIn(word, self.save(self.base(items=[item]), 400)['detail'])
        self.assertIn('도착예정일', self.save(self.base(expected_date='2026-13-40'), 400)['detail'])
        self.assertIn('형식', self.save(self.base(expected_date='12/10'), 400)['detail'])
        self.assertIn('상태', self.save(self.base(status='완료됨'), 400)['detail'])

    def test_legacy_ledger_is_untouched_and_kept_in_history(self):
        sid = self.save(self.base())['id']
        s = self.shipment(sid)
        self.save({**s, 'id': sid, 'status': '입고 완료', 'arrived_date': '2026-12-11'})
        self.assertEqual(table_dump(self.path, 'inbounds'), self.legacy_before)
        history = self.c.get('/api/inbound/history').json()
        legacy = [h for h in history if h['record_type'] == '기존 수동 입고 기록']
        self.assertEqual(len(legacy), 2)
        self.assertEqual({h['date_kind'] for h in legacy}, {'기존 입고일'})
        self.assertIn(-1, [h['quantity'] for h in legacy])
        done = [h for h in history if h['record_type'] == '입고 완료']
        self.assertEqual(len(done), 3)
        self.assertEqual({h['date'] for h in done}, {'2026-12-11'})
        self.assertEqual(self.c.get('/api/export/inbound-history').status_code, 200)

    # 17.2 / 17.4 calendar and summary data ------------------------------------
    def test_summary_counts_today_week_centers_and_overdue_without_changing_status(self):
        self.save(self.base(shipment_no='1', expected_date='2026-12-09'))
        self.save(self.base(shipment_no='2', expected_date='2026-12-12', center=''))
        self.save(self.base(shipment_no='3', expected_date='2026-12-13'))
        late = self.save(self.base(shipment_no='4', expected_date='2026-12-01'))['id']
        self.save(self.base(shipment_no='5', expected_date=None))
        self.save(self.base(shipment_no='6', expected_date='2026-12-10', status='입고 취소'))
        data = self.overview()
        summary = data['summary']
        self.assertEqual((summary['today_count'], summary['today_quantity']), (1, 950))
        self.assertEqual((summary['week_count'], summary['week_quantity']), (2, 1900))
        self.assertEqual([c['center'] for c in summary['week_centers']], ['A센터', '센터 미확인'])
        self.assertEqual(summary['overdue'], 1)
        self.assertEqual(summary['undated'], 1)
        late_row = self.shipment(late)
        self.assertEqual(late_row['status'], '입고 예정')
        self.assertTrue(late_row['overdue'])
        cancelled = next(s for s in data['shipments'] if s['shipment_no'] == '6')
        self.assertNotIn('옵션 ID 미확인', cancelled['checks'])

    def test_quantity_gap_and_missing_quantity_checks(self):
        sid = self.save(self.base(items=[{'option_id': '111', 'planned_qty': 100, 'confirmed_qty': 90}, {'option_id': '222'}]))['id']
        s = self.shipment(sid)
        self.assertIn('예정·확인 수량 차이', s['checks'])
        self.assertIn('수량 미입력', s['checks'])
        self.assertFalse(s['planned_complete'])
        self.assertEqual(s['items'][0]['quantity_gap'], -10)
        self.assertIsNone(s['items'][1]['planned_qty'])  # missing stays missing, not zero

    def test_model_conflict_is_flagged_not_overwritten(self):
        sid = self.save(self.base(items=[{'option_id': '111', 'model': 'HMP4L', 'planned_qty': 1}]))['id']
        s = self.shipment(sid)
        self.assertEqual(s['items'][0]['model'], 'HMP4L')
        self.assertIn('옵션·모델 불일치', s['checks'])

    # 17.3 boxes ---------------------------------------------------------------
    def test_box_rules_ceiling_missing_rule_and_actual_boxes_preserved(self):
        self.assertEqual(inbound_core.expected_boxes(250, 30), 9)
        self.assertEqual(inbound_core.expected_boxes(240, 30), 8)
        self.assertEqual(inbound_core.expected_boxes(0, 30), 0)
        self.assertIsNone(inbound_core.expected_boxes(250, None))
        self.assertIsNone(inbound_core.expected_boxes(None, 30))
        sid = self.save(self.base(items=[{'option_id': '111', 'planned_qty': 250, 'actual_boxes': 10}, {'option_id': '222', 'planned_qty': 200}]))['id']
        s = self.shipment(sid)
        self.assertIsNone(s['items'][0]['expected_boxes'])
        self.assertEqual(s['items'][0]['units_source'], '미등록')
        self.assertFalse(s['expected_boxes_complete'])
        self.assertIsNone(s['expected_boxes'])  # no rule anywhere: unknown, not 0
        self.assertEqual(self.c.post('/api/inbound/rules', json={'model': 'HMP3L', 'units_per_box': 30}).status_code, 200)
        s = self.shipment(sid)
        self.assertEqual((s['items'][0]['expected_boxes'], s['items'][0]['actual_boxes']), (9, 10))
        items = [{**i} for i in s['items']]
        items[1]['units_per_box'] = 40
        self.save({**s, 'id': sid, 'items': items})
        s = self.shipment(sid)
        self.assertEqual((s['items'][1]['expected_boxes'], s['items'][1]['units_source']), (5, '품목 지정'))
        self.assertEqual((s['expected_boxes'], s['expected_boxes_complete']), (14, True))
        self.assertEqual(s['items'][0]['actual_boxes'], 10)
        self.assertEqual(self.c.post('/api/inbound/rules', json={'model': 'HMP3L', 'units_per_box': 0}).status_code, 400)

    # 11 / 17.4 inventory ------------------------------------------------------
    def test_inventory_shows_planned_separately_and_keeps_existing_values(self):
        before = {r['option_id']: (r['stock'], r['pending'], r['recommended']) for r in self.c.get('/api/inventory').json()}
        self.save(self.base(shipment_no='1'))
        self.save(self.base(shipment_no='2', status='입고 완료', items=[{'option_id': '111', 'planned_qty': 1000}]))
        rows = {r['option_id']: r for r in self.c.get('/api/inventory').json()}
        self.assertEqual({k: (r['stock'], r['pending'], r['recommended']) for k, r in rows.items()}, before)
        self.assertEqual(rows['111']['planned_inbound'], 250)  # completed shipments are not "planned"
        self.assertEqual(rows['111']['planned_inbound_date'], '2026-12-10')

    # 12 import ------------------------------------------------------------------
    def csv_bytes(self, rows):
        buf = io.StringIO()
        for r in rows:
            buf.write(','.join(r) + '\n')
        return buf.getvalue().encode('utf-8-sig')

    def test_import_preview_commit_skip_and_fill_blanks_only(self):
        content = self.csv_bytes([['입고번호', '도착예정일', '입고센터', '옵션 ID', '모델명', '입고 수량'],
                                  [LONG_NO, '2026.12.10', 'A센터', '111', '', '250'],
                                  [LONG_NO, '2026-12-10', 'A센터', '222', '', '200'],
                                  ['888', '2026-12-11', '', '111', '', '열'],
                                  ['', '2026-12-11', '', '111', '', '5']])
        preview = self.c.post('/api/inbound/import/preview?filename=a.csv', content=content).json()
        self.assertEqual(preview['counts'], {'groups': 2, 'new': 1, 'existing': 0, 'errors': 2})
        self.assertTrue(next(g for g in preview['groups'] if g['shipment_no']=='888')['invalid'])
        done = self.c.post('/api/inbound/import/commit?filename=a.csv', content=content).json()
        self.assertEqual(done['created'], 1)
        s = self.overview()['shipments'][0]
        self.assertEqual((s['source'], s['expected_date'], s['planned_total']), ('file', '2026-12-10', 450))
        # Same file again: existing shipment is skipped by default.
        again = self.c.post('/api/inbound/import/commit?filename=a.csv', content=content).json()
        self.assertEqual((again['created'], again['skipped']), (0, [LONG_NO, '888']))
        self.assertEqual(len(self.overview()['shipments']), 1)
        # Manual edit, then update from a file with a different center: blank fills, edits stay.
        items = [{**i} for i in s['items']]
        items[0]['planned_qty'] = 260
        self.save({**s, 'id': s['id'], 'center': '', 'items': items})
        changed = self.csv_bytes([['입고번호', '입고센터', '옵션 ID', '입고 수량', 'box_count'],
                                  [LONG_NO, 'B센터', '111', '250', '9'], [LONG_NO, 'B센터', '333', '7', '9']])
        decisions = json.dumps({LONG_NO: 'update'})
        result = self.c.post('/api/inbound/import/commit?filename=b.csv&decisions=' + decisions, content=changed).json()
        after = self.overview()['shipments'][0]
        self.assertEqual((after['center'], after['box_count']), ('B센터', 9))
        self.assertEqual(after['items'][0]['planned_qty'], 260)
        self.assertEqual(after['item_count'], 3)
        self.assertTrue(any(c['stored'] == 260 and c['file'] == 250 for c in result['conflicts']))

    def test_import_requires_number_column_and_rejects_conflicting_group_values(self):
        r = self.c.post('/api/inbound/import/preview?filename=a.csv', content=self.csv_bytes([['옵션 ID', '입고 수량'], ['111', '1']]))
        self.assertEqual(r.status_code, 400)
        content = self.csv_bytes([['입고번호', '도착예정일', '옵션 ID', '입고 수량'], ['55', '2026-12-10', '111', '1'], ['55', '2026-12-11', '222', '1'],
                                  ['66', '2026-12-10', '111', '1'], ['66', '2026-12-10', '111', '2']])
        preview = self.c.post('/api/inbound/import/preview?filename=a.csv', content=content).json()
        self.assertTrue(any('다릅니다' in e['error'] for e in preview['errors']))
        self.assertTrue(next(g for g in preview['groups'] if g['shipment_no'] == '66')['invalid'])
        self.c.post('/api/inbound/import/commit?filename=a.csv', content=content)
        self.assertNotIn('66', [s['shipment_no'] for s in self.overview()['shipments']])
        bad = self.c.post('/api/inbound/import/commit?filename=a.csv&decisions={"55":"drop"}', content=content)
        self.assertEqual(bad.status_code, 400)

    def test_import_quantity_alias_and_reports_unrecognised_columns(self):
        content = self.csv_bytes([['입고번호', '옵션ID', '수량', '담당자'], ['77', '111', '70', '홍']])
        preview = self.c.post('/api/inbound/import/preview?filename=a.csv', content=content).json()
        self.assertEqual(preview['groups'][0]['planned_total'], 70)
        self.assertEqual(preview['ignored_columns'], ['담당자'])

    def test_import_wing_export_status_and_columns(self):
        content = self.csv_bytes([['입고번호', '입고센터', '도착예정일', '입고 상태', '옵션 ID', '모델명', '상품명', '입고 수량', '박스 수', '비고'],
                                  ['1131834318490976256', '인천30', '2026-12-07', '입고생성완료', '111', 'HGB-32', '상품 A', '14', '1', ''],
                                  ['1131834318490976256', '인천30', '2026-12-07', '입고생성완료', '222', 'HMP22L', '상품 B', '30', '2', '벨크로'],
                                  ['1131834566365958144', '대구2', '2026-12-07', '입고 예정', '333', 'HMP32L', '상품 C', '150', '5', ''],
                                  ['1131834566365958145', '대구2', '2026-12-07', '알수없음', '333', 'HMP32L', '상품 C', '1', '1', '']])
        preview = self.c.post('/api/inbound/import/preview?filename=w.csv', content=content).json()
        # v0.7.1: a shipment with an error stays listed as invalid and is not imported.
        self.assertEqual(preview['counts'], {'groups': 3, 'new': 2, 'existing': 0, 'errors': 1})
        self.assertIn('알수없음', preview['errors'][0]['error'])
        self.assertTrue(next(g for g in preview['groups'] if g['shipment_no'] == '1131834566365958145')['invalid'])
        first = next(g for g in preview['groups'] if g['shipment_no'] == '1131834318490976256')
        self.assertEqual((first['status'], first['center'], first['box_count'], first['planned_total']), ('입고 예정', '인천30', None, 44))
        # '박스 수' is per item (row), so differing values in one shipment are not a conflict.
        self.assertEqual([i['actual_boxes'] for i in first['items']], [1, 2])
        self.c.post('/api/inbound/import/commit?filename=w.csv', content=content)
        stored = {s['shipment_no']: s for s in self.overview()['shipments']}
        self.assertEqual(stored['1131834318490976256']['status'], '입고 예정')
        self.assertEqual(stored['1131834318490976256']['planned_total'], 44)

    # schema / safety -----------------------------------------------------------
    def test_schema_is_idempotent_and_reads_do_not_write(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            inbound_core.ensure_schema(c)
            inbound_core.ensure_schema(c)
        self.save(self.base())
        before = self.path.read_bytes()
        for path in ('inbound/overview', 'inbound/history', 'inbound/options', 'inbound/shipments/1/events', 'inventory'):
            with self.subTest(path=path):
                self.assertEqual(self.c.get('/api/' + path).status_code, 200)
        self.assertEqual(before, self.path.read_bytes())
        create_app(self.path, 'again')  # restart on an already-migrated DB
        self.assertEqual(table_dump(self.path, 'inbounds'), self.legacy_before)

    def test_delete_requires_current_version_and_makes_backup(self):
        sid = self.save(self.base())['id']
        s = self.shipment(sid)
        self.assertEqual(self.c.post('/api/inbound/shipments/delete', json={'id': sid, '_version': 'old'}).status_code, 400)
        self.assertEqual(self.c.post('/api/inbound/shipments/delete', json={'id': sid, '_version': s['_version']}).status_code, 200)
        self.assertEqual(self.overview()['shipments'], [])
        self.assertTrue(list((self.path.parent / 'backups').glob('web-*.db')))

    # bulk status (v0.7.4) --------------------------------------------------------
    def status(self, rows, status, arrived='', code=200):
        r = self.c.post('/api/inbound/shipments/status', json={'status': status, 'arrived_date': arrived,
                                                               'shipments': [{'id': s['id'], '_version': s['_version']} for s in rows]})
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def test_bulk_status_changes_only_status_logs_events_and_keeps_stock(self):
        a = self.save(self.base())['id']
        b = self.save(self.base(shipment_no='77', arrived_date='2026-12-08'))['id']
        c = self.save(self.base(shipment_no='78', status='입고 완료'))['id']
        stock_before = [(r['option_id'], r['stock'], r['pending']) for r in self.c.get('/api/inventory').json()]
        before = {s['id']: s for s in self.overview()['shipments']}
        result = self.status([before[a], before[b], before[c]], '입고 완료', arrived='2026-12-09')
        self.assertEqual((sorted(result['changed']), result['unchanged']), (sorted([a, b, c]), []))
        self.assertEqual(sorted(result['arrived_filled']), sorted([a, c]))  # b already had a date
        after = {s['id']: s for s in self.overview()['shipments']}
        self.assertEqual({after[i]['status'] for i in (a, b, c)}, {'입고 완료'})
        self.assertEqual((after[a]['arrived_date'], after[b]['arrived_date']), ('2026-12-09', '2026-12-08'))
        for key in ('center', 'expected_date', 'planned_total', 'items'):
            self.assertEqual([after[a][key]], [before[a][key]])
        self.assertEqual([(r['option_id'], r['stock'], r['pending']) for r in self.c.get('/api/inventory').json()], stock_before)
        events = self.c.get(f'/api/inbound/shipments/{a}/events').json()
        self.assertEqual({(e['field'], e['old_value'], e['new_value']) for e in events if e['field'] in ('status', 'arrived_date')},
                         {('status', '입고 예정', '입고 완료'), ('arrived_date', None, '2026-12-09')})
        self.assertTrue(list((self.path.parent / 'backups').glob('web-*.db')))
        again = self.status([after[a]], '입고 완료')
        self.assertEqual((again['changed'], again['unchanged']), ([], [a]))

    def test_bulk_status_is_all_or_nothing_and_validates(self):
        a = self.save(self.base())['id']
        b = self.save(self.base(shipment_no='77'))['id']
        rows = {s['id']: s for s in self.overview()['shipments']}
        stale = dict(rows[b], _version='old')
        self.assertIn('새로고침', self.status([rows[a], stale], '입고 진행', code=400)['detail'])
        self.assertEqual({s['status'] for s in self.overview()['shipments']}, {'입고 예정'})
        self.status([rows[a]], '입고 진행', arrived='2026-12-09', code=400)  # date only with 완료
        self.status([rows[a]], '없는 상태', code=400)
        self.status([], '입고 진행', code=400)
        self.status([rows[a], rows[a]], '입고 진행', code=400)
        self.assertEqual(self.status([rows[a]], '입고진행')['changed'], [a])

    def test_options_list_contains_only_rocket_growth_without_modifying_data(self):
        options = self.c.get('/api/inbound/options').json()
        self.assertEqual([o['option_id'] for o in options], ['111', '222'])
        self.assertTrue(all(o['fulfillment_type'] == '로켓그로스' for o in options))
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("INSERT INTO products(id,model,product_name,option_name,option_id,fulfillment_type) VALUES (4,'HMP3L','미확인 상품','','888',NULL)")
        before = table_dump(self.path, 'products')
        options = self.c.get('/api/inbound/options').json()
        self.assertEqual([o['option_id'] for o in options], ['111', '222'])
        self.assertEqual(table_dump(self.path, 'products'), before)
        self.assertEqual(next(o for o in options if o['model'] == 'HMP3L')['option_id'], '111')


if __name__ == '__main__':
    unittest.main()


class ImportTemplateTests(unittest.TestCase):
    """templates/입고_가져오기_*.csv and the in-app 양식 받기 button must match IMPORT_COLUMNS."""

    def read(self, name):
        import csv
        raw = (ROOT / 'templates' / name).read_bytes()
        self.assertTrue(raw.startswith(b'\xef\xbb\xbf'), 'Excel needs a UTF-8 BOM to show Korean headers')
        return list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))

    def test_template_headers_are_all_recognised_and_match_button(self):
        headers = self.read('입고_가져오기_양식.csv')[0]
        self.assertEqual(inbound_core.ignored_columns(headers), [])
        mapping = inbound_core.map_columns(headers)
        self.assertEqual(set(mapping), {'shipment_no', 'center', 'expected_date', 'status', 'option_id', 'model', 'product_name', 'planned_qty', 'actual_boxes', 'memo'})
        source = (ROOT / 'webapp/src/pages/Inbound.tsx').read_text(encoding='utf-8')
        self.assertIn('[' + ', '.join(f"'{h}'" for h in headers) + ']', source)

    def test_example_rows_parse_without_errors(self):
        groups, errors = inbound_core.parse_table(self.read('입고_가져오기_예시.csv'))
        self.assertEqual(errors, [])
        self.assertEqual(sorted(groups), ['1234567890', '1234567891'])
        self.assertEqual(len(groups['1234567890']['items']), 2)
        self.assertEqual(groups['1234567891']['items'][0]['option_id'], '')
