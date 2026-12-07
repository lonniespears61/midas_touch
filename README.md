# Midas Touch

Midas implements a paper-trading research system. Start with the [complete-system review brief](docs/claude-review-handoff.md) for the source map, test instructions and outstanding operational checks.

## Rules

- [Midas behavior rules](docs/MIDAS_BEHAVIOR_RULES.md) cover data freshness, agent authority, order handling, monitoring and accounting.
- [Investment rules](docs/INVESTMENT_RULES.md) cover trade selection, sizing, exits and the strategies under paper evaluation.

## Agent folders

- [01 Cronkite](agents/01-cronkite/README.md) — News and rumor gatherer
- [02 Mr. Jones](agents/02-mr-jones/README.md) — Market surveillance
- [03 Warren](agents/agent_03_warren/README.md) — Risk manager
- [04 Carnac](agents/04-carnac/README.md) — Predictive analyst
- [05 Trader Joe](agents/05-trader-joe/README.md) — Trade and position manager
- [06 Barry](agents/06-barry/README.md) — Paper execution
- [07 News Boy](agents/07-news-boy/README.md) — Notifications
- [08 Sherlock](agents/08-sherlock/README.md) — Intelligence investigator
- [12 Ben](agents/12-ben/README.md) — Performance auditor
- [13 Ops](agents/13-ops/README.md) — Operations manager
- [14 Mike / Michael](agents/14-mike/README.md) — Managing director and user liaison
- [15 Felix](agents/15-felix/README.md) — Order clerk

Historical numbering is preserved: 09 deferred; 10 and 11 removed, not active agents. Felix uses new number 15. Warren's existing folder path is retained to preserve prototype references.

## Implementation and design

The offline replay joins forecasts, market observations, paper decisions, risk and order validation, simulated fills, and cost evaluation. The broker adapter and read-only position monitor are separate entry points. Several agent folders contain role specifications only. The current release has no demonstrated unattended order-to-close lifecycle or validated profitability.

Read the [design architecture](docs/ARCHITECTURE.md), [historical comparison protocol](docs/historical-comparison-protocol.md), and [review brief](docs/claude-review-handoff.md) together. Dated checkpoints describe the revision inspected on their stated date.

## Agent naming history

Owner confirmed December 7, 2026.

| Agent | Inspiration |
|---|---|
| Cronkite | Walter Cronkite |
| Mr. Jones | Dow Jones |
| Warren | Warren Buffett |
| Carnac | Carnac the Magnificent, Johnny Carson |
| Trader Joe | Trader Joe's wordplay |
| Barry | Barry Allen (The Flash), speed of execution |
| News Boy | Traditional newspaper delivery boy |
| Sherlock | Sherlock Holmes |
| Ben | Ben Matlock, evidence and fact-finding |
| Ops | Operations |
| Mike / Michael | Michael the Archangel, leadership and oversight |
| Felix | Felix Unger, meticulous attention to detail |
| Pythagoras (Pi) | Pythagoras, mathematics and quantitative analysis |

Pi is a named mathematical role; this entry does not establish a deployed standalone agent.
