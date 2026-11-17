"""Carnac: transparent first-pass predictions from Cronkite candidates."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent

def contains(text, term):
    return term.casefold() in text.casefold()

def prediction_id(record, version):
    seed = f"{record.get('story_id')}|{record.get('content_hash')}|{version}"
    return hashlib.sha256(seed.encode()).hexdigest()[:20]

def predict(record, rules):
    text = (record.get('title', '') + ' ' + record.get('excerpt', '')).strip()
    fired = []
    for rule in rules['direction_rules']:
        matched = [term for term in rule['terms'] if contains(text, term)]
        required = rule.get('required_terms', [])
        if matched and all(contains(text, term) for term in required):
            fired.append({
                'rule_id': rule['id'], 'direction': rule['direction'],
                'matched_terms': matched, 'reason': rule['reason']
            })

    directions = sorted(set(rule['direction'] for rule in fired))
    systemic = [term for term in rules['systemic_terms'] if contains(text, term)]
    symbols = list(record.get('affected_symbols') or [])
    if systemic and 'SPY' not in symbols:
        symbols.append('SPY')

    if not fired:
        direction = 'unclear'
        decision = 'no-clear-prediction'
        explanation = 'No approved directional rule matched.'
    elif len(directions) > 1:
        direction = 'unclear'
        decision = 'no-clear-prediction'
        explanation = 'Approved rules conflict; Carnac does not break the tie.'
    elif not symbols:
        direction = 'unclear'
        decision = 'no-clear-prediction'
        explanation = 'Directional language matched, but no affected symbol or systemic SPY pathway was identified.'
    else:
        direction = directions[0]
        decision = 'prediction'
        explanation = '; '.join(rule['reason'] for rule in fired)

    official = record.get('status') == 'official'
    confidence = 35 + (15 if official else 0) + (10 if symbols else 0) + min(20, 10 * len(fired))
    if record.get('status') == 'unverified':
        confidence -= 10
    confidence = min(rules['review_confidence_cap'], max(0, confidence))
    if decision == 'no-clear-prediction':
        confidence = 0

    high = [term for term in rules['high_impact_terms'] if contains(text, term)]
    magnitude = 'unknown' if decision != 'prediction' else ('high' if high else ('medium' if systemic or symbols else 'low'))
    age = record.get('freshness_age_hours')
    horizon = 'unknown'
    if decision == 'prediction':
        horizon = 'minutes-to-hours' if age is not None and age <= 3 else 'same-session-to-3-sessions'

    invalidation = []
    if decision == 'prediction':
        invalidation = [
            'Credible correction, retraction or debunking changes the underlying fact.',
            'A newer development reverses the event pathway.',
            'The expected transmission channel fails to materialize within the stated horizon.'
        ]
        if record.get('status') == 'unverified':
            invalidation.insert(0, 'The claim is not confirmed by a credible independent or official source.')

    return {
        'prediction_id': prediction_id(record, rules['version']),
        'rules_version': rules['version'],
        'story_id': record.get('story_id'),
        'observation_id': record.get('observation_id'),
        'observation_ids': record.get('observation_ids', [record.get('observation_id')]),
        'input_record_count': record.get('record_count', 1),
        'title': record.get('title'),
        'source_name': record.get('source_name'),
        'source_status': record.get('status'),
        'symbols': sorted(set(symbols)),
        'decision': decision,
        'direction': direction,
        'magnitude': magnitude,
        'horizon': horizon,
        'confidence': confidence,
        'systemic_terms': systemic,
        'rules_fired': fired,
        'explanation': explanation,
        'invalidation_conditions': invalidation,
        'input_published_at': record.get('published_at'),
        'input_observed_at': record.get('observed_at')
    }

def run(input_path, output_dir, rules_path):
    rules = json.loads(Path(rules_path).read_text(encoding='utf-8'))
    records = [json.loads(line) for line in Path(input_path).read_text(encoding='utf-8').splitlines() if line.strip()]
    candidates = [record for record in records if record.get('destination') == 'Carnac']
    grouped = {}
    for record in candidates:
        key = record.get('story_id') or record.get('content_hash') or record.get('url')
        grouped.setdefault(key, []).append(record)
    consolidated = []
    for group in grouped.values():
        primary = max(group, key=lambda record: record.get('observed_at') or '')
        primary = dict(primary)
        primary['affected_symbols'] = sorted({
            symbol for record in group for symbol in (record.get('affected_symbols') or [])
        })
        primary['source_name'] = '; '.join(sorted({
            record.get('source_name', 'unknown') for record in group
        }))
        primary['observation_ids'] = sorted({
            record.get('observation_id') for record in group if record.get('observation_id') is not None
        })
        primary['record_count'] = len(group)
        consolidated.append(primary)
    predictions = [predict(record, rules) for record in consolidated]
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / 'predictions.jsonl').write_text(
        ''.join(json.dumps(p, ensure_ascii=False) + '\n' for p in predictions), encoding='utf-8')
    lines = ['# Carnac first review', '',
             'Predictions are hypotheses for evaluation, not trades. No market-price confirmation is used.', '',
             f"Inputs: {len(predictions)} | directional predictions: {sum(p['decision']=='prediction' for p in predictions)} | no-clear predictions: {sum(p['decision']!='prediction' for p in predictions)}", '']
    for p in predictions:
        lines += [f"## {p['title']}", '',
                  f"- Decision: {p['decision']}",
                  f"- Symbols: {', '.join(p['symbols']) or 'not determined'}",
                  f"- Direction: {p['direction']} | magnitude: {p['magnitude']} | horizon: {p['horizon']}",
                  f"- Confidence: {p['confidence']}",
                  f"- Source: {p['source_name']} — {p['source_status']}",
                  f"- Explanation: {p['explanation']}",
                  f"- Rules fired: {', '.join(r['rule_id'] for r in p['rules_fired']) or 'none'}"]
        for rule in p['rules_fired']:
            lines.append(f"  - {rule['rule_id']}: matched {', '.join(rule['matched_terms'])}")
        if p['invalidation_conditions']:
            lines.append('- Invalidation:')
            lines += [f"  - {condition}" for condition in p['invalidation_conditions']]
        lines.append('')
    (output_dir / 'review.md').write_text('\n'.join(lines), encoding='utf-8')
    return predictions

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=BASE / 'runtime')
    parser.add_argument('--rules', type=Path, default=BASE / 'rules.json')
    args = parser.parse_args()
    predictions = run(args.input, args.output, args.rules)
    print(f"{len(predictions)} Carnac results; review: {args.output / 'review.md'}")

if __name__ == '__main__':
    main()
