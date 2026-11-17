"""Mr. Jones: read-only intraday market measurements."""
import argparse
import json
import math
import statistics
from datetime import datetime
from pathlib import Path

from boaz_candidates import measure as measure_boaz_candidates

BASE = Path(__file__).resolve().parent
TIMEFRAMES = (1, 3, 5)

def parse_time(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))

def validate_candles(candles):
    last = None
    for candle in candles:
        required = {'timestamp', 'open', 'high', 'low', 'close', 'volume'}
        if not required.issubset(candle):
            raise ValueError('Candle is missing required OHLCV fields')
        now = parse_time(candle['timestamp'])
        if last is not None and now <= last:
            raise ValueError('Candles must be strictly chronological')
        if candle['low'] > min(candle['open'], candle['close']) or candle['high'] < max(candle['open'], candle['close']):
            raise ValueError('Invalid OHLC range')
        if candle['volume'] < 0:
            raise ValueError('Volume cannot be negative')
        last = now

def resample(candles, minutes):
    if minutes == 1:
        return [dict(c) for c in candles]
    groups = []
    current_key = None
    group = []
    for candle in candles:
        dt = parse_time(candle['timestamp'])
        minute_of_day = dt.hour * 60 + dt.minute
        key = (dt.date().isoformat(), minute_of_day // minutes)
        if current_key is not None and key != current_key:
            groups.append(group)
            group = []
        current_key = key
        group.append(candle)
    if group:
        groups.append(group)
    result = []
    for rows in groups:
        if minutes > 1 and len(rows) < minutes:
            continue  # BOAZ lesson: never evaluate an unfinished larger-timeframe bar
        result.append({
            'timestamp': rows[0]['timestamp'],
            'open': rows[0]['open'],
            'high': max(r['high'] for r in rows),
            'low': min(r['low'] for r in rows),
            'close': rows[-1]['close'],
            'volume': sum(r['volume'] for r in rows)
        })
    return result

def trend(closes):
    if len(closes) < 2:
        return 'insufficient'
    window = closes[-5:]
    xbar = (len(window) - 1) / 2
    ybar = sum(window) / len(window)
    denominator = sum((i - xbar) ** 2 for i in range(len(window)))
    slope = sum((i - xbar) * (value - ybar) for i, value in enumerate(window)) / denominator if denominator else 0
    threshold = abs(ybar) * 0.0002
    return 'up' if slope > threshold else ('down' if slope < -threshold else 'flat')

def analyze_timeframe(candles, minutes):
    bars = resample(candles, minutes)
    closes = [float(c['close']) for c in bars]
    volumes = [float(c['volume']) for c in bars]
    typical = [(float(c['high']) + float(c['low']) + float(c['close'])) / 3 for c in bars]
    total_volume = sum(volumes)
    vwap = sum(price * volume for price, volume in zip(typical, volumes)) / total_volume if total_volume else None

    band_window = closes[-20:]
    middle = sum(band_window) / len(band_window) if band_window else None
    deviation = statistics.pstdev(band_window) if len(band_window) >= 2 else 0
    upper = middle + 2 * deviation if middle is not None else None
    lower = middle - 2 * deviation if middle is not None else None
    bandwidth = ((upper - lower) / middle) if middle else None
    last_close = closes[-1]
    band_position = ('above-upper' if last_close > upper else
                     'below-lower' if last_close < lower else
                     'upper-half' if last_close >= middle else 'lower-half') if middle is not None else 'unknown'

    prior = bars[-21:-1] if len(bars) > 1 else []
    support = min((float(c['low']) for c in prior), default=None)
    resistance = max((float(c['high']) for c in prior), default=None)
    level_behavior = 'inside-range'
    if resistance is not None and last_close > resistance:
        level_behavior = 'breakout-above'
    elif support is not None and last_close < support:
        level_behavior = 'breakdown-below'

    comparison = volumes[-21:-1]
    average_volume = sum(comparison) / len(comparison) if comparison else None
    relative_volume = volumes[-1] / average_volume if average_volume else None

    boaz_candidates = measure_boaz_candidates(bars, vwap)

    return {
        'timeframe_minutes': minutes,
        'bars': len(bars),
        'last_timestamp': bars[-1]['timestamp'],
        'last_close': last_close,
        'trend': trend(closes),
        'vwap': round(vwap, 6) if vwap is not None else None,
        'position_vs_vwap': 'above' if vwap is not None and last_close > vwap else ('below' if vwap is not None and last_close < vwap else 'at-or-unknown'),
        'relative_volume': round(relative_volume, 4) if relative_volume is not None else None,
        'boaz_candidates': boaz_candidates,
        'support': support,
        'resistance': resistance,
        'level_behavior': level_behavior,
        'bollinger': {
            'periods': min(20, len(band_window)),
            'standard_deviations': 2,
            'middle': round(middle, 6) if middle is not None else None,
            'upper': round(upper, 6) if upper is not None else None,
            'lower': round(lower, 6) if lower is not None else None,
            'bandwidth': round(bandwidth, 6) if bandwidth is not None else None,
            'position': band_position,
            'note': 'Band position is an observation, not a buy or sell signal.'
        }
    }

def analyze(payload):
    candles = payload['candles']
    validate_candles(candles)
    if not candles:
        raise ValueError('At least one candle is required')
    views = [analyze_timeframe(candles, minutes) for minutes in TIMEFRAMES]
    trends = {view['trend'] for view in views if view['trend'] != 'insufficient'}
    agreement = next(iter(trends)) if len(trends) == 1 else ('mixed' if trends else 'insufficient')
    return {
        'agent': 'Mr. Jones',
        'mode': 'read-only observation',
        'symbol': payload['symbol'].upper(),
        'market_status': payload.get('market_status', 'unknown'),
        'source': payload.get('source', 'supplied candles'),
        'source_delay_seconds': payload.get('source_delay_seconds'),
        'implied_volatility': payload.get('implied_volatility'),
        'timeframe_agreement': agreement,
        'timeframes': views,
        'warnings': payload.get('warnings', []),
        'boundaries': [
            'No prediction from price movement alone.',
            'No buy, sell, hold or order instruction.',
            'No direct Cronkite or Carnac communication.'
        ]
    }

def render(report):
    lines = [f"# Mr. Jones — {report['symbol']}", '',
             f"- Mode: {report['mode']}",
             f"- Market status: {report['market_status']}",
             f"- Source: {report['source']} | delay: {report['source_delay_seconds']}",
             f"- Implied volatility: {report['implied_volatility'] if report['implied_volatility'] is not None else 'not supplied'}",
             f"- One/three/five-minute trend agreement: {report['timeframe_agreement']}", '']
    for view in report['timeframes']:
        b = view['bollinger']
        lines += [f"## {view['timeframe_minutes']}-minute candles", '',
                  f"- Close: {view['last_close']} | trend: {view['trend']}",
                  f"- VWAP: {view['vwap']} | price: {view['position_vs_vwap']}",
                  f"- Relative volume: {view['relative_volume']}",
                  f"- Support: {view['support']} | resistance: {view['resistance']} | behavior: {view['level_behavior']}",
                  f"- Bollinger: lower {b['lower']} | middle {b['middle']} | upper {b['upper']}",
                  f"- Band position: {b['position']} | bandwidth: {b['bandwidth']}",
                  f"- {b['note']}", '']
    if report['warnings']:
        lines += ['## Warnings', ''] + [f"- {warning}" for warning in report['warnings']] + ['']
    lines += ['## Boundaries', ''] + [f"- {item}" for item in report['boundaries']]
    return '\n'.join(lines)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=BASE / 'runtime')
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding='utf-8'))
    report = analyze(payload)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'jones_report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    (args.output / 'review.md').write_text(render(report), encoding='utf-8')
    print(f"Mr. Jones report: {args.output / 'review.md'}")

if __name__ == '__main__':
    main()
