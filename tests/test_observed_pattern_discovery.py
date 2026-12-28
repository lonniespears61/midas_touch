from datetime import datetime,timedelta,timezone
import unittest

from midas_core.observed_pattern_discovery import discover

T=datetime(2026,12,21,14,30,tzinfo=timezone.utc)
M=timedelta(minutes=1)


def session(ordinal,opening,prices,*,offsets=None):
    offsets=offsets or list(range(1,len(prices)+1))
    return dict(ordinal=ordinal,start=opening.isoformat(),
                end=(opening+max(offsets)*M).isoformat(),
                closes=[dict(end=(opening+i*M).isoformat(),
                             available=(opening+i*M).isoformat(),price=str(p))
                        for i,p in zip(offsets,prices)])


def payload(*sessions):
    return dict(provenance="synthetic",
                market=dict(instrument="SPY",feed="fixture",price_basis="raw",
                            session_kind="regular"),
                sessions=list(sessions))


def run(data,**changes):
    args=dict(lengths=[1,2,3,4],horizons=[1,2],lags=[1,2,1440],
              min_occurrences=1,min_sessions=1,top=100)
    args.update(changes)
    return discover(data,**args)


def find(result,pattern,horizon=1,family="sequence"):
    return next(r for r in result["ranked"].get(family,[])
                if r["pattern"]==pattern and r["horizon_minutes"]==horizon)


class ObservedPatternDiscoveryTests(unittest.TestCase):
    def test_all_suffix_lengths_and_alternating_moves(self):
        data=payload(session(1,T,[100,101,100,101,100,101,100,101,100]))
        r=run(data)
        x=find(r,"UDU")
        self.assertEqual(x["matured"],3)
        self.assertEqual(x["down"],3)
        self.assertEqual(x["probability_down"],1)
        self.assertEqual(x["distinct_sessions"],1)
        self.assertLess(x["nonoverlap"],x["matured"])
        self.assertEqual(find(r,"DU")["down"],3)
        self.assertEqual(find(r,"UDUD")["up"],2)
        self.assertFalse(r["profit_evaluated"])
        self.assertFalse(r["order_authorized"])
        self.assertEqual(r,run(data))

    def test_gaps_do_not_create_patterns_or_targets(self):
        data=payload(session(1,T,[100,101,102,99,100,101,102],
                             offsets=[1,2,3,6,7,8,9]))
        r=run(data)
        self.assertEqual(r["gaps"],1)
        self.assertEqual(find(r,"U",2)["missing"],3)
        self.assertNotIn("UD", [x["pattern"] for x in r["ranked"]["sequence"]])
        self.assertNotIn("UUUU",[x["pattern"] for x in r["ranked"]["sequence"]])

    def test_exact_lag_cross_session_and_constant_return(self):
        r=run(payload(session(1,T,[100,101,100,101,100]),
                      session(2,T+timedelta(days=1),[100,101,100,101,100])))
        row=next(x for x in r["elapsed_lag_correlations"] if x["lag_minutes"]==1440)
        self.assertEqual(row["scope"],"cross_session")
        self.assertEqual(row["pairs"],4)
        self.assertAlmostEqual(row["correlation"],1)
        self.assertEqual(find(r,"UD")["distinct_sessions"],2)
        self.assertEqual(run(payload(session(1,T,[100,100,100,100])),
                             min_sessions=2)["ranked"],{})

    def test_stride_and_work_limit(self):
        r=run(payload(session(1,T,[100,101,102,101,100,99,100,101,102,103])),
              stride=2,horizons=[2],lengths=[1,2])
        self.assertEqual(r["configuration"]["stride_minutes"],2)
        self.assertEqual(find(r,"DU",2)["up"],1)
        with self.assertRaises(ValueError):
            run(payload(session(1,T,[100,101,100])),max_work=1)

    def test_reserved_late_and_duplicate_rejected(self):
        data=payload(session(1,T,[100,101,100]))
        with self.assertRaises(ValueError):
            run({**data,"provenance":"reserved"})
        data["sessions"][0]["closes"][1]["available"]=(T+3*M).isoformat()
        with self.assertRaises(ValueError):
            run(data)
        with self.assertRaises(ValueError):
            run(payload(session(1,T,[100,101]),session(1,T+timedelta(days=1),[100,101])))
