# Shared probability engine — objective 1

Owner approved consolidation after correcting SPY-only scope. Claim #7903285143, issue #11. Short-term mechanical trade engine remains Codex's assignment. ChatGPT owns probability work. This is consolidation into a usable offline forecasting interface, not another search for a predictive edge. No live or paper order authorization, new spending, reserved data access, trading runtime activation, or changes to mechanical-engine/risk/agent files.

## Interface and method

research.shared_probability exposes Market(instrument_id, asset_class, feed, price_basis, session_kind), Close(end, available, price), Session(market, start, end, closes), ProbabilityEngine(training_sessions, cutoff).predict(current_session_prefix, as_of). Exact instrument identifier (including option expiry, strike, right where relevant), source, price convention and session class remain separate. No SPY default for unrelated securities. Feed identity and calendar/session eligibility must be authenticated by the caller. Unknown profile or incomplete history yields abstention, not invented 50/50 odds. Use stable instrument identifiers with corporate-action/symbology handling in ingestion. No broker adapter or new dependency installation.

Reuses existing numerical forward, eight-change magnitude features, training tertiles, historical frequency and fixed prior-equivalent count/magnitude estimators. Direction uses pooled empirical up/down/unchanged probabilities within each matching instrument/session/feed/price profile; no directional boost from rejected or unvalidated features. Expected absolute endpoint movement uses existing clock/magnitude estimate with fixed 20 pooled prior-equivalent observations, falling back to the matching pool. This is an exploratory size estimate; it is separate from the pooled direction-conditional means, not a coherent joint conditional distribution. Six existing horizons: 1/3/5/15/30/60 minutes from the most recent completed close. Explicit as-of, fit cutoff, session bounds, availability, exact-minute ordering, gap handling, known nine-close window within one minute of decision and future target within session. No cross-session forecasts; no training on incomplete/future sessions. Input availability is a caller-supplied fact, not a broker freshness certification. Historical archives used in this test assume completion-time availability, not measured receipt latency.

## Owner scope correction

All three areas use the same engine:
- SPY underlying and options (separate exact-contract history; do not infer option-price probabilities from underlying-price outcomes).
- Existing holdings (load broker-verified inventory and corresponding actual market history without changing positions).
- Premarket opportunities, regardless of country: price strictly below $4; public float no greater than 1,000,000 shares; gain at least 20% relative to previous regular-session close. Apply to point-in-time eligible candidates, no current float substituted for historical float. These are owner-approved selection criteria, not proof of profitability or an order instruction. Preserve existing PremarketResearch scanner and data. No second scanner built here.

## Verification

Actual isolated Linux harness run: 28 targeted tests passed, six new and 22 reused. Reused local probability_baseline, sequence_probability, magnitude_probability and early_spy_evaluation blobs match branch; WP2B harness retains the exact numerical kernel/constants, not its complete original dependency tree. Source blob 08c97f6d53d3652e4562221ff481b5c1d2265222, tests e7ee86d235ec6bac01de465fe0768ebb25c298cb. Real SPY functional replay: existing verified 96 early SPY sessions, first 64 fit, subsequent 32 session prefixes of nine closes, generated 192 valid JSON-safe forecasts (six per session), probabilities sum to one. No future closes supplied to predict. This verifies calculation/interface execution, not new accuracy evidence; all evaluation days already inspected. Holdings, exact-contract options and premarket tests use explicitly synthetic histories, not actual portfolio/low-float predictions. Later reserve untouched. No full repository regression, Windows or broker qualification.

Example reproduction (existing research environment, from repository root):
```python
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from dataclasses import replace
import json
from research.early_spy_evaluation import sessions
from research.shared_probability import Market, Close, Session, ProbabilityEngine, MINUTE
m = Market('EQUS.MINI:15144:SPY','equity','EQUS.MINI','minute_close','regular')
def convert(d,p):
    start = datetime.combine(datetime.fromisoformat(d).date(),time(9,30),tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
    return Session(m,start,start+len(p)*MINUTE,tuple(Close(start+i*MINUTE,start+i*MINUTE,float(x)) for i,x in enumerate(p,1)))
ss = [convert(d,p) for d,p in sessions(Path('/path/to/early-SPY-batch'))]
engine = ProbabilityEngine(ss[:64],ss[63].end)
for s in ss[64:]:
    s = replace(s,closes=s.closes[:9])
    print(json.dumps(engine.predict(s,s.closes[-1].end),allow_nan=False))
```

Run `python -B -m unittest research.test_shared_probability research.test_probability_baseline research.test_sequence_probability research.test_magnitude_probability research.test_clock_magnitude_probability research.test_volume_probability research.test_price_position_probability research.test_intraday_momentum`.

## Acceptance and next work

GREEN — shared offline calculation interface, SPY functional replay, synthetic multiple-instrument paths. RED — integrated operational probability service, actual existing-holdings and premarket profiles, calibrated directional advantage, durable learning and profitable paper operation. Actual option contract probability profiles need matching historical prices; same-day contracts may have sparse history. Premarket histories require appropriate session and float/gap provenance. Full regression and environment/dependency qualification before operational integration; do not bypass the suspended runtime. No claim that exact-contract past history is sufficient for a new contract. No trading decision or online learning implemented in this objective. Next priority is connect owned instrument history and actual portfolio/candidate identities to the shared interface, then complete standardized forecast and outcome/learning interfaces under the agreed plan, without new research prerequisites. Code reuse, no additional purchases, no Codex. Main not merged.
