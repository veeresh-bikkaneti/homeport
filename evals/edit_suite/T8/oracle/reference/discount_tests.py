import unittest

import pricing


class DiscountTests(unittest.TestCase):
    def test_save10(self):
        self.assertEqual(pricing.price([("a", 1, 10.0)], "save10"), 9.0)
