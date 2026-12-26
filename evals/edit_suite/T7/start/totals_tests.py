import unittest

from order import calc_total


class TotalsTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(calc_total([[2.0, 3]]), 6.0)
