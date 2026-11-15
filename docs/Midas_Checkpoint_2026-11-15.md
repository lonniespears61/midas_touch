# Midas — conversation recovery checkpoint

Date: November 15, 2026. Timezone: America/New_York.

## Authoritative current status

Lonnie states that very little has been implemented or committed. Most of the following is agreed design, not working software. No live trading is authorized. The saved prototype README describes offline fake-broker tests and no submitted Webull orders. This is not evidence of profitable trading.

## Continuity and working agreement

- Preserve these notes so a lost connection does not require reconstructing the conversation.
- During the next few hours of driving and discussion, update this same checkpoint after each substantive decision or correction and at natural pauses. Preserve the file identity; do not create competing checkpoints for routine updates.
- Updates occur while actively handling conversation turns; there is no claim of unattended background saving while disconnected.
- Use one private Midas Touch repository, clearly named agent folders, and hard responsibility boundaries. Keep work in GitHub promptly. Ask Lonnie only when an actual decision, permission, or credential is needed.

## Agreed architecture and behavior

1. Confirmed routing: Cronkite → Carnac → Trader Joe; independently Mr. Jones → Trader Joe. Cronkite’s news handoff is one-way to Carnac only: no Carnac-to-Cronkite return flow and no Cronkite communication with Mr. Jones. Carnac and Mr. Jones do not communicate directly. Trader Joe seeks Warren approval, then sends approved orders to Barry. Prioritize information and decisions before broker integration.
2. Cronkite captures anything potentially moving SPY: news, rumors, politics, executives, S&P 500 companies and industries, social activity, positive or negative claims. Preserve credibility status; a false claim can still move markets. A single viral post can matter; do not require multiple sources. Check enabled sources no more frequently than once every three minutes.
3. Carnac predicts the news-driven market response: direction, magnitude, and timing. Track attention emergence, acceleration, peak, and decline; each stage may support a separate prediction and potential trade, including opposite directions. Mr. Jones independently observes prices, volume, volatility, options, and technical movement and supplies Trader Joe. Trader Joe combines these inputs to decide enter, exit, hold, reverse, or do nothing, including whether a worthwhile opportunity remains. The earlier checkpoint incorrectly assigned news prediction to Mr. Jones; this correction follows the retrieved explicit routing agreement and Lonnie's correction.
4. Ben selects promising candle intervals for multi-timeframe testing, including Bollinger Bands, and analyzes daily.
5. Warren explicitly approves or rejects every trade. Barry executes and logs warnings; Barry does not make trading decisions. Older README language about Barry validation must be reconciled with this later responsibility boundary.
6. If Barry cannot execute for any reason, News Boy provides urgent instructions for Lonnie to execute manually. Trader Joe must receive the confirmed outcome/status and must never duplicate an unresolved order.
7. News Boy sends a summary at 6 PM Eastern only on trading-activity days. This is a design requirement, not a running scheduled service.
8. Ops checks every 15 minutes. Agent communication failures use a two-second timeout and two consecutive misses, trigger immediate reporting and pause new trades. Report every pause/resume, then discard those notices under the discussed retention policy. Detailed timing interaction between periodic checks and communication monitoring remains to be specified.
9. Delete analysis after findings/changes are extracted; retain minimal active, risk, and unfinished records. Testing retention remains open. Preserve this decision checkpoint.
10. Portfolio monitoring and possible automation are future goals, not current trading authorization.

## Discussed but not sufficiently verified

The spoken assistant summary mentioned weekly human spot checks and deliberately incorrect trades to test safeguards. Retrieved context did not establish the exact user-approved scope. Preserve as an unresolved discussion item; do not treat it as authorization to submit intentionally incorrect real orders.

## Implementation evidence and gaps

- Saved artifacts: investment-agents-prototype.zip and README.md.
- Earlier assistant reported Warren and README committed to private Midas Touch; Barry upload remained unconfirmed. Repository contents and privacy have not been independently verified in this conversation.
- Earlier assistant reportedly claimed six offline tests passed; that result has not been independently rerun here.
- README lists no Webull adapter, authentication, market data, order status, cancellation, or fill reconciliation.
- Order-ID reservation is in memory and not crash-safe. Durable duplicate-order prevention and broker reconciliation are needed before network trading; SQLite recovery was discussed.
- Missing account/position synchronization and concurrent exposure reservation across processes.
- Total simultaneous exposure and maximum-loss policy remain unapproved in available evidence.
- Fees are caller estimates, not broker verified. Expiry checks use local date rather than exchange calendar/timezone.

## Resume from here

Continue design discussion with these boundaries intact. Update this same document as decisions change. Verify actual repository contents before claiming implementation or upload completion; reconcile the saved prototype with the newer design and commit authorized work. Do not mistake these notes or proposed schedules for deployed agents, automations, or broker connectivity.

## Checkpoint history

- November 15: recovered recent conversation decisions and recorded Lonnie's correction that very little is implemented or committed.
- November 15: added request for regular updates during the next few hours of driving and conversation.

- November 15: corrected Cronkite handoff to Carnac, documented separate Mr. Jones input to Trader Joe, and restored the explicit responsibility boundaries.

## Accepted filtering and expansion rule

Lonnie accepted relevance screening by Cronkite and impact assessment by Carnac, with the requirement that the design support other stocks and options later. SPY is the initial configured scope, not a hard-coded architectural restriction. Cronkite passes plausibly relevant items with source, timestamp, credibility, and available attention data; groups duplicate reports while preserving changes in spread; does not reject items merely for low attention. Cronkite sends these reports one-way to Carnac.

Design implication: make the monitored instrument list configurable and identify potentially affected symbols in reports, allowing market-wide events to apply to multiple instruments. Later stocks/options expansion is a capability requirement, not authorization to expand current trading scope. Instrument-specific risk limits and execution support will need assessment when expansion is selected.

- November 15: Lonnie explicitly reaffirmed the one-way Cronkite-to-Carnac handoff, with no reverse flow and no Cronkite-to-Mr. Jones communication.

- November 15: Lonnie approved the filtering rule with explicit future support for other stocks and options; SPY remains the initial scope.

## Mandatory options exit policy — user decision

We will not exercise our options. Purchased options must be sold to close before expiration-related exercise risk or broker deadlines. Lonnie described the goal as selling before getting penalized; no specific penalty or fee has been established here.

Design requirements: Trader Joe must plan exits before the applicable cutoff; Warren must enforce the exit policy; Barry executes approved closing orders. A submitted sell order does not count as a completed exit: confirm the fill and remaining position. An unfilled or failed close is urgent and follows the News Boy/manual-execution escalation, with confirmed outcomes returned to Trader Joe and no duplicate unresolved orders. No system can guarantee a fill.

Still to specify and verify before implementation: broker- and product-specific deadlines, an earlier internal exit buffer, and handling if the position cannot be sold. No fixed cutoff time or broker fee is assumed. This policy concerns selling purchased options to close; it does not authorize selling options to open or define short-option assignment handling.

- November 15: Lonnie explicitly directed no option exercise and selling options before expiration-related consequences; recorded as a mandatory design constraint.

## Carnac report and predictive entry — confirmed

Carnac reports affected stock/symbol, predicted direction, estimated move size, expected timing, confidence, invalidation conditions, and whether an update replaces a prior prediction. Carnac may report no clear prediction. Lonnie confirmed these fields and said the subject had already been discussed; do not repeatedly seek approval for this settled design.

Lonnie explicitly rejects requiring market confirmation before entry: the goal is prediction and entering ahead of the anticipated move. Trader Joe may propose an entry while current price movement disagrees with Carnac. Mr. Jones supplies independent market context and execution-relevant data, not a mandatory price-confirmation gate. Warren still must approve every proposed trade, and all existing risk and execution constraints remain. This does not require a trade on every prediction or guarantee predictive success.

The prior assistant's forced choice between predictive entry and mandatory confirmation is resolved: no mandatory market-confirmation wait. This is a design decision, not implemented trading behavior.

- November 15: confirmed Carnac report fields and recorded predictive entry without a mandatory market-confirmation gate.

## Trader Joe manages open positions — confirmed

Trader Joe is responsible for ongoing management of open positions, not merely proposing entries. He monitors updated predictions and Mr. Jones's market data and proposes selling the option to close for profit when the favorable movement creates an appropriate profitable exit. Warren approves/rejects the proposed closing trade and Barry executes; confirmed fills update the position state. Existing failed-execution/manual escalation and no-duplicate rules apply.

Assess profitability from the option's executable sale value relative to its purchase cost and applicable trading costs, not solely from favorable movement in the underlying stock. A favorable underlying move alone does not establish a profitable option exit. Exact profit-taking thresholds, partial exits, and loss-exit criteria are not settled by this statement. Expiration exit requirements remain in force regardless of profit.

- November 15: Lonnie clarified that Trader Joe maintains open positions and initiates profitable option exits when the movement warrants selling.

## Trader Joe requests market updates — confirmed

Trader Joe requests updates from Mr. Jones while managing open positions. This explicitly permits Joe-to-Jones update requests and Jones-to-Joe market-data responses; it does not change the separate one-way Cronkite-to-Carnac boundary or introduce direct Carnac/Jones communication.

Joe compares actual movement and timing with Carnac's predicted movement and timing. If the movement is not meeting the prediction but the option has an available net profit, Joe can propose selling to close rather than waiting for the forecast target. Joe can also take profit from movement Carnac never predicted. A fresh Carnac prediction or confirmation is not required for that profit-taking decision. Warren approval, Barry execution, fill confirmation, and manual fallback remain applicable. This ongoing position monitoring does not impose a market-confirmation gate on entries.

Update frequency and exact exit thresholds are not specified by this decision. If there is no profit, the position must be handled under the separately defined risk/loss rules; do not label a losing exit as profit-taking.

- November 15: Lonnie confirmed Joe requests Jones updates to assess progress against predictions and can take available profit when the movement falls short; clarified profit-taking also covers unpredicted moves.

## Order Clerk approved — administrative validation

Lonnie approved a separate rule-based Order Clerk component after explicitly excluding Barry and distinguishing Warren's risk role from administrative checking. Confirmed name: Felix, inspired by Felix Unger from The Odd Couple; Lonnie accepted the name.

Felix checks order contract identity, quantity, current position, and pending/duplicate orders against Joe's intent. Validated orders go to Barry only with any required risk approval; failures return to Joe with the exact reason. Felix does not choose trades, change Joe's intent, or decide investment merit. Barry remains execution-only. Warren handles exposure, sizing, and loss limits.

The assistant proposed narrowing Warren's discretionary approval to opening/increasing exposure, with no discretionary veto over a genuine position-reducing close. Lonnie approved creating the Clerk; the exact revised Warren approval routing should not be treated as separately finalized merely from that approval. Earlier 'Warren approves every trade' references require reconciliation with this discussion before implementation. Administrative ownership is now settled: Felix, not Warren or Barry.

- November 15: Lonnie said 'Make it so' to the separate Order Clerk design and asked for the clerk's name. Design saved; no implementation claimed.

## GitHub scaffold checkpoint

All 12 active roster agents are included, restoring Sherlock (08) and Mike (14) from the earlier repository architecture. 09 remains deferred and 10/11 removed. Felix is assigned 15 for this scaffold. Agent READMEs distinguish confirmed/recovered name associations from unknown origins. Existing prototype files remain untested and may conflict with the newer role boundaries. Earlier architecture records $500 paper equity and 20% single-trade cap including fees; these recovered values refine the older checkpoint's incomplete risk summary; aggregate maximum loss still needs resolution.
