# Social collection — first review stage

Implemented: read-only Bluesky public author-feed adapter, initially bloomberg.com (including reposts). Actual ten-entry sample produced three relevance candidates; see examples/social_review.md. Future calls request at most 50 recent entries. This is a sample watchlist, not comprehensive rumor discovery. No pagination/backfill, platform-wide search, or unattended deployment is claimed.

Original author, post URI/URL, publication and observation times, repost attribution, linked article and engagement counts are preserved. All social claims default to unverified. Popularity never establishes truth; zero-attention and single-source claims remain eligible when relevant. Missing counts stay unknown. New counts/corrections create new observations; unchanged snapshots are deduplicated.

Routine Brexit and unrelated celebrity coverage is archived unless a specific US-market channel is detected. Other uncertain relevance remains reviewable. No Cronkite forecasts, Jones links or Sherlock handoffs. Only a local proposed Carnac outbox is written. Prior observations remain in observation_history.jsonl; outbox uses latest eligibility so filtered corrections do not leave older candidates active.

Bluesky public search returned 403 during the access check. The public author-feed endpoint succeeded; it is a different supported read operation, not a search bypass. X, Truth Social, Reddit and broad keyword discovery remain unconnected. Additional feeds/accounts require deliberate source selection; authenticated or paid services require separate setup.
