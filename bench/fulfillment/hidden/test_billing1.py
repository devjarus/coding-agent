"""Invoice acceptance cases, including penny allocation and the CLI."""
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy

sys.path.insert(0, os.environ["APP_DIR"])
import billing


def item(sku, price, qty=1):
    return dict(sku=sku, qty=qty, unit_cents=price)


def amounts(gross, tier, coupon, net, tax, total):
    return dict(gross_cents=gross, tier_cents=tier, coupon_cents=coupon,
                net_cents=net, tax_cents=tax, total_cents=total)


def column(receipt, key):
    return [line[key] for line in receipt["lines"]]


def command(text, action="invoice"):
    return subprocess.run([sys.executable, "-B", "billing.py", action], cwd=os.environ["APP_DIR"],
                          input=text, text=True, capture_output=True, timeout=5)


class Invoices(unittest.TestCase):
    def test_feat_billing_default_receipt(self):
        lines = [item(" 冰 ", 13, 2), item("冰", 0), item(" 冰 ", 4)]
        expected = [dict(item(" 冰 ", 13, 2), **amounts(26, 0, 0, 26, 0, 26)),
                    dict(item("冰", 0), **amounts(0, 0, 0, 0, 0, 0)),
                    dict(item(" 冰 ", 4), **amounts(4, 0, 0, 4, 0, 4))]
        result = billing.invoice(lines, 31)
        self.assertEqual(result, dict(lines=expected, shipping_cents=31,
                                      **amounts(30, 0, 0, 30, 0, 61)))
        for record in [result] + result["lines"]:
            for key, value in record.items():
                if key.endswith("_cents"):
                    self.assertIs(type(value), int)

    def test_feat_billing_zero_bases(self):
        for lines in ([], [item("free", 0, 5)]):
            result = billing.invoice(lines, 8, tiers=[[0, 10000]], coupon_cents=9, tax_bps=10000)
            expected = [dict(row, **amounts(0, 0, 0, 0, 0, 0)) for row in lines]
            self.assertEqual(result, dict(lines=expected, shipping_cents=8,
                                          **amounts(0, 0, 0, 0, 0, 8)))

    def test_feat_billing_highest_eligible_threshold(self):
        tiers = [[300, 0], [200, 1200], [100, 5000]]
        for gross, discount in [(99, 0), (100, 50), (199, 100), (200, 24), (301, 0)]:
            result = billing.invoice([item("A", gross)], 999, tiers=tiers)
            self.assertEqual(result["tier_cents"], discount)
            self.assertEqual(result["total_cents"], gross - discount + 999)

    def test_feat_billing_excluded_lines_keep_tax(self):
        lines = [item("A", 200), item("a", 100), item("A", 100)]
        result = billing.invoice(lines, 7, tiers=[[100, 2500], [101, 5000]], coupon_cents=25,
                                 excluded=["A", "missing", "A"], tax_bps=1000)
        self.assertEqual(column(result, "tier_cents"), [0, 25, 0])
        self.assertEqual(column(result, "coupon_cents"), [0, 25, 0])
        self.assertEqual(column(result, "tax_cents"), [20, 5, 10])
        self.assertEqual(result["total_cents"], 392)

    def test_feat_billing_round_tier_once_and_rank_remainders(self):
        lines = [item("x", price) for price in (1, 2, 3, 5)]
        result = billing.invoice(lines, tiers=[[0, 5000]])
        self.assertEqual(result["tier_cents"], 6)
        self.assertEqual(column(result, "tier_cents"), [0, 1, 2, 3])
        self.assertEqual(column(result, "net_cents"), [1, 1, 1, 2])

    def test_feat_billing_ties_follow_line_position(self):
        lines = [item(sku, 1) for sku in ("z", "z", "y", "b", "a")]
        result = billing.invoice(lines, tiers=[[0, 5000]], coupon_cents=1)
        self.assertEqual(column(result, "tier_cents"), [1, 1, 1, 0, 0])
        self.assertEqual(column(result, "coupon_cents"), [0, 0, 0, 1, 0])
        self.assertEqual(column(result, "net_cents"), [0, 0, 0, 0, 1])

    def test_feat_billing_coupon_uses_post_tier_weights(self):
        lines = [item("x", price) for price in (7, 6, 4, 3)]
        result = billing.invoice(lines, tiers=[[10, 3500]], coupon_cents=7)
        self.assertEqual(column(result, "tier_cents"), [3, 2, 1, 1])
        self.assertEqual(column(result, "coupon_cents"), [2, 2, 2, 1])
        self.assertEqual(column(result, "net_cents"), [2, 2, 1, 1])

    def test_feat_billing_coupon_cap_after_tier(self):
        for rate, applied in [(0, 100), (2500, 75), (10000, 0)]:
            lines = [item("A", 20, 4), item("B", 20), item("C", 15)]
            result = billing.invoice(lines, 4, tiers=[[0, rate]], coupon_cents=1000, excluded=["C"])
            self.assertEqual(result["coupon_cents"], applied)
            self.assertEqual(column(result, "net_cents"), [0, 0, 15])
            self.assertEqual(result["total_cents"], 19)

    def test_feat_billing_per_line_tax_rounding(self):
        lines = [item("A", 1), item("A", 1), item("B", 1, 2), item("C", 3)]
        result = billing.invoice(lines, 51, tax_bps=5000)
        self.assertEqual(column(result, "tax_cents"), [1, 1, 1, 2])
        self.assertEqual(result["tax_cents"], 5)
        self.assertEqual(result["total_cents"], 63)

    def test_conv_billing_exact_sku_overrides_and_immutable_inputs(self):
        request = dict(lines=[item(sku, 20) for sku in ("B", "b", " B ", "B")],
                       tiers=[[80, 2500], [40, 1000]], coupon_cents=20, tax_bps=2000,
                       tax_overrides={"B": 0, " B ": 10000, "unknown": 17}, excluded=["x"])
        original = deepcopy(request)
        for _ in range(2):
            result = billing.invoice(**request)
            self.assertEqual(request, original)
            self.assertEqual(column(result, "tax_cents"), [0, 2, 10, 0])
            self.assertEqual(result["total_cents"], 52)

    def test_conv_billing_large_integer_cents(self):
        lines = [item("x", n) for n in (2**57 + 19, 2**55 + 11, 2**56 + 3)]
        result = billing.invoice(lines, tiers=[[0, 1397]], coupon_cents=2**53 + 119, tax_bps=827)
        self.assertEqual(column(result, "tier_cents"),
                         [20132891774197068, 5033222943549268, 10066445887098533])
        self.assertEqual(column(result, "coupon_cents"),
                         [5146971002709206, 1286742750677302, 2573485501354603])
        self.assertEqual(column(result, "tax_cents"),
                         [9827681402223133, 2456920350555784, 4913840701111566])
        self.assertEqual(result["total_cents"], 225160261727052312)

    def test_conv_billing_invalid_lines(self):
        good = item("A", 1)
        bad_rows = [None, [], {}, dict(good, extra=0), {"sku": "B", "qty": 1},
                    item(" ", 1), item(1, 1), item("", 1), item("B", 2, 0)]
        for bad in (-1, True, 3.0, "1", None):
            bad_rows.extend([item("B", bad), item("B", 1, bad)])
        for lines in [None, {}, (good,)] + [[good, row] for row in bad_rows]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                billing.invoice(lines)

    def test_conv_billing_invalid_tiers(self):
        for tiers in ({}, (), [0], [[1]], [[1, 0, 3]], [(1, 0)], [[2, 0], [2, 42]],
                      [[-1, 3]], [[True, 3]], [[1.0, 3]], [[4, -1]], [[5, 10001]], [[5, False]]):
            with self.subTest(tiers=tiers), self.assertRaises(ValueError):
                billing.invoice([], tiers=tiers)

    def test_conv_billing_invalid_options_on_empty_order(self):
        bad = {"shipping_cents": [-1, True, 0.0], "coupon_cents": [-1, False, 2.0],
               "tax_bps": [-1, 10001, True, 500.0], "excluded": ["A", (), [3], [" "]],
               "tax_overrides": [[], {4: 0}, {"": 0}, {"x": True}, {"x": 10001}, {"x": -1}]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    billing.invoice([], **{key: value})

    def test_feat_billing_cli_invoice(self):
        row = item("茶", 25, 2)
        request = dict(lines=[row], shipping_cents=3, tiers=[[50, 2000]], coupon_cents=5,
                       tax_overrides={"茶": 1000})
        result = command(json.dumps(request))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        expected = [dict(row, **amounts(50, 10, 5, 35, 4, 39))]
        self.assertEqual(json.loads(result.stdout),
                         dict(lines=expected, shipping_cents=3, **amounts(50, 10, 5, 35, 4, 42)))

    def test_conv_billing_cli_rejections(self):
        for text in ("{", "[]", "{}", '{"lines":[],"bad":3}', '{"lines":[],"coupon_cents":-1}', '{"lines":[]}'):
            with self.subTest(text=text):
                result = command(text, "unknown" if text == '{"lines":[]}' else "invoice")
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback", result.stderr)
