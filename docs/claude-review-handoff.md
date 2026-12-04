# Independent review handoff

Review the combined draft PR #13 against main. Goal: autonomous paper-only SPY execution and evidence of $10/day net, not additional architecture. Review actual code and tests, not just this document.

Priority checks: broker origin and approval binding, uncertain submission recovery, open-order monitoring, position evidence freshness, worker concurrency, five-minute scheduling, historical no-lookahead, candidate lineage, Pi grading, cost accounting, matched-date comparison and uncertainty. Identify blockers and propose minimal fixes. Do not change code or inspect reserved outcomes during review.

Historical importer: python -m midas_core.historical_import CONFIG.json BARS.csv QUOTES.csv STORIES.csv OUTPUT.json. CSV headers match the corresponding objects in tests/fixtures/paper_sessions.json. CONFIG contains the packet fields except sessions. Then python -m midas_core.historical_comparison OUTPUT.json REPORT.json. Output paths must not exist. Explicitly verify source coverage before setting comparison_evidence_verified. This flag is an attestation, not proof.

Important limitation: this importer accepts normalized CSV, not raw Databento DBN payloads. Actual provider schema, instrument mapping, event/receipt clocks, bar availability, news coverage, calendar and costs require local verification and a provider-specific export step. No reserved market data was read and no historical profit was established. Broker paper fill/close remains unverified. Keep credentials and licensed data out of GitHub and any external AI review.
