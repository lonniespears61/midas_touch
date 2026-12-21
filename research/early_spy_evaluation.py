"""Read the early SPY-only DBN batch; reproduce math-only chronological comparison.
Linux libzstd + NumPy + exchange_calendars. Never reads the reserved later archive.
"""
import ctypes as ct
import ctypes.util
import hashlib
import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

import exchange_calendars as xc
import numpy as np

from research.probability_baseline import HORIZONS, distribution, fit, observations

JOB = 'EQUS-20261126-FYGVDRBPGA'
START, END = '2025-10-29', '2026-03-18'
PATTERN = (5, 3, 0)


def sessions(directory, *, include_volume=False, include_ohlcv=False):
    if include_volume and include_ohlcv:
        raise ValueError("Select one output format")
    manifest = json.loads((directory / 'manifest.json').read_text())
    metadata_bytes = (directory / 'metadata.json').read_bytes()
    metadata = json.loads(metadata_bytes)
    assert manifest['job_id'] == metadata['job_id'] == JOB
    q = metadata['query']
    assert (q['dataset'], q['schema'], q['symbols'], q['encoding'], q['compression']) == ('EQUS.MINI', 'ohlcv-1m', ['SPY'], 'dbn', 'zstd')
    entries = {e['filename']: e for e in manifest['files']}
    assert len(entries) == len(manifest['files'])
    def verified(name):
        p = directory / name
        if not p.is_file():
            p = directory / (name + '.bin')
        b = p.read_bytes()
        e = entries[name]
        assert len(b) == e['size'] and 'sha256:' + hashlib.sha256(b).hexdigest() == e['hash'], name
        return b
    assert verified('metadata.json') == metadata_bytes
    schedule = xc.get_calendar('XNYS', start=START, end=END).schedule
    names = [f'equs-mini-{day:%Y%m%d}.ohlcv-1m.dbn.zst' for day in schedule.index]
    assert set(names) == {n for n in entries if n.endswith('.dbn.zst')} and len(names) == 96
    lib = ct.CDLL(ctypes.util.find_library('zstd'))
    lib.ZSTD_decompress.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
    lib.ZSTD_decompress.restype = ct.c_size_t
    lib.ZSTD_isError.argtypes = [ct.c_size_t]
    lib.ZSTD_isError.restype = ct.c_uint
    result = []
    for name, (day, hours) in zip(names, schedule.iterrows()):
        b = verified(name)
        buf = ct.create_string_buffer(1048576)
        n = lib.ZSTD_decompress(buf, len(buf), b, len(b))
        assert not lib.ZSTD_isError(n), name
        data = buf.raw[:n]
        assert data[:4] == b'DBN\x01'
        offset = 8 + struct.unpack_from('<I', data, 4)[0]
        assert 8 < offset <= len(data) and data[8:24].rstrip(b'\0') == b'EQUS.MINI' and b'SPY\0' in data[:offset]
        assert struct.unpack_from('<H', data, 24)[0] == 6
        rows = list(struct.iter_unpack('<BBHIQqqqqQ', data[offset:]))
        prices = {}
        utc_start = int(day.tz_localize('UTC').value)
        for length, typ, publisher, instrument, stamp, o, h, l, c, v in rows:
            assert (length, typ, publisher, instrument) == (14, 33, 95, 15144), name
            assert stamp % 60_000_000_000 == 0 and stamp not in prices
            assert utc_start <= stamp < utc_start + 86_400_000_000_000
            assert 0 < l <= min(o, c) <= max(o, c) <= h and v > 0
            prices[stamp] = (c, v, o, h, l)
        slots = range(int(hours['open'].value), int(hours['close'].value), 60_000_000_000)
        assert all(s in prices for s in slots), (name, len(slots), sum(s in prices for s in slots))
        closes = np.array([prices[s][0] / 1e9 for s in slots])
        if include_ohlcv:
            result.append((str(day.date()), np.array([[prices[s][i] / 1e9 for i in (2,3,4,0)] + [prices[s][1]] for s in slots])))
        elif include_volume:
            result.append((str(day.date()), closes, np.array([prices[s][1] for s in slots], dtype=np.int64)))
        else:
            result.append((str(day.date()), closes))
    return result


def compare(days, directory):
    train, test = days[:64], days[64:]
    assert len(train) == 64 and len(test) == 32
    model = fit(train)
    rows = []
    labels = ('up', 'down', 'unchanged')
    for h in HORIZONS:
        overall = distribution([v for _, c in train for _, v in observations(c, h)])
        base = np.array([overall['outcomes'][k]['probability'] for k in labels])
        errors = defaultdict(list)
        examples = defaultdict(list)
        for day, closes in test:
            for pattern, v in observations(closes, h):
                if pattern == PATTERN:
                    examples[day].append(v)
                d = model.get((h, pattern))
                if d is None:
                    errors['unseen'].append(1)
                    continue
                probs = np.array([d['outcomes'][k]['probability'] for k in labels])
                y = np.array([v > 0, v < 0, v == 0])
                errors['model_brier'].append(float(np.sum((probs-y)**2)))
                errors['base_brier'].append(float(np.sum((base-y)**2)))
                errors['model_magnitude_mae'].append(abs(d['mean_abs_bp'] - abs(v)))
                errors['base_magnitude_mae'].append(abs(overall['mean_abs_bp'] - abs(v)))
        matched = len(errors['model_brier'])
        example = distribution([v for vals in examples.values() for v in vals])
        example['sessions'] = len(examples)
        rows.append({'horizon': h, 'training': model.get((h, PATTERN)), 'evaluation': example,
                     'matched': matched, 'unseen': len(errors['unseen']),
                     **{k: float(np.mean(v)) for k,v in errors.items() if k != 'unseen' and v}})
    return {'job': JOB, 'manifest_sha256': hashlib.sha256((directory / 'manifest.json').read_bytes()).hexdigest(),
            'days': len(days), 'regular_minutes': sum(len(c) for _,c in days),
            'train_dates': [train[0][0], train[-1][0]], 'test_dates': [test[0][0], test[-1][0]],
            'train_days': len(train), 'test_days': len(test), 'pattern': PATTERN, 'rows': rows}


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    print(json.dumps(compare(sessions(directory), directory), indent=2))
