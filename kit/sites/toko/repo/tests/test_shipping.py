import unittest

from toko.shipping import shipping_cost


class Shipping(unittest.TestCase):
    def test_cheapest_courier(self):
        self.assertEqual(shipping_cost(78_000, "Palu"), 12_000)
        self.assertEqual(shipping_cost(199_999, "Makassar"), 18_000)


if __name__ == "__main__":
    unittest.main()
