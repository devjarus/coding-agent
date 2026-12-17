"""Offline calibration for the Codex credit estimate."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from credit_estimate import estimate


def usage(total, cached, output):
    return dict(input_tokens=total, cached_input_tokens=cached, output_tokens=output)


class CreditEstimate(unittest.TestCase):
    def test_rate_card_by_token_category(self):
        for model, expected in {
            'gpt-6.3-astra': (200, 10, 1000),
            'gpt-6.2-astra': (200, 10, 1000),
            'gpt-6.2-sol': (50, 2.5, 250),
            'gpt-6.1-sol': (50, 2.5, 250),
            'gpt-6-astra': (250, 25, 1250),
            'gpt-6-luna': (2.5, 0.25, 12.5),
        }.items():
            with self.subTest(model=model):
                self.assertEqual(estimate(model, usage(1_000_000, 0, 0)), expected[0])
                self.assertEqual(estimate(model, usage(1_000_000, 1_000_000, 0)), expected[1])
                self.assertEqual(estimate(model, usage(0, 0, 1_000_000)), expected[2])

    def test_mixed_input_with_reasoning_already_in_output(self):
        counts = dict(usage(15_000, 5_000, 1_000), reasoning_output_tokens=200)
        self.assertEqual(estimate('gpt-6.2-sol', counts), 0.7625)
        self.assertEqual(estimate('gpt-6-luna', usage(0, 0, 0)), 0.0)

    def test_unknown_or_invalid_stays_missing(self):
        for model in ('unknown', None, [], 'gpt-6-luna-fast'):
            self.assertIsNone(estimate(model, usage(1, 0, 1)))
        for obj in (None, [], {}, usage(1, 2, 0)):
            self.assertIsNone(estimate('gpt-6-luna', obj))
        for field in usage(0, 0, 0):
            counts = usage(1, 0, 1)
            del counts[field]
            self.assertIsNone(estimate('gpt-6-luna', counts))
            for value in (None, -1, True, 1.0, '1', float('nan'), 10 ** 400):
                counts[field] = value
                self.assertIsNone(estimate('gpt-6-luna', counts))


if __name__ == '__main__':
    unittest.main()
