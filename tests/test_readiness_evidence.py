import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from midas_core.approved_paper_execution import (
    REQUIRED_CHECKS, PaperDecisionRuntime, verify_readiness,
)
from midas_core.readiness_evidence import ReadinessEvidence


class ReadinessEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 15, tzinfo=timezone.utc)
        self.rows = {
            gate: dict(gate=gate, account="paper", decision_id="d", paper_only=True,
                       passed=True, observed_at=self.now.isoformat(), evidence_id=gate)
            for gate in REQUIRED_CHECKS
        }
        self.sources = {
            gate: Mock(side_effect=lambda a, d, g=gate: self.rows[g].copy())
            for gate in REQUIRED_CHECKS
        }
        self.reader = ReadinessEvidence(self.sources, clock=lambda: self.now)

    def test_all_sources_read_on_every_invocation(self):
        verify_readiness(self.reader, "paper", "d", self.now)
        proof = self.reader("paper", "d")
        self.assertEqual(set(proof["evidence_ids"]), set(REQUIRED_CHECKS))
        for source in self.sources.values():
            self.assertEqual(source.call_count, 2)
            source.assert_called_with("paper", "d")

    def test_missing_extra_noncallable_sources_rejected(self):
        for gate in REQUIRED_CHECKS:
            partial = dict(self.sources)
            del partial[gate]
            with self.assertRaises(ValueError):
                ReadinessEvidence(partial)
        for change in ({"extra": Mock()}, {REQUIRED_CHECKS[0]: True}):
            with self.assertRaises(ValueError):
                ReadinessEvidence(dict(self.sources, **change))

    def test_invalid_evidence_for_every_gate(self):
        for gate in REQUIRED_CHECKS:
            original = self.rows[gate].copy()
            for changes in (dict(passed=False), dict(passed=1), dict(paper_only=False),
                            dict(account="other"), dict(decision_id="other"),
                            dict(gate="other"), dict(evidence_id=" "),
                            dict(observed_at=(self.now-timedelta(seconds=6)).isoformat()),
                            dict(observed_at=(self.now+timedelta(seconds=1)).isoformat()),
                            dict(observed_at=self.now.replace(tzinfo=None).isoformat())):
                with self.subTest(gate=gate, changes=changes):
                    self.rows[gate] = dict(original, **changes)
                    with self.assertRaises(ValueError):
                        self.reader("paper", "d")
            self.rows[gate] = original

    def test_missing_or_failed_source_blocks(self):
        gate = REQUIRED_CHECKS[-1]
        self.sources[gate].side_effect = None
        self.sources[gate].return_value = {"observed": True, "order_authorized": False}
        with self.assertRaises(ValueError):
            self.reader("paper", "d")
        self.sources[gate].side_effect = OSError("unavailable")
        with self.assertRaises(OSError):
            self.reader("paper", "d")

    def test_oldest_timestamp_not_refreshed(self):
        self.rows[REQUIRED_CHECKS[0]]["observed_at"] = (
            self.now-timedelta(seconds=4)).isoformat()
        proof = self.reader("paper", "d")
        self.assertEqual(proof["observed_at"], (self.now-timedelta(seconds=4)).isoformat())
        self.now += timedelta(seconds=2)
        with self.assertRaises(ValueError):
            self.reader("paper", "d")

    def test_validation_uses_clock_after_read(self):
        start = self.now
        self.now += timedelta(seconds=1)
        for row in self.rows.values():
            row["observed_at"] = self.now.isoformat()
        verify_readiness(self.reader, "paper", "d", start, clock=lambda: self.now)
        with self.assertRaises(ValueError):
            verify_readiness(self.reader, "paper", "d", start)

    def test_supervised_factory_wires_reader_and_rejects_override(self):
        with patch.object(PaperDecisionRuntime, "for_paper_account") as make:
            PaperDecisionRuntime.for_supervised_paper_account(
                "paper", "journal", readiness_sources=self.sources, clock=lambda: self.now)
            reader = make.call_args.kwargs["read_readiness"]
            self.assertIsInstance(reader, ReadinessEvidence)
            verify_readiness(reader, "paper", "d", self.now)
            with self.assertRaises(ValueError):
                PaperDecisionRuntime.for_supervised_paper_account(
                    "paper", "journal", readiness_sources=self.sources, read_readiness=Mock())
            self.assertEqual(make.call_count, 1)


if __name__ == "__main__":
    unittest.main()
