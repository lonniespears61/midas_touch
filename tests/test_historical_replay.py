import csv
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from midas_core.historical_replay import future_outcome,load_candles_csv,replay_prediction,split_at


def candles(count=10):
    start=datetime(2026,11,17,14,30,tzinfo=timezone.utc)
    return [{"timestamp":(start+timedelta(minutes=i)).isoformat(),"open":100+i,"high":101+i,
             "low":99+i,"close":100+i,"volume":1000} for i in range(count)]


class HistoricalReplayTests(unittest.TestCase):
    def test_split_never_leaks_future(self):
        past,future=split_at(candles(),"2026-11-17T14:33:00Z")
        self.assertEqual(len(past),4)
        self.assertEqual(len(future),6)
        self.assertLessEqual(max(row["timestamp"] for row in past),"2026-11-17T14:33:00+00:00")

    def test_future_outcome_uses_requested_horizon(self):
        result=future_outcome(candles(),"2026-11-17T14:33:00Z",3)
        self.assertEqual(result["end_timestamp"],"2026-11-17T14:36:00+00:00")
        self.assertGreater(result["move_percent"],0)

    def test_replay_keeps_jones_before_outcome(self):
        seen={}
        def analyze(payload):
            seen["latest"]=payload["candles"][-1]["timestamp"]
            return {"symbol":payload["symbol"],"timeframes":[]}
        prediction={"prediction_id":"p1","input_observed_at":"2026-11-17T14:33:00Z",
                    "symbols":["SPY"],"direction":"up"}
        result=replay_prediction(prediction,candles(),analyze,horizons=(3,))
        self.assertEqual(seen["latest"],"2026-11-17T14:33:00+00:00")
        self.assertTrue(result["outcomes"][0]["direction_successful"])

    def test_boaz_csv_format_loads(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"bars.csv"
            with path.open("w",newline="") as handle:
                writer=csv.DictWriter(handle,fieldnames=["time_et","open","high","low","close","volume"])
                writer.writeheader(); writer.writerow({"time_et":"2026-11-17 09:30","open":1,"high":2,"low":1,"close":2,"volume":3})
            rows=load_candles_csv(path)
            self.assertIn("-05:00",rows[0]["timestamp"])

    def test_horizon_never_crosses_session(self):
        rows=candles(2)+[{"timestamp":"2026-11-18T14:30:00+00:00","open":120,"high":121,
                          "low":119,"close":120,"volume":1000}]
        result=future_outcome(rows,"2026-11-17T14:31:00Z",3)
        self.assertFalse(result["complete"])
        self.assertEqual(result["reason"],"same_session_horizon_not_available")

    def test_multi_symbol_requires_keyed_data(self):
        prediction={"prediction_id":"p1","input_observed_at":"2026-11-17T14:33:00Z",
                    "symbols":["SPY","XOM"],"direction":"up"}
        with self.assertRaises(ValueError): replay_prediction(prediction,candles(),lambda x:x)

if __name__=="__main__": unittest.main()

