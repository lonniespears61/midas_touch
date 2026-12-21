from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from midas_core.probability_replay import replay_probability

T = datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc)


def session(ordinal, prices, missing=()):
    start = T + timedelta(days=ordinal)
    return dict(ordinal=ordinal, start=start.isoformat(), end=(start+timedelta(minutes=len(prices))).isoformat(),
                closes=[dict(end=(start+timedelta(minutes=i)).isoformat(),
                             available=(start+timedelta(minutes=i)).isoformat(), price=p)
                        for i,p in enumerate(prices,1) if i not in missing])


def payload(sessions, horizon=1):
    return dict(provenance='synthetic', market=dict(instrument='SPY', feed='test', price_basis='close', session_kind='regular'),
                horizon_minutes=horizon, candidates=[dict(lookback=0,window_sessions=1),dict(lookback=1,window_sessions=2)], sessions=sessions)


class ReplayTests(unittest.TestCase):
    def test_freeze_score_then_learn_and_match(self):
        evidence=[]
        r=replay_probability(payload([session(0,[100,101,102,103,104,105])]), evidence=evidence.append)
        rows=list(r['candidates'].values())
        for row in rows:
            self.assertEqual((row['issued'],row['abstained'],row['scored'],row['matched']), (4,1,3,3))
            self.assertEqual(row['matched_brier'],0)
        first=next(x for x in evidence if x['event']=='forecast')
        self.assertIsNone(first['probabilities'])
        score=next(x for x in evidence if x['event']=='outcome' and x['forecast_id']==first['forecast_id'])
        self.assertEqual(score['status'],'abstained')
        self.assertFalse(r['rule_changes_applied'])

    def test_future_change_cannot_change_prior_forecast(self):
        p=payload([session(0,[100,101,102,103,104,105])]); q=deepcopy(p)
        q['sessions'][0]['closes'][-1]['price']=10
        a,b=[],[]
        replay_probability(p,evidence=a.append); replay_probability(q,evidence=b.append)
        self.assertEqual([r for r in a if r['event']=='forecast'], [r for r in b if r['event']=='forecast'])
        self.assertNotEqual(a[-1]['observed_return_bp'],b[-1]['observed_return_bp'])

    def test_gap_invalidates_and_session_resets(self):
        p=payload([session(0,[100,101,102,103,104,105,106],missing=(4,)),session(1,[110,111,112,113,114])],3)
        r=replay_probability(p)
        for row in r['candidates'].values():
            self.assertGreater(row['invalidated'],0)
            self.assertEqual(row['issued'],row['invalidated']+row['scored']+row['abstained'])
        self.assertTrue(all(x['warmup'] for x in r['sessions'][1]['candidates'].values()))

    def test_windows_expire_and_separate_patterns(self):
        p=payload([session(0,[100,101,102,103,104,105]),session(1,[110,111,112,113,114,115])]); e=[]
        replay_probability(p,evidence=e.append)
        first=[r for r in e if r['event']=='forecast' and r['reference_at']==(T+timedelta(days=1,minutes=2)).isoformat()]
        self.assertEqual([f['n'] for f in first],[0,4])

    def test_invalid_times_and_duplicate_candidate(self):
        p=payload([session(0,[100,101,102,103])]); p['sessions'][0]['closes'][1]['available']=(T+timedelta(minutes=3)).isoformat()
        with self.assertRaises(ValueError): replay_probability(p)
        p=payload([session(0,[100,101,102,103])]); p['candidates'].append(p['candidates'][0])
        with self.assertRaises(ValueError): replay_probability(p)
        p=payload([session(0,[100,101,102]),session(0,[100,101,102])])
        with self.assertRaises(ValueError): replay_probability(p)

    def test_sparse_pattern_is_abstention_not_false_win(self):
        p=payload([session(0,[100,101,102,101,102,101,102])]); r=replay_probability(p)
        a,b=r['candidates'].values()
        self.assertGreater(b['abstained'],a['abstained'])
        self.assertEqual(a['matched'],b['matched'])
        self.assertLess(a['matched'],a['scored'])


    def test_ben_offline_cli_and_evidence(self):
        script=Path(__file__).resolve().parents[1]/"agents"/"12-ben"/"ben.py"
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            source=root/"input.json"
            source.write_text(json.dumps(payload([session(0,[100,101,102,103,104,105])])),encoding="utf-8")
            output=root/"review"
            command=[sys.executable,str(script),"--probability-input",str(source),"--output",str(output)]
            subprocess.run(command,check=True,capture_output=True,text=True)
            report=json.loads((output/"probability_review.json").read_text())
            rows=[json.loads(line) for line in (output/"probability_evidence.jsonl").read_text().splitlines()]
            self.assertEqual(report["status"],"exploratory")
            self.assertEqual(rows[-1],{"event":"complete"})
            self.assertEqual(subprocess.run(command,capture_output=True).returncode,1)


if __name__ == '__main__': unittest.main()
