import unittest
from datetime import datetime,timezone
from unittest.mock import Mock
from midas_core.webull_account_snapshot import AccountSnapshotReader,snapshot_id

class ReaderTests(unittest.TestCase):
    def setUp(self):
        now=datetime.now(timezone.utc)
        c=Mock()
        for method,payload in ((c.account_v2.get_account_balance,dict(total_asset_currency="USD",total_net_liquidation_value="500")),
                  (c.account_v2.get_account_position,[]),(c.order_v3.list_order_open,{"data":[]})):
            method.return_value=Mock(status_code=200,json=lambda v=payload:v)
        self.e=dict(account="a",coverage_verified=True,unresolved_claims=[],observed_at=now.isoformat(),positions=[],fees="0.25",daily_realized_pnl="0",committed="0")
        self.read=AccountSnapshotReader(c,"a",lambda *_:self.e,lambda:now)
    def test_fresh_snapshot_is_immutable(self):
        s=self.read(None)
        key=snapshot_id(s)
        s["positions"].append("bad")
        self.assertEqual(self.read(key)["positions"],[])
    def test_missing_broker_position_and_uncertain_claim_block(self):
        self.e["positions"]=[dict(account="a",contract_id="x",quantity=1,available_quantity=1)]
        with self.assertRaises(ValueError):self.read(None)
        self.e.update(positions=[],unresolved_claims=["november"])
        with self.assertRaises(ValueError):self.read(None)
