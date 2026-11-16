"""Explainable first-pass screening; keywords are clues, not proof of impact."""
import re

def hits(text, terms):
    return [t for t in terms if re.search(r'(?<!\w)' + re.escape(t.casefold()) + r'(?!\w)', text.casefold())]

def assess(text, source, config):
    policy = config['relevance_policy']
    companies = [s for s, aliases in config['symbol_aliases'].items() if hits(text, aliases)]
    us = hits(text, policy['us_context'])
    mechanisms = hits(text, policy['mechanisms'])
    exclusions = hits(text, policy['excluded_topics'])
    market = hits(text, ['S&P 500', '$SPY', 'SPY ETF', 'US stocks', 'U.S. stocks'])
    corporate = hits(text, policy['corporate_events'])
    bridge = bool((companies or us or market) and (mechanisms or corporate))
    if exclusions and not bridge:
        return 'filtered', 'Excluded topic without a specific US-market transmission channel: ' + ', '.join(exclusions), companies
    if source.get('always_relevant'):
        return 'candidate', source['relevance'], companies
    if bridge:
        return 'candidate', 'Potential US-market channel: ' + ', '.join(mechanisms + corporate) + '; context: ' + ', '.join(companies + us + market), companies
    if market:
        return 'candidate', 'Explicit discussion of the monitored US equity market: ' + ', '.join(market), companies
    return 'needs relevance review', 'No explicit US-market channel detected; do not forward automatically', companies
