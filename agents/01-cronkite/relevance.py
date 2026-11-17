"""Explainable event-to-market screening; topics identify pathways, not direction."""
import re

def hits(text, terms):
    return [t for t in terms if re.search(r'(?<!\\w)' + re.escape(t.casefold()) + r'(?!\\w)', text.casefold())]

def assess(text, source, config):
    policy = config['relevance_policy']
    companies = [s for s, aliases in config['symbol_aliases'].items() if hits(text, aliases)]
    us = hits(text, policy['us_context'])
    mechanisms = hits(text, policy['mechanisms'])
    exclusions = hits(text, policy['excluded_topics'])
    market = hits(text, ['S&P 500', '$SPY', 'SPY ETF', 'US stocks', 'U.S. stocks', 'Wall Street'])
    corporate = hits(text, policy['corporate_events'])
    classes = {
        name: hits(text, rule['terms'])
        for name, rule in policy.get('trigger_classes', {}).items()
    }
    matched_classes = [name for name, matched in classes.items() if matched]
    bridge = bool((companies or us or market) and (mechanisms or corporate or matched_classes))

    if exclusions and not bridge:
        return 'filtered', 'Excluded topic without a specific US-market pathway: ' + ', '.join(exclusions), companies
    if source.get('always_relevant'):
        return 'candidate', source['relevance'], companies
    if market:
        return 'candidate', 'Explicit discussion of the monitored US equity market: ' + ', '.join(market), companies
    if bridge:
        pathways = [policy['trigger_classes'][name]['pathway'] for name in matched_classes]
        evidence = companies + us + mechanisms + corporate
        reason = 'Potential market pathway: ' + '; '.join(pathways or mechanisms + corporate)
        if evidence:
            reason += '; evidence: ' + ', '.join(evidence)
        return 'candidate', reason, companies

    # Macro releases, central-bank/rate news, energy shocks and crypto stress can
    # move the whole market without a company or the words "US stocks".
    systemic = {'inflation_economic_data', 'fed_interest_rates', 'energy_commodities', 'crypto_risk'}
    systemic_matches = [name for name in matched_classes if name in systemic]
    if systemic_matches:
        pathways = [policy['trigger_classes'][name]['pathway'] for name in systemic_matches]
        return 'candidate', 'Systemic market pathway: ' + '; '.join(pathways), companies

    if matched_classes:
        pathways = [policy['trigger_classes'][name]['pathway'] for name in matched_classes]
        return 'needs relevance review', 'Event detected but market scope is uncertain: ' + '; '.join(pathways), companies
    return 'needs relevance review', 'No known event-to-market pathway detected; do not forward automatically', companies
