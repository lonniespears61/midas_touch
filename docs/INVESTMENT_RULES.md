# Midas investment rules

These rules govern what Joe may trade, how much Warren may approve and when a position should close. Every strategy routes its orders to Webull PaperTrade, whichever source supplies its quotes. See the [broker and data-provider rule](MIDAS_BEHAVIOR_RULES.md).

## Agreed rules

At each forecast, Carnac considers SPY's movement and any relevant news known at that time. A new story is optional. The four outlooks are **up**, **down**, **no prediction**, and **hold steady**. Hold steady forecasts little change in the underlying price over the forecast window. No prediction records insufficient evidence to make a forecast. Joe decides independently whether to hold an existing position.

| Decision | Rule | Current state |
|---|---|---|
| Instrument and sizing | Start with SPY same-day-expiry options and a planned $500 paper balance. Each proposed trade, including fees, may use up to 20% of actual current equity. Total commitments must fit within equity. | Warren enforces the percentage and available equity. At $500, the per-trade limit is $100 including fees. [Warren](../agents/agent_03_warren/risk.py) |
| Entry | Joe may act on Carnac's forecast before the price moves. Jones provides independent market context. Joe may also hold or do nothing. | Joe records decisions. An autonomous entry strategy still needs evaluation. [Trader Joe](../agents/05-trader-joe/README.md) |
| Exit | Sell purchased options to close before the broker's exercise deadline; never exercise or hold options overnight. Stocks may be held overnight only under explicitly authorized circumstances; report the justification. Joe may take an available net profit even if Carnac missed the move. | The broker-specific cutoff, exit buffer, profit and loss thresholds and partial exits are open. Joe can record an independent exit from a matching paper-position review. The order must match its account and contract and fit the available closing quantity. [Exit policy](Midas_Checkpoint_2026-11-15.md) |
| Objective | Measure progress against $10 true net per trading day. The target never forces an entry. | Ben reports results after costs under the [financial baseline](FINANCIAL_PERFORMANCE_BASELINE.md). |

The December 26 owner reaffirmation does not authorize any new stock holding exception or change a safety cutoff. An unresolved closing option or unauthorized stock holding is a critical exception requiring immediate notification; never conceal it in a routine daily report.

## Implemented setting needing review

Warren currently rejects a proposal when the realized daily loss reaches 5% of current equity. The ordinary assessment applies the daily-loss check. The covered-close path separately checks the sell-to-close side, held quantity and zero proposed cost. Verify the caller supplies current position evidence before unattended trading.

## Candidates for paper research

Test opening-range breaks, higher-than-usual volume and VWAP retests as possible call or put signals. Compare news alone, charts alone and both together on unseen dates. For news surprises, use the forecast available before the release and score only movement after Midas received the news. These are research candidates. None is an approved automatic entry condition.
