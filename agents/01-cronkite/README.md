# 01 Cronkite — standalone review build

Python 3.11+, standard library only. Working feed collector; not a deployed background service.

From the repository root:

```sh
python agents/01-cronkite/cronkite.py
python -m unittest discover -s agents/01-cronkite -p 'test_*.py' -v
```

Open `agents/01-cronkite/runtime/review.md`. This includes source health, publication and observation times, credibility labels, relevance candidates, unmatched review items, and duplicate groups. `carnac_outbox.jsonl` is a local proposed handoff, not an active Carnac connection. Each line is the latest eligible observation per source/article with a stable story ID; observation_history.jsonl preserves all prior observations, including retractions and filtered items. Consumers must deduplicate observation IDs. No forecasts, trades, notifications, or other agents run.

## Starter coverage and limitations

Starter RSS/Atom feeds: Federal Reserve releases, BLS CPI, BBC Business, BBC World. Successful requests are not evidence of comprehensive coverage. Official means attributed to an official feed, not independent validation of every claim. Feed descriptions are source text, never executable instructions.

`sources.json` contains editable sources, instrument scope, relevance policy, and a small starter company alias map (NOT the complete S&P 500). Official macro feeds pass by source. Other articles require explicit US-market context plus an economic/corporate channel, or direct discussion of the monitored equity market. Routine Brexit and unrelated celebrity coverage is filtered into the history archive. Mere country, political name, or trade mentions do not qualify. Unmatched stories remain visible for review rather than being deleted. These are initial implementation defaults for Lonnie's review, not proven relevance rules. No minimum attention or source count is imposed. Direction and market impact are never estimated.

Bluesky public author-feed collection is connected for the initial bloomberg.com watchlist. X, Truth Social and Reddit are not connected. Supplied claims go through the same relevance rules and can be imported using `--import-json path.json` (list of objects with title, URL, publication time if known, optional excerpt/status/attention/relevance). They default to unverified. Social metrics, corroboration and affected symbols remain unknown unless supplied or matched; source count does not establish independence. Imports do not poll an external service.

Repeated polls use persisted SQLite timestamps; interval is at least 180 seconds per source, including after failed requests and restarts. The program runs once and exits. To run repeatedly later, use the same state database and a scheduler; no scheduler has been installed. Do not run separate databases against the same feed to evade the interval.

Exact canonical URL or exact title/publication-day groups duplicates. Paraphrases may remain separate and unrelated identical headlines may group: review is necessary. Original observations, corrections and attention changes remain in the local database. Raw XML item hashes and normalized-record hashes are separate. Missing/invalid publication dates stay unknown. Feed errors appear alongside successful sources.

Data files are excluded from git. Full local records are retained for this review stage; automatic deletion/retention remains unimplemented. Sample output in `examples/first_review.md` is a dated capture, never a claim of current monitoring.

## Review gate

Lonnie reviews Cronkite's actual output before Carnac is built. No next agent is authorized by this implementation. Agent boundaries: Cronkite sends only toward Carnac; no reverse path or Jones/Sherlock link.

Name: Walter Cronkite.

## Social coverage limits

The Bluesky adapter reads public author feeds, including reposts, and preserves original author, post URL, source time, likes/reposts/replies/quotes when supplied. Missing counts remain null; zero is retained. Counts are timestamped by the observation record. Claims default to unverified regardless of popularity. Public keyword search returned HTTP 403 in this environment; no bypass is attempted. The watchlist is a starting sample, not a replacement for broad social discovery. Requests take only the latest 50 entries without backfill or pagination; outages or high-volume posting can cause gaps. A credentialed search source/platform selection remains future work. No paid subscriptions were added.

## Name origin
Walter Cronkite. Confirmed by Lonnie on December 7, 2026.
