import json
import sqlite3
import unittest

from midas_core.blind_spot_learning import news_case, review, search_plan


def event(day, outcome, version=None, stage="recognition", strategy="SPY_0DTE"):
    d=f"2026-12-{day:02}"
    return dict(strategy=strategy, family="political leadership", event_id=d,
                stage=stage, start=d+"T14:00:00Z", deadline=d+"T14:05:00Z",
                reviewed_at=d+"T22:00:00Z", outcome=outcome, evidence_ref="reviewed ledger",
                version=version,candidate_changes=["leadership keywords"])


class BlindSpots(unittest.TestCase):
    def test_correction_retest_requires_later_actual_version_and_reopens(self):
        rows=[event(1,"miss"),event(2,"miss"),event(3,"pass")]
        fix=dict(strategy="SPY_0DTE",family="political leadership",stage="recognition",
                 version="v2",change="new keywords",evidence_ref="configuration receipt",
                 applied_at="2026-12-03T23:00:00Z")
        self.assertEqual(review(rows,[])[0]["status"],"repeated_blind_spot")
        self.assertEqual(review(rows,[fix])[0]["status"],"awaiting_next_event")
        rows.append(event(4,"pass","v1"))
        self.assertEqual(review(rows,[fix])[0]["status"],"awaiting_next_event")
        rows.append(event(5,"pass","v2"))
        self.assertEqual(review(rows,[fix])[0]["status"],"correction_passed_but_later_cases_unresolved")
        rows.extend([event(6,"miss","v2"),event(7,"pass","v2")])
        self.assertEqual(review(rows,[fix])[0]["status"],"correction_failed_again")

    def test_distinct_strategy_and_duplicate_events(self):
        a=event(1,"miss")
        b=event(1,"miss",strategy="LOW_FLOAT")
        self.assertEqual(len(review([a,b],[])),2)
        with self.assertRaises(ValueError):
            review([a,a],[])

    def test_receipt_and_counterfactual_separate(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE observations(id,source,observed_at,payload)")
        db.execute("INSERT INTO observations VALUES(?,?,?,?)",(1,"wire","2026-12-01T14:01:00Z",json.dumps({"title":"Prime minister scandal"})))
        case=dict(event(1,"unknown"),external_source="verified wire",keywords=["prime minister"],
                  coverage_ref="checked local coverage",search_complete=True)
        r=news_case(db,case)
        self.assertEqual(r["unreviewed_leads"],[1])
        self.assertEqual(r["observations"][0]["outcome"],"unknown")
        case["verified_observation_ids"]=[1]
        case["recognition"]={"recognized":False,"recorded_at":"2026-12-01T14:02:00Z","evidence_ref":"contemporaneous decision"}
        r=news_case(db,case)
        self.assertEqual([e["outcome"] for e in r["observations"]],["pass","miss"])
        case=dict(event(2,"unknown"),external_source="verified wire",keywords=["minister"],
                  coverage_ref="checked local coverage",search_complete=True,
                  counterfactual={"recognized":False,"version":"v1","evidence_ref":"frozen diagnostic"})
        r=news_case(db,case)
        self.assertEqual([e["outcome"] for e in r["observations"]],["miss","unknown","miss"])
        self.assertEqual(r["observations"][2]["stage"],"diagnostic_recognition")
        case.pop("coverage_ref")
        self.assertEqual(news_case(db,case)["observations"][0]["outcome"],"unknown")

    def test_late_not_backdated(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE observations(id,source,observed_at,payload)")
        db.execute("INSERT INTO observations VALUES(?,?,?,?)",(1,"wire","2026-12-01T14:06:00Z","{}"))
        case=dict(event(1,"unknown"),external_source="wire",verified_observation_ids=[1],
                  coverage_ref="journal checked",search_complete=True)
        self.assertEqual(news_case(db,case)["observations"][0]["outcome"],"late")
        case["recognition"]={"recognized":True,"recorded_at":"2026-12-01T14:04:00Z","evidence_ref":"prediction"}
        with self.assertRaises(ValueError):
            news_case(db,case)
    
    def test_search_terms_and_unknown(self):
        m=dict(strategy="LOW_FLOAT",symbol="XYZ",aliases=["Example Corp"],industry=["biotech"],
               start="2026-12-01T14:00:00Z",end="2026-12-01T14:20:00Z",event_terms=["FDA"])
        self.assertIn('"Example Corp" FDA',search_plan(m)["queries"])
        self.assertEqual(review([event(1,"unknown")],[]),[])

    def test_daily_checkpoint_carries_forward(self):
        from research.news_blind_spot_audit import run
        a=run({"observations":[event(1,"miss")]})
        b=run({"observations":[event(2,"miss")]},previous=a)
        self.assertEqual(b["blind_spots"][0]["status"],"repeated_blind_spot")
        self.assertEqual(len(a["observations"]),1)
        self.assertFalse(b["historical_forecasts_changed"])
        with self.assertRaises(ValueError):
            run({"observations":[event(1,"miss")]},previous=a)

    def test_replay_window_audit_only_searches_forward_days(self):
        from midas_core.blind_spot_learning import replay_leads
        w=dict(instrument="XYZ",buy_at="2026-12-01T14:00:00Z",sell_at="2026-12-01T14:05:00Z",net_nano=100)
        record=dict(date="2026-12-01",status="replayed",actual_fills=False,discovery_windows=[w],predictions=[])
        a=replay_leads(record,"LOW_FLOAT","2026-12-02")
        self.assertEqual(a["windows"][0]["review"],"review_unmatched_window")
        self.assertEqual(a["retrospective_searches"],[])
        b=replay_leads(record,"LOW_FLOAT","2026-12-01")
        self.assertEqual(len(b["retrospective_searches"]),1)
        record["predictions"]=[dict(instrument="XYZ",status="closed",entry_at=w["buy_at"],exit_at=w["sell_at"])]
        self.assertEqual(replay_leads(record,"LOW_FLOAT","2026-12-01")["retrospective_searches"],[])

    def test_cli_private_checkpoint_no_overwrite(self):
        from pathlib import Path
        from subprocess import run
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=root/"day.json"
            target=root/"review.json"
            manifest.write_text(json.dumps({"observations":[event(1,"miss")]}))
            args=["python","-m","research.news_blind_spot_audit","--manifest",str(manifest),"--output",str(target)]
            self.assertEqual(run(args,capture_output=True).returncode,0)
            before=target.read_bytes()
            self.assertNotEqual(run(args,capture_output=True).returncode,0)
            self.assertEqual(target.read_bytes(),before)
