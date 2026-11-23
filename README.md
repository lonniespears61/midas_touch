# Midas Touch — agent checkpoint

Private project. Paper-only design and limited prototype; no live trading authorized.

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

## Saved state

- [Current architecture](docs/ARCHITECTURE.md)
- [Decision checkpoint](docs/Midas_Checkpoint_2026-11-15.md)
- [Open decisions](docs/PENDING_NOTES.md)
- Earlier architecture preserved in docs/history. Existing Cronkite policy files and Warren risk.py are preserved, but have not been reconciled or tested against the newer requirements. Current role READMEs take precedence for design; do not deploy the prototype.

This stopping point consolidates the previous prototype and documentation branches and adds all 12 active agent folders. Documentation verification only; no claim of working integration or passing code tests.
