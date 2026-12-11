import unittest
from decimal import Decimal
from risk import Warren
def order():return {"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1,"order_type":"limit","limit_price":1.25,"time_in_force":"day"}
class WarrenTests(unittest.TestCase):
    def test_twenty_percent_cap_includes_fees(self):
        w=Warren(); self.assertTrue(w.assess(Decimal("500"),0,99,daily_realized_pnl=100,fees=1).approved); self.assertFalse(w.assess(500,0,100,daily_realized_pnl=100,fees=1).approved)
    def test_trade_limit_scales_with_current_equity(self):
        warren = Warren()
        self.assertTrue(warren.assess(3000, 0, 599, daily_realized_pnl=600, fees=1).approved)
        self.assertFalse(warren.assess(3000, 0, 600, daily_realized_pnl=600, fees=1).approved)
    def test_record_links_exact_order_and_joe(self):
        row=Warren().record("r1","2026-11-17T10:04:00Z","d1",order(),500,0,10)
        self.assertEqual(row["input_ids"],["d1","o1"]); self.assertTrue(row["approved"]); self.assertTrue(row["order_fingerprint"])
    def test_daily_loss_fails_closed(self): self.assertFalse(Warren().assess(500,0,20,daily_realized_pnl=-25).approved)
    def test_projected_daily_loss(self):
        w = Warren()
        self.assertTrue(w.assess(500,0,2,daily_realized_pnl=-8).approved)
        self.assertEqual(w.assess(500,0,3,daily_realized_pnl=-8).reason,"projected_daily_loss_limit_exceeded")
        self.assertFalse(w.assess(500,1,2,daily_realized_pnl=-8).approved)
        self.assertFalse(w.assess(500,0,2,daily_realized_pnl=-8,fees=1).approved)
        self.assertTrue(w.assess(500,0,10,daily_realized_pnl=11).approved)
        self.assertFalse(w.assess(500,0,1,daily_realized_pnl=-10).approved)
if __name__=="__main__":unittest.main()
