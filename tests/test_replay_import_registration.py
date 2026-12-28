import unittest
from io import StringIO
from datetime import date, datetime, timedelta, timezone
from midas_core.replay_import import load_quotes
from midas_core.replay_registration import manifest_digest, verify_registration

class ImportRegistrationTests(unittest.TestCase):
    def test_csv(self):
        header="expiration,strike,right,timestamp,bid,ask,bid_size,ask_size,underlying\n"
        row="2026-09-01,600,C,2026-09-01T14:30:00+00:00,0.1,0.2,1,1,SPY\n"
        self.assertIsNotNone(load_quotes(StringIO(header+row)))
        with self.assertRaises(ValueError):
            load_quotes(StringIO(header+row.replace("SPY","QQQ")))
    def test_registration(self):
        days=tuple(date(2026,1,1)+timedelta(days=i) for i in range(67))
        digest=manifest_digest(days,{d:"a"*64 for d in days},"b"*64)
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertTrue(verify_registration(digest,t,t+timedelta(days=1),"ref",lambda *args: True))
        with self.assertRaises(ValueError):
            verify_registration(digest,t,t+timedelta(days=1),"ref",lambda *args: False)
