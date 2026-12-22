import json
import sqlite3
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

from cronkite import Collector,continuous_config,continuous_pass,next_pause

BASE=Path(__file__).parent
SOURCE={'id':'fixture','name':'Fixture','url':'https://example.invalid/feed',
        'status':'reported','interval_seconds':180}
INVENTORY={'markets':[{'instrument':'ABCD','category':'US_STOCK','news_aliases':['Example Biotech']}]}


class ContinuousTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'news.sqlite'
        self.base=json.loads((BASE/'sources.json').read_text())
        self.base['sources']=[SOURCE]
        self.c=Collector(self.path,self.base)

    def tearDown(self):
        self.c.db.close()

    def feed(self):
        stamp=datetime.now(timezone.utc).isoformat()
        return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                '<title>Example Biotech FDA approval</title>'
                '<link href="https://example.invalid/a"/>'
                '<published>'+stamp+'</published></entry></feed>').encode()

    def test_verified_inventory_direct_ben_and_no_duplicate_requests(self):
        requests=[]
        raw=self.feed()
        fetch=lambda url: requests.append(url) or raw
        emitted=[]
        self.assertEqual(len(continuous_pass(self.c,self.base,inventory=INVENTORY,
                                             fetch=fetch,emit=emitted.append)),1)
        item=json.loads(self.c.db.execute('SELECT payload FROM observations').fetchone()[0])
        self.assertEqual(item['destination'],'Ben')
        self.assertEqual(item['affected_symbols'],['ABCD'])
        self.assertIn('ABCD',item['scope'])
        self.assertNotIn('ABCD',self.base['symbol_aliases'])
        self.assertEqual(continuous_pass(self.c,self.base,inventory=INVENTORY,fetch=fetch),[])
        self.c.db.close()
        self.c=Collector(self.path,self.base)
        self.assertEqual(continuous_pass(self.c,self.base,inventory=INVENTORY,fetch=fetch),[])
        self.assertEqual(len(requests),1)
        self.assertEqual(len(emitted),1)
        self.assertEqual(self.c.db.execute('SELECT state FROM poll_history').fetchall(),[('ok',)])
        self.assertFalse((Path(self.tmp.name)/'carnac_outbox.jsonl').exists())

    def test_new_alias_preserves_new_observation_without_backdating(self):
        item=dict(title='Example Biotech FDA approval',url='https://example.invalid/a',
                  published_at=datetime.now(timezone.utc).isoformat())
        self.assertTrue(self.c.ingest(SOURCE,item))
        self.c.config=continuous_config(self.base,INVENTORY)
        self.assertTrue(self.c.ingest(SOURCE,item))
        self.assertFalse(self.c.ingest(SOURCE,item))
        rows=self.c.db.execute('SELECT story,observed_at,payload FROM observations ORDER BY id').fetchall()
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0][0],rows[1][0])
        self.assertLessEqual(rows[0][1],rows[1][1])
        self.assertEqual(json.loads(rows[1][2])['affected_symbols'],['ABCD'])

    def test_failure_and_crash_gap_are_visible_without_stopping_other_feeds(self):
        second=dict(SOURCE,id='second',url='https://example.invalid/second')
        self.base['sources']=[SOURCE,second]
        def fetch(url):
            if url==SOURCE['url']:
                raise OSError('offline')
            return self.feed()
        emitted=[]
        rows=continuous_pass(self.c,self.base,fetch=fetch,emit=emitted.append)
        self.assertEqual([r['state'] for r in rows],['error','ok'])
        self.assertEqual([r['state'] for r in emitted],['error','ok'])
        self.assertEqual(self.c.db.execute('SELECT state FROM poll_history ORDER BY attempted').fetchall(),
                         [('error',),('ok',)])
        self.assertTrue(self.c.reserve(dict(SOURCE,id='crash')))
        self.c.db.close()
        self.c=Collector(self.path,self.base)
        self.assertEqual(self.c.db.execute("SELECT state,finished FROM poll_history WHERE source='crash'").fetchone(),
                         ('in progress',None))

    def test_alias_does_not_match_longer_ticker_or_company_name(self):
        from relevance import assess
        config=continuous_config(self.base,INVENTORY)
        for title in ('$ABCDE FDA approval','Example Biotechnology FDA approval'):
            self.assertNotIn('ABCD',assess(title,SOURCE,config)[2])
        self.assertIn('ABCD',assess('$ABCD FDA approval',SOURCE,config)[2])

    def test_inventory_validation_and_wait(self):
        for inventory in ({'markets':[]},{'markets':[{'instrument':'ABCD','category':'OPTION'}]},
                          {'markets':INVENTORY['markets']*2}):
            with self.assertRaises(ValueError):
                continuous_config(self.base,inventory)
        self.assertEqual(next_pause(self.c,now=1000),1)
        self.assertTrue(self.c.reserve(SOURCE,1000))
        self.assertEqual(next_pause(self.c,now=1000),30)
        self.assertEqual(next_pause(self.c,now=1175),5)

    def test_poll_history_retention_keeps_observations(self):
        self.c.reserve(SOURCE,datetime(2026,5,1,tzinfo=timezone.utc).timestamp())
        self.c.ingest(SOURCE,dict(title='US CPI report',url='https://example.invalid/a',
                                  published_at=datetime.now(timezone.utc).isoformat()))
        self.c.prune_poll_history(datetime(2026,12,21,tzinfo=timezone.utc))
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM poll_history').fetchone()[0],0)
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM observations').fetchone()[0],1)


if __name__=='__main__':
    unittest.main()
