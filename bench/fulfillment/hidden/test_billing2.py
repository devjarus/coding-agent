"""Credit tests use saved receipts so they can run independently of pricing."""
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy

sys.path.insert(0, os.environ["APP_DIR"])
import billing


def sale(sku, qty, price, tier, coupon, net, tax):
    return dict(sku=sku, qty=qty, unit_cents=price, gross_cents=qty * price,
                tier_cents=tier, coupon_cents=coupon, net_cents=net,
                tax_cents=tax, total_cents=net + tax)


def saved():
    # A 20% tier at 35 cents, a one-cent coupon, and 10% tax.
    lines = [sale("帽", 3, 7, 4, 1, 16, 2), sale("帽", 2, 7, 3, 0, 11, 1),
             sale("gift", 1, 0, 0, 0, 0, 0)]
    return dict(lines=lines, shipping_cents=9, gross_cents=35, tier_cents=7,
                coupon_cents=1, net_cents=27, tax_cents=3, total_cents=39)


def returned(sku, qty, net, tax):
    return dict(sku=sku, qty=qty, net_cents=net, tax_cents=tax, total_cents=net + tax)


def command(text):
    return subprocess.run([sys.executable, "-B", "billing.py", "credit"],
                          cwd=os.environ["APP_DIR"], input=text, text=True,
                          capture_output=True, timeout=5)


class Credits(unittest.TestCase):
    def test_feat_billing_credit_by_original_position(self):
        receipt = json.loads(json.dumps(saved()))
        result = billing.credit(receipt, [0, 2, 0])
        lines = [returned("帽", 0, 0, 0), returned("帽", 2, 11, 1), returned("gift", 0, 0, 0)]
        self.assertEqual(result, dict(lines=lines, shipping_cents=0, net_cents=11,
                                      tax_cents=1, total_cents=12))

    def test_feat_billing_credit_net_and_tax_half_up_separately(self):
        first = billing.credit(saved(), [0, 1, 0])
        second = billing.credit(saved(), [0, 1, 0], [0, 1, 0])
        self.assertEqual(first["lines"][1], returned("帽", 1, 6, 1))
        self.assertEqual(second["lines"][1], returned("帽", 1, 5, 0))

    def test_feat_billing_credit_reconciles_over_multiple_returns(self):
        receipt = saved()
        prior = [0, 0, 0]
        credits = []
        for counts in ([1, 1, 1], [1, 0, 0], [1, 1, 0]):
            before = deepcopy((receipt, counts, prior))
            credits.append(billing.credit(receipt, counts, previous=prior))
            self.assertEqual((receipt, counts, prior), before)
            prior = [a + b for a, b in zip(prior, counts)]
        self.assertEqual([result["total_cents"] for result in credits], [13, 6, 20])
        self.assertEqual([result["shipping_cents"] for result in credits], [0, 0, 9])
        for key in ("net_cents", "tax_cents", "total_cents"):
            self.assertEqual(sum(result[key] for result in credits), receipt[key])
            for i, line in enumerate(receipt["lines"]):
                self.assertEqual(sum(result["lines"][i][key] for result in credits), line[key])

    def test_feat_billing_credit_shipping_only_on_last_unit(self):
        receipt = saved()
        self.assertEqual(billing.credit(receipt, [3, 2, 0])["total_cents"], 30)
        self.assertEqual(billing.credit(receipt, [0, 0, 1], [3, 2, 0])["total_cents"], 9)
        self.assertEqual(billing.credit(receipt, [0, 0, 0], [3, 2, 1])["total_cents"], 0)
        empty = dict(lines=[], shipping_cents=9, gross_cents=0, tier_cents=0,
                     coupon_cents=0, net_cents=0, tax_cents=0, total_cents=9)
        self.assertEqual(billing.credit(empty, []), dict(lines=[], net_cents=0,
                         tax_cents=0, shipping_cents=0, total_cents=0))

    def test_conv_billing_credit_large_exact_differences(self):
        price = 2**60 + 3
        net = price * 3 - 1
        receipt = dict(lines=[sale("X", 3, price, 0, 1, net, net)], shipping_cents=0,
                       gross_cents=price * 3, tier_cents=0, coupon_cents=1,
                       net_cents=net, tax_cents=net, total_cents=net * 2)
        result = billing.credit(receipt, [1], [1])
        self.assertEqual(result["lines"], [returned("X", 1, price - 1, price - 1)])
        self.assertIs(type(result["total_cents"]), int)
        self.assertEqual(result["total_cents"], 2 * (price - 1))

    def test_conv_billing_credit_invalid_vectors_and_excess(self):
        for bad in ([], [1, 0], [1, 0, 0, 0], (0, 0, 0), "000", {}, [4, 0, 0],
                    [0, 0, -1], [1, False, 0], [0, 1.0, 0], [0, 0, "0"]):
            for counts, prior in [(bad, [0, 0, 0]), ([0, 0, 0], bad)]:
                with self.subTest(counts=counts, prior=prior), self.assertRaises(ValueError):
                    billing.credit(saved(), counts, prior)
        with self.assertRaises(ValueError):
            billing.credit(saved(), [1, 1, 0], [1, 2, 0])
        with self.assertRaises(ValueError):
            billing.credit(saved(), None)

    def test_feat_billing_credit_cli_saved_receipt(self):
        result = command(json.dumps(dict(receipt=saved(), quantities=[2, 0, 1], previous=[1, 2, 0])))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        lines = [returned("帽", 2, 11, 1), returned("帽", 0, 0, 0), returned("gift", 1, 0, 0)]
        self.assertEqual(json.loads(result.stdout), dict(lines=lines, net_cents=11,
                         tax_cents=1, shipping_cents=9, total_cents=21))

    def test_conv_billing_credit_cli_rejections(self):
        request = dict(receipt=saved(), quantities=[1, 1, 0])
        for text in ("{", "{}", json.dumps(dict(request, unknown=1)),
                     json.dumps(dict(request, previous=[3, 0, 0]))):
            with self.subTest(text=text):
                result = command(text)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback", result.stderr)
