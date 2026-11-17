import unittest
from decimal import Decimal
from risk import Warren

class WarrenTests(unittest.TestCase):
    def test_twenty_percent_cap(self):
        w=Warren()
        self.assertTrue(w.assess(Decimal("500"),Decimal("0"),Decimal("100")).approved)
        self.assertFalse(w.assess(Decimal("500"),Decimal("0"),Decimal("101")).approved)
    def test_record_links_joe(self):
        row=Warren().record("r1","2026-11-17T10:04:00Z","d1",500,0,100)
        self.assertEqual(row["input_ids"],["d1"])
        self.assertTrue(row["approved"])

if __name__ == "__main__": unittest.main()

