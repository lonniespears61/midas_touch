import copy
import tempfile
import unittest
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock
from midas_core.approved_paper_execution import PaperDecisionRuntime, REQUIRED_CHECKS, snapshot_id
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.execution_mode import ExecutionMode
from midas_core.paper_recovery import resolve
from midas_core.orchestrator import PaperOrchestrator
from midas_core.session_calendar import in_core_session, session_hours, validate_sessions

class SafeRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = AnomalySuspension(Path(tmp.name) / "journal.sqlite")
        self.now = datetime(2026,12,7,15,tzinfo=timezone.utc)
        self.broker = Mock(_account_id="fixture")
        self.pos = {"account":"fixture","contract_id":"SPY261207C00500000","quantity":1,"available_quantity":1}
        self.snap = {"observed_at":self.now.isoformat(),"account":"fixture","equity":"1000","committed":"0",
                     "capital_evidence":dict(authorized="100",uncommitted="100",buying_power="90",
                                             held_risk="0",pending_risk="0",coverage_verified=True),
                     "daily_realized_pnl":"0","fees":"0.25","positions":[],"ownership_verified":True,"open_order_count":0}
        self.packet = dict(id="d",snapshot_id=snapshot_id(self.snap),paper_account_id="fixture",origin="forward_paper",
                     paper_only=True,timestamp=self.now.isoformat(),action="enter",reason="fixture",rules_version="fixture",
                     quantity=1,contract_id=self.pos["contract_id"],limit_price="0.05",prediction_ids=["c"],jones_ids=["j"])
        self.stop = Mock(return_value=False)
        self.auth = Mock(return_value=True)
        self.reader = Mock(side_effect=lambda key:copy.deepcopy(self.snap))
        self.mode_reader = Mock(return_value=ExecutionMode.PAPER)
        self.proof = dict.fromkeys(REQUIRED_CHECKS, True)
        self.proof.update(account="fixture", decision_id="d", paper_only=True, observed_at=self.now.isoformat())
        self.run = PaperDecisionRuntime(self.broker,authority=object(),read_decision=lambda k:self.packet,read_snapshot=self.reader,
                        read_readiness=lambda *_: self.proof,
                        authorized=self.auth,stopped=self.stop,suspension=self.ledger,clock=lambda:self.now,
                        read_verified_account_mode=self.mode_reader)
        def submit(e,t,o,v,r,*,authority,before_claim,before_place):
            if not v["valid"] or not r["approved"]:
                raise ValueError("Rejected approval")
            before_claim()
            before_place()
            return o
        self.broker._submit_approved.side_effect = submit

    def test_every_missing_negative_or_ambiguous_readiness_blocks(self):
        original = self.proof
        for name in (*REQUIRED_CHECKS, "paper_only", "decision_id", "account", "observed_at"):
            for bad in (None, False, 1, "yes"):
                with self.subTest(name=name, bad=bad):
                    self.proof = original.copy()
                    if bad is None:
                        del self.proof[name]
                    else:
                        self.proof[name] = bad
                    with self.assertRaises(ValueError):
                        self.run.execute("d")
        self.proof = dict(original, observed_at=(self.now-timedelta(seconds=6)).isoformat())
        with self.assertRaises(ValueError):
            self.run.execute("d")
        self.run._read_readiness = None
        with self.assertRaises(ValueError):
            self.run.execute("d")
        self.broker._submit_approved.assert_not_called()

    def test_legacy_readiness_does_not_authorize_new_policy(self):
        for new, old in (
            ("supervised_test_protocol_approved", "independent_strategy_acceptance"),
            ("paper_lifecycle_test_ready", "paper_lifecycle_accepted"),
            ("current_sandbox_lineage_complete", "journal_lineage_complete"),
            ("conservative_paper_costs_documented", "costs_verified"),
        ):
            with self.subTest(new=new):
                original = self.proof.copy()
                self.proof.pop(new)
                self.proof[old] = True
                with self.assertRaisesRegex(ValueError, "readiness"):
                    self.run.execute("d")
                self.proof = original
        self.broker._submit_approved.assert_not_called()

    def test_revoked_readiness_at_placement(self):
        def submit(*args, before_claim, before_place, **kwargs):
            before_claim()
            self.proof["current_sandbox_lineage_complete"] = False
            before_place()
            self.fail("Revoked journal evidence reached placement")
        self.broker._submit_approved.side_effect = submit
        with self.assertRaisesRegex(ValueError, "readiness"):
            self.run.execute("d")

    def test_missing_or_changed_capital_blocks_entry(self):
        changed=copy.deepcopy(self.snap)
        changed["capital_evidence"]["buying_power"]="0"
        self.reader.side_effect=[self.snap,changed]
        with self.assertRaisesRegex(ValueError,"changed"):
            self.run.execute("d")
        self.snap.pop("capital_evidence")
        self.packet["snapshot_id"]=snapshot_id(self.snap)
        self.reader.side_effect=[self.snap]
        with self.assertRaisesRegex(ValueError,"missing_capital"):
            self.run.execute("d")

    def test_warren_combined_and_per_trade_limits_include_fees(self):
        from agents.agent_03_warren.risk import Warren
        evidence=dict(authorized=100,uncommitted=90,buying_power=90,
                      held_risk=7,pending_risk=3,coverage_verified=True)
        gate=Warren.paper_capital_gate
        self.assertTrue(gate(evidence,10,19,1).approved)
        self.assertEqual(gate(evidence,10,20,".01").reason,"authorized_trade_limit")
        self.assertEqual(gate(dict(evidence,pending_risk=4,uncommitted=89),11,19,1).reason,
                         "authorized_combined_limit")
        for field in ("buying_power","uncommitted"):
            self.assertFalse(gate(dict(evidence,**{field:19}),10,19,1).approved)
        self.assertFalse(gate(evidence,7,1,0).approved)

    def test_runtime_builds_approvals_and_rechecks(self):
        order=self.run.execute("d")
        self.assertEqual(order["execution_origin"],"webull_paper")
        self.assertEqual(order["snapshot_id"],self.packet["snapshot_id"])
        self.assertEqual([x.args[0] for x in self.reader.call_args_list],[self.packet["snapshot_id"],None])
        self.assertGreaterEqual(self.auth.call_count,3)

    def test_execution_mode_mismatches_block(self):
        for mode in (ExecutionMode.LIVE, None, "paper", True):
            with self.subTest(mode=mode):
                self.mode_reader.return_value = mode
                with self.assertRaises(ValueError):
                    self.run.execute("d")
        self.mode_reader.return_value = ExecutionMode.PAPER
        self.run._requested_mode = ExecutionMode.LIVE
        with self.assertRaises(ValueError):
            self.run.execute("d")
        self.broker._submit_approved.assert_not_called()

    def test_factory_uses_same_persistent_journal_and_sandbox_account(self):
        from importlib import import_module
        from unittest.mock import patch
        adapter = import_module("agents.06-barry.webull_paper_orders")
        self.ledger.record("existing-anomaly", self.now)
        readers = dict(read_decision=lambda k:self.packet, read_snapshot=self.reader,
                       read_readiness=lambda *_: self.proof,
                       authorized=self.auth, stopped=self.stop, clock=lambda:self.now)
        with patch.object(adapter, "WebullPaperOrders", return_value=self.broker) as make, \
                patch("midas_core.webull_paper.select_paper_account", return_value={"account_id":"fixture"}) as select:
            runtime = PaperDecisionRuntime.for_paper_account("fixture", self.ledger.database_path, **readers)
            self.assertEqual(make.call_args.args, ("fixture", self.ledger.database_path))
            self.assertEqual(runtime.suspension.database_path, self.ledger.database_path)
            with self.assertRaisesRegex(ValueError, "anomaly_research_suspension"):
                runtime.execute("d")
            select.assert_called_with(self.broker._client, "fixture")
            self.broker._submit_approved.assert_not_called()
            with self.assertRaisesRegex(ValueError, "cannot be overridden"):
                PaperDecisionRuntime.for_paper_account("fixture", self.ledger.database_path,
                    read_verified_account_mode=self.mode_reader, **readers)

    def test_mode_change_after_approval_stops_placement(self):
        def submit(e, t, o, v, r, *, authority, before_claim, before_place):
            before_claim()
            self.mode_reader.return_value = ExecutionMode.LIVE
            before_place()
            self.fail("An entry reached placement with mismatched account mode")
        self.broker._submit_approved.side_effect = submit
        with self.assertRaisesRegex(ValueError, "Verified paper account required"):
            self.run.execute("d")

    def test_reject_projected_daily_loss_before_placement(self):
        self.packet["limit_price"] = "1.10"
        with self.assertRaisesRegex(ValueError, "projected_daily_loss_limit_exceeded"):
            self.run.execute("d")
        self.broker._submit_approved.assert_not_called()

    def test_persistent_hold_blocks_entry_and_allows_covered_exit(self):
        self.ledger.record("anomaly", self.now)
        self.run.suspension = AnomalySuspension(self.ledger.database_path)
        with self.assertRaisesRegex(ValueError, "anomaly_research_suspension"):
            self.run.execute("d")
        self.broker._submit_approved.assert_not_called()
        self.snap["positions"] = [self.pos]
        self.packet.update(action="exit", snapshot_id=snapshot_id(self.snap))
        self.broker.owned_quantity.return_value = 1
        self.assertEqual(self.run.execute("d")["side"], "sell_to_close")

    def test_new_hold_stops_claim_and_placement(self):
        for stage in ("claim", "place"):
            with self.subTest(stage=stage):
                ledger = AnomalySuspension(Path(self.ledger.database_path).with_name(stage + ".sqlite"))
                self.run.suspension = ledger
                def submit(e, t, o, v, r, *, authority, before_claim, before_place):
                    if stage == "claim":
                        ledger.record(stage, self.now)
                    before_claim()
                    if stage == "place":
                        ledger.record(stage, self.now)
                    before_place()
                    self.fail("An entry reached placement during a hold")
                self.broker._submit_approved.side_effect = submit
                with self.assertRaisesRegex(ValueError, "anomaly_research_suspension"):
                    self.run.execute("d")

    def test_ledger_failure_blocks_entry(self):
        from unittest.mock import patch
        with patch.object(self.ledger, "entry_block_reason", side_effect=OSError("unavailable")):
            with self.assertRaises((ValueError, OSError)):
                self.run.execute("d")
        self.broker._submit_approved.assert_not_called()

    def test_reject_changed_account_at_claim_time(self):
        self.reader.side_effect=[self.snap,{**self.snap,"committed":"50"}]
        with self.assertRaisesRegex(ValueError,"changed"):
            self.run.execute("d")

    def test_stale_future_wrong_account_and_origin_block(self):
        for changes in (dict(timestamp=(self.now-timedelta(seconds=6)).isoformat()),
                        dict(timestamp=(self.now+timedelta(seconds=1)).isoformat()),dict(origin="synthetic"),
                        dict(paper_account_id="other"),dict(snapshot_id="fabricated")):
            with self.subTest(changes=changes):
                original=dict(self.packet)
                self.packet.update(changes)
                with self.assertRaises(ValueError):
                    self.run.execute("d")
                self.packet=original
        self.broker._submit_approved.assert_not_called()

    def test_manual_position_not_adopted_and_exit_requires_held(self):
        self.snap["positions"]=[self.pos]
        self.packet.update(action="exit", snapshot_id=snapshot_id(self.snap))
        self.broker.owned_quantity.return_value=0
        with self.assertRaisesRegex(ValueError,"ownership"):
            self.run.execute("d")
        self.broker.owned_quantity.return_value=1
        self.assertEqual(self.run.execute("d")["side"],"sell_to_close")
        self.packet.update(quantity=2)
        with self.assertRaisesRegex(ValueError,"quantity"):
            self.run.execute("d")

    def test_stop_and_revocation_block(self):
        for stop, approved in ((True,True),(False,False),(None,True)):
            self.stop.return_value, self.auth.return_value=stop,approved
            with self.assertRaises(ValueError):
                self.run.execute("d")
        self.broker._submit_approved.assert_not_called()

    def test_calendar_holiday_early_close_and_denominator(self):
        self.assertIsNone(session_hours(date(2026,12,25)))
        self.assertFalse(in_core_session(datetime(2026,12,24,18,tzinfo=timezone.utc)))
        self.assertTrue(in_core_session(datetime(2026,12,24,17,59,tzinfo=timezone.utc)))
        for dates,count in ((["2026-12-25"],22),(["2026-06-01"],22)):
            with self.assertRaises(ValueError):
                validate_sessions(dates,count)

    def test_original_claim_migration_preserves_identity_and_needs_exact_account_and_client(self):
        import sqlite3, hashlib
        from contextlib import closing
        from midas_core.paper_recovery import migrate
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"claims.sqlite"
            account=hashlib.sha256(b"fixture").hexdigest()
            with closing(sqlite3.connect(path)) as db,db:
                db.execute("CREATE TABLE webull_paper_submissions(account_key TEXT, order_id TEXT, fingerprint TEXT, client_id TEXT UNIQUE, PRIMARY KEY(account_key,order_id))")
                db.execute("INSERT INTO webull_paper_submissions VALUES (?,?,?,?)",(account,"o","original","c"))
            migrate(path)
            packet=dict(id="o",actor="operator",evidence="synthetic broker letter",outcome="confirmed_not_placed",
                        paper_account_id="fixture",client_order_id="c")
            for bad in (dict(paper_account_id="other"),dict(client_order_id="wrong"),dict(evidence="")):
                with self.assertRaises(ValueError):
                    resolve(path,{**packet,**bad})
            resolve(path,packet)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT fingerprint,client_id FROM webull_paper_submissions").fetchone(),("original","c"))
                self.assertEqual(db.execute("SELECT state FROM paper_submission_state").fetchone(),("confirmed_not_placed",))
                self.assertEqual(db.execute("SELECT count(*) FROM paper_claim_resolution").fetchone(),(1,))

    def test_operator_event_packet_is_once_only(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"events.sqlite"
            with PaperOrchestrator(path) as q:
                q.enqueue("a","broker",{})
                q.claim_next(["broker"])
            packet=dict(id="a",outcome="confirmed_no_effect",actor="operator",evidence="fixture reference")
            resolve(path,packet)
            with self.assertRaises(ValueError):
                resolve(path,packet)
            with PaperOrchestrator(path) as q:
                self.assertFalse(q.unresolved_claims())
                self.assertEqual(q.db.execute("SELECT count(*) FROM event_resolution_audit").fetchone(),(1,))
