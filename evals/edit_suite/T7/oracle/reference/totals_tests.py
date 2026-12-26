import unittest

from order import compute_total


class TotalsTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(compute_total([[2.0, 3]]), 6.0)
