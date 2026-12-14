"""Collect current readiness attestations from explicitly configured local sources.

This adapter does not create evidence, authorize trading, read a proposal or
promote observer diagnostics. Source callbacks are a trusted operator-side
configuration boundary; the caller must implement and authenticate them.
"""
from datetime import datetime, timezone
from types import MappingProxyType

from midas_core.approved_paper_execution import REQUIRED_CHECKS, fresh


class ReadinessEvidence:
    def __init__(self, sources, *, clock=lambda: datetime.now(timezone.utc)):
        # No default source, blanket approval callback, or optional gate.
        if set(sources) != set(REQUIRED_CHECKS):
            raise ValueError("Exactly the required readiness sources must be configured")
        if not all(callable(source) for source in sources.values()):
            raise ValueError("Readiness sources must be callable")
        self._sources = MappingProxyType(dict(sources))
        self._clock = clock

    def __call__(self, account, decision_id):
        if not all(isinstance(x, str) and x.strip() for x in (account, decision_id)):
            raise ValueError("Readiness requires explicit account and decision")
        evidence = {}
        for gate in REQUIRED_CHECKS:
            row = self._sources[gate](account, decision_id)
            if (type(row) is not dict or row.get("gate") != gate
                    or row.get("paper_only") is not True
                    or row.get("account") != account
                    or row.get("decision_id") != decision_id
                    or row.get("passed") is not True
                    or not isinstance(row.get("observed_at"), str)
                    or not isinstance(row.get("evidence_id"), str)
                    or not row["evidence_id"].strip()):
                raise ValueError("Invalid readiness evidence: " + gate)
            # Copy validated values rather than retain a mutable source payload.
            evidence[gate] = (row["observed_at"], row["evidence_id"])
        now = self._clock()
        # All sources must still be fresh together, not just when individually read.
        oldest = min(fresh(stamp, now) for stamp, _ in evidence.values())
        return dict(account=account, decision_id=decision_id, paper_only=True,
                    observed_at=oldest.isoformat(),
                    evidence_ids={gate: item[1] for gate, item in evidence.items()},
                    **dict.fromkeys(REQUIRED_CHECKS, True))
