# Cronkite — social noise filter (initial policy)

Goal: collect potentially market-moving claims without letting one ordinary social-media post influence a trade decision.

## Three separate states
1. **Detected**: retain a single claim with source and UTC timestamp. Do not send a directional trading signal.
2. **Emerging**: independently originated corroborating discussion or an attributable high-impact primary source warrants prompt analyst attention. Reposts of one original post do not count as independent sources.
3. **Market-observed**: Mr. Jones supplies timestamp-aligned evidence of unusual SPY price, volume, or volatility activity. This indicates concurrent market movement, **not proven news causation**.

## Exceptions and safeguards
- A single authoritative primary release (e.g. Federal Reserve decision), or consequential attributable first-hand breaking report, can be escalated immediately without social repetition.
- A viral post may be escalated for investigation if its reach or amplification is unusual, but is not by itself proof of price impact.
- Deduplicate reposts, syndicated articles and copied claims; distinguish independent origins from raw mention counts.
- Keep credibility (verified/disputed/false) separate from attention and market relevance.
- Apply configurable minimum independent-source count and rolling time window, with thresholds calibrated on historical data. **No numerical thresholds are approved yet.**
- The absence of a price response does not prove irrelevance; preserve the event for later review.
- Cronkite never authorizes or executes a trade; Carnac and Trader Joe evaluate, Warren can veto.
