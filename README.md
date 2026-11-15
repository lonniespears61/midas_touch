# Midas Touch — offline prototype

Barry (agent 06) handles paper-only order validation through a fake broker. Warren (agent 03) independently enforces the 20% per-trade equity exposure cap, including estimated fees.

Run: `python -m unittest discover -s tests -v`

No Webull connection or live orders. Order IDs are currently held in memory, **not crash-safe**. SQLite persistence and broker reconciliation are required before network trading. This prototype is not production-ready.
