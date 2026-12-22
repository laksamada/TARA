import unittest

from cuti.receipt import write


class Receipt(unittest.TestCase):
    def test_names_the_role_that_approves(self):
        self.assertIn("kepala kantor", write({"number": 1, "name": "Dimas Putra"})["text"])


if __name__ == "__main__":
    unittest.main()
