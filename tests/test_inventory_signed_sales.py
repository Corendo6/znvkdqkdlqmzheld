"""Signed API sales must not abort valid stock collection or become zero demand."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory_core as inv
from test_daily_sales import MemoryDB, NOW, VENDOR


class SignedInventorySalesTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDB()
        self.addCleanup(self.db.conn.close)

    def row(self, oid='101', stock=30, sales=-1):
        return dict(vendorId=VENDOR, vendorItemId=oid,
                    inventoryDetails={'totalOrderableQuantity': stock},
                    salesCountMap={'SALES_COUNT_LAST_THIRTY_DAYS': sales})

    def api(self, pages):
        return SimpleNamespace(vendor_id=VENDOR, _request=Mock(side_effect=pages),
                               check_cancelled=Mock(), wait=Mock())

    def test_negative_sales_keeps_pages_and_429_retry_then_saves_exact_value(self):
        api = self.api([dict(code=200, data=[self.row()], nextToken='page2'),
                        dict(code=429), dict(code=200, data=[self.row('102', sales=300)])])
        rows = inv.fetch_inventory(api)
        inv.save_snapshot(self.db.conn, VENDOR, rows, NOW.isoformat())
        saved = [tuple(r) for r in self.db.conn.execute(
            'SELECT option_id,orderable_quantity,sales_30 FROM rg_inventory_snapshots ORDER BY option_id')]
        self.assertEqual(saved, [('101', 30, -1), ('102', 30, 300)])
        self.assertEqual(api._request.call_args_list[1], api._request.call_args_list[2])
        api.wait.assert_called_once_with(30)

    def test_invalid_sales_still_rejected_with_option_and_field(self):
        for value in [True, -1.5, 'NaN', 'Infinity', {}, 'invalid']:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, '옵션 101 API 30일 판매량'):
                    inv.fetch_inventory(self.api([dict(code=200, data=[self.row(sales=value)])]))

    def test_stock_and_manual_quantity_remain_nonnegative(self):
        with self.assertRaisesRegex(ValueError, '옵션 101 판매가능재고'):
            inv.fetch_inventory(self.api([dict(code=200, data=[self.row(stock=-1)])]))
        for field in ['quantity', 'pack']:
            with self.subTest(field=field), self.assertRaises(ValueError):
                inv.save_pending(self.db.conn, VENDOR, ['101'], **{'quantity': 1, 'pack': 1, field: -1})

    def test_invalid_later_row_does_not_replace_existing_snapshot(self):
        inv.save_snapshot(self.db.conn, VENDOR, [dict(option_id='old', orderable_quantity=9, sales_30=3)], NOW.isoformat())
        before = list(map(tuple, self.db.conn.execute('SELECT * FROM rg_inventory_snapshots')))
        with self.assertRaises(ValueError):
            rows = inv.fetch_inventory(self.api([dict(code=200, data=[self.row()], nextToken='p2'),
                                                dict(code=200, data=[self.row('102', stock=-1)])]))
            inv.save_snapshot(self.db.conn, VENDOR, rows)
        self.assertEqual(before, list(map(tuple, self.db.conn.execute('SELECT * FROM rg_inventory_snapshots'))))
        with self.assertRaises(ValueError):
            inv.save_snapshot(self.db.conn, VENDOR, [dict(option_id='101', sales_30=-1),
                                                    dict(option_id='102', sales_30=1.5)])
        self.assertEqual(before, list(map(tuple, self.db.conn.execute('SELECT * FROM rg_inventory_snapshots'))))

    def test_unknown_zero_and_signed_values_stay_distinct(self):
        values = [None, '', 0, -1, '-13', '1,200']
        rows = inv.fetch_inventory(self.api([dict(code=200, data=[self.row(str(i), sales=v) for i,v in enumerate(values)])]))
        self.assertEqual([r['sales_30'] for r in rows], [None, None, 0, -1, -13, 1200])

    def test_nonpositive_sales_never_create_recommendation_or_negative_days(self):
        for sales in [-13, -1, 0, None]:
            with self.subTest(sales=sales):
                r = inv.decision_metrics(30, sales, 0, NOW.isoformat(), now=NOW)
                self.assertIsNone(r['recommended'])
                self.assertIsNone(r['days'])
                self.assertEqual(r['state'], '판매량 확인')
        positive = inv.decision_metrics(30, 300, 0, NOW.isoformat(), now=NOW)
        self.assertEqual((positive['recommended'], positive['days']), (190, 3))
        empty = inv.decision_metrics(0, -1, 0, NOW.isoformat(), now=NOW)
        self.assertEqual((empty['state'], empty['days'], empty['recommended']), ('품절', 0, None))

    def test_display_row_preserves_signed_sales_and_marks_for_review_without_writes(self):
        inv.save_snapshot(self.db.conn, VENDOR, [dict(option_id='101', orderable_quantity=30, sales_30=-1)], NOW.isoformat())
        inv.save_pending(self.db.conn, VENDOR, ['101'], 0)
        before = self.db.conn.total_changes
        gross = dict(model='MODEL', estimated_cost=None, cost=None, logistics=None, margin=None, margin_rate=None, missing=[])
        with patch.object(inv.gross_margin, 'load_context', return_value={}), patch.object(inv.gross_margin, 'evaluate', return_value=gross):
            row = inv.build_rows(SimpleNamespace(db=self.db), NOW)[0]
        self.assertEqual((row['sales_30'], row['stock']), (-1, 30))
        self.assertEqual(row['sales_30_status'], '쿠팡 제공 · 음수 확인')
        self.assertIsNone(row['recommended'])
        self.assertEqual(self.db.conn.total_changes, before)


if __name__ == '__main__':
    unittest.main()
