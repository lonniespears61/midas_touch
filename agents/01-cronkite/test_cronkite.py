import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cronkite import Collector, parse_feed, assess_freshness

SOURCE = {'id': 's', 'name': 'Test', 'status': 'reported', 'url': 'https://example.com/feed', 'relevance': 'Test relevance'}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'state.db'
        self.published = datetime.now(timezone.utc).isoformat()
        import json
        self.config = json.loads((Path(__file__).parent / 'sources.json').read_text())
        self.config['sources'] = [SOURCE]
        self.c = Collector(self.path, self.config)
    def tearDown(self):
        self.c.db.close()
        self.tmp.cleanup()
    def item(self, **changes):
        return dict({'title': 'US inflation report', 'url': 'https://example.com/a', 'published_at': self.published}, **changes)
    def test_poll_limit_survives_restart(self):
        self.assertTrue(self.c.reserve(SOURCE, 1000))
        self.c.db.close()
        self.c = Collector(self.path, self.config)
        self.assertFalse(self.c.reserve(SOURCE, 1179))
        self.assertTrue(self.c.reserve(SOURCE, 1180))
    def test_minimum_interval(self):
        source = dict(SOURCE, interval_seconds=1)
        self.assertTrue(self.c.reserve(source, 1000))
        self.assertFalse(self.c.reserve(source, 1002))
    def test_single_rumor_and_zero_attention_retained(self):
        self.assertTrue(self.c.ingest(SOURCE, self.item(status='unverified', attention={'views': 0})))
    def test_duplicate_and_tracking_url(self):
        self.assertTrue(self.c.ingest(SOURCE, self.item()))
        self.assertFalse(self.c.ingest(SOURCE, self.item(url='https://example.com/a?utm_source=x')))
    def test_elapsed_time_does_not_create_observation(self):
        from unittest.mock import patch
        now = datetime.now(timezone.utc)
        for minutes in (0, 3, 6, 9):
            with patch('cronkite.assess_freshness', side_effect=lambda *a, **kw:
                       assess_freshness(*a, now=now + timedelta(minutes=minutes), **kw)):
                self.assertEqual(self.c.ingest(SOURCE, self.item()), minutes == 0)
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        first = self.c.db.execute('SELECT observed_at FROM observations').fetchone()
        self.c.db.close()
        self.c = Collector(self.path, self.config)
        self.assertFalse(self.c.ingest(SOURCE, self.item()))
        self.assertEqual(self.c.db.execute('SELECT observed_at FROM observations').fetchone(), first)

    def test_timestamp_only_update_does_not_refresh(self):
        self.assertTrue(self.c.ingest(SOURCE, self.item()))
        self.assertFalse(self.c.ingest(SOURCE, self.item(
            source_updated_at=(datetime.now(timezone.utc)+timedelta(minutes=3)).isoformat())))
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM observations').fetchone()[0], 1)

    def test_future_source_clock_cannot_enter_outbox(self):
        self.c.ingest(SOURCE, self.item(source_updated_at=(
            datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
        self.c.export(self.tmp.name)
        self.assertEqual((Path(self.tmp.name)/'carnac_outbox.jsonl').read_text(), '')

    def test_attention_does_not_renew_old_story_but_correction_can(self):
        import json
        old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        self.c.ingest(SOURCE, self.item(published_at=old, attention={'likes': 1}))
        self.c.ingest(SOURCE, self.item(published_at=old, attention={'likes': 2},
                                        source_updated_at=self.published))
        self.c.export(self.tmp.name)
        path = Path(self.tmp.name)/'carnac_outbox.jsonl'
        self.assertEqual(path.read_text(), '')
        self.c.ingest(SOURCE, self.item(published_at=old, source_updated_at=self.published,
                                        title='Correction to US inflation report'))
        self.c.export(self.tmp.name)
        row = json.loads(path.read_text())
        self.assertEqual(row['observation_id'], 3)
        self.assertEqual(row['published_at'], old)
        self.assertEqual(row['effective_updated_at'], self.published)
        self.assertEqual(self.c.db.execute('SELECT count(DISTINCT story) FROM observations').fetchone(), (1,))

    def test_legacy_duplicate_outbox_preserves_first_observation(self):
        import json
        self.c.ingest(SOURCE, self.item())
        row = self.c.db.execute('SELECT story,source,identity,fingerprint,observed_at,payload FROM observations').fetchone()
        with self.c.db:
            self.c.db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                              (*row[:3], 'legacy-duplicate', datetime.now(timezone.utc).isoformat(), row[5]))
        self.c.export(self.tmp.name)
        outbox = json.loads((Path(self.tmp.name)/'carnac_outbox.jsonl').read_text())
        self.assertEqual(outbox['observed_at'], row[4])
        self.assertEqual(len((Path(self.tmp.name)/'observation_history.jsonl').read_text().splitlines()), 2)

    def test_concurrent_duplicate_ingestion(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(2)
        def ingest():
            collector = Collector(self.path, self.config)
            try:
                barrier.wait(timeout=10)
                return collector.ingest(SOURCE, self.item())
            finally:
                collector.db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: ingest(), range(2)))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM observations').fetchone()[0], 1)

    def test_export_expires_without_new_poll(self):
        from unittest.mock import patch
        self.c.ingest(SOURCE, self.item())
        self.c.export(self.tmp.name)
        outbox = Path(self.tmp.name) / 'carnac_outbox.jsonl'
        self.assertTrue(outbox.read_text())
        future = datetime.now(timezone.utc) + timedelta(days=2)
        with patch('cronkite.assess_freshness', side_effect=lambda *a, **kw:
                   assess_freshness(*a, now=future, **kw)):
            self.c.export(self.tmp.name)
        self.assertEqual(outbox.read_text(), '')
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM observations').fetchone()[0], 1)

    def test_correction_preserved_in_same_story(self):
        self.c.ingest(SOURCE, self.item(status='unverified'))
        self.c.ingest(SOURCE, self.item(status='debunked', title='Correction to claim'))
        rows = self.c.db.execute('SELECT story FROM observations').fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], rows[1])
    def test_attention_change_preserved(self):
        self.c.ingest(SOURCE, self.item(attention={'views': 1}))
        self.assertTrue(self.c.ingest(SOURCE, self.item(attention={'views': 50})))
    def test_syndication_grouped_sources_preserved(self):
        self.c.ingest(SOURCE, self.item())
        self.c.ingest(dict(SOURCE, id='second'), self.item(url='https://example.org/b'))
        self.assertEqual(self.c.db.execute('SELECT count(DISTINCT story),count(*) FROM observations').fetchone(), (1, 2))
    def test_error_visible_and_cooldown(self):
        def broken(url):
            raise OSError('offline')
        self.assertEqual(self.c.poll(SOURCE, broken)['state'], 'error')
        self.assertEqual(self.c.poll(SOURCE, broken)['state'], 'not due')
    def test_reversion_is_new_observation(self):
        self.c.ingest(SOURCE, self.item(status='unverified'))
        self.c.ingest(SOURCE, self.item(status='disputed'))
        self.assertTrue(self.c.ingest(SOURCE, self.item(status='unverified')))
    def test_unmatched_retained_outside_outbox(self):
        self.c.ingest(SOURCE, self.item(title='Local entertainment awards'))
        self.c.export(self.tmp.name)
        self.assertEqual((Path(self.tmp.name)/'carnac_outbox.jsonl').read_text(), '')
        self.assertIn('Local entertainment', (Path(self.tmp.name)/'review.md').read_text())
    def test_exclusion_and_exception(self):
        from relevance import assess
        cases = [
            ('Brexit food trade deal agreed', 'filtered'),
            ('Dolly Parton gets Grammy nomination', 'filtered'),
            ('Grammy celebrity discusses Trump and trade', 'filtered'),
            ('Brexit supply disruption hits US imports', 'candidate'),
            ('Celebrity lawsuit cuts Nvidia profit forecast', 'candidate'),
            ('Rumor: Federal Reserve plans rate cuts', 'candidate'),
            ('Trump visits Russia', 'needs relevance review')]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(assess(title, SOURCE, self.config)[0], expected)
    def test_event_to_market_pathways(self):
        from relevance import assess
        cases = [
            ('President Trump says the war may escalate', 'candidate'),
            ('Hot CPI report raises fears of faster rate hikes', 'candidate'),
            ('OPEC raises crude oil production', 'candidate'),
            ('Nvidia CEO resigns during national security investigation', 'candidate'),
            ('Democrats seek restrictions on AI data centers', 'candidate'),
            ('Bitcoin falls as crypto ETF outflows accelerate', 'candidate'),
            ('FDA rejected Summit lung cancer therapy', 'needs relevance review'),
            ('Local mayor opens a new playground', 'needs relevance review')]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(assess(title, SOURCE, self.config)[0], expected)

    def test_approved_freshness_windows(self):
        now = datetime(2026, 11, 17, 3, 0, tzinfo=timezone.utc)
        policy = self.config['relevance_policy']
        def at(hours):
            return (now - timedelta(hours=hours)).isoformat()
        cases = [
            ({'published_at': at(2.9), 'status': 'unverified', 'platform': 'Bluesky'}, SOURCE, True, 3),
            ({'published_at': at(3.1), 'status': 'unverified', 'platform': 'Bluesky'}, SOURCE, False, 3),
            ({'published_at': at(11.9), 'status': 'reported'}, SOURCE, True, 12),
            ({'published_at': at(12.1), 'status': 'reported'}, SOURCE, False, 12),
            ({'published_at': at(23.9), 'status': 'official'}, dict(SOURCE, status='official'), True, 24),
            ({'published_at': at(24.1), 'status': 'official'}, dict(SOURCE, status='official'), False, 24)]
        for item, source, expected, window in cases:
            with self.subTest(item=item):
                fresh, _, actual_window, _ = assess_freshness(item, source, policy, now=now)
                self.assertEqual(fresh, expected)
                self.assertEqual(actual_window, window)
        old_updated = {'published_at': at(48), 'source_updated_at': at(1), 'status': 'reported'}
        self.assertTrue(assess_freshness(old_updated, SOURCE, policy, now=now, allow_source_update=True)[0])
        self.assertFalse(assess_freshness(old_updated, SOURCE, policy, now=now, allow_source_update=False)[0])

    def test_social_parse(self):
        import json
        from social import parse_bluesky
        post = {'uri':'at://did:plc:test/app.bsky.feed.post/123', 'author':{'did':'did:plc:test','handle':'test.invalid'}, 'record':{'text':'Rumor: Federal Reserve rate cuts', 'createdAt':datetime.now(timezone.utc).isoformat()}, 'likeCount':0}
        item = parse_bluesky(json.dumps({'feed':[{'post':post}]}).encode())[0]
        self.assertEqual(item['attention']['likes'], 0)
        self.assertIsNone(item['attention']['reposts'])
        self.assertEqual(item['status'], 'unverified')
        self.assertTrue(self.c.ingest(SOURCE, item))
    def test_filtered_hidden_and_old_candidates_removed(self):
        import json
        self.c.ingest(SOURCE, self.item())
        self.c.ingest(SOURCE, self.item(title='Brexit food deal', excerpt=''))
        self.c.export(self.tmp.name)
        self.assertEqual((Path(self.tmp.name)/'carnac_outbox.jsonl').read_text(), '')
        self.assertNotIn('### Brexit', (Path(self.tmp.name)/'review.md').read_text())
        self.assertEqual(len((Path(self.tmp.name)/'observation_history.jsonl').read_text().splitlines()), 2)
    def test_atom_and_missing_date(self):
        raw = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>News</title><link href="https://example.com/a"/><summary>hello</summary></entry></feed>'
        item = parse_feed(raw)[0]
        self.assertIsNone(item['published_at'])
        self.assertEqual(item['url'], 'https://example.com/a')
    def test_rss_date(self):
        item = parse_feed(b'<rss><channel><item><title>News</title><link>https://example.com/a</link><pubDate>Mon, 16 Nov 2026 08:00:00 -0500</pubDate></item></channel></rss>')[0]
        self.assertEqual(item['published_at'], '2026-11-16T13:00:00+00:00')
    def test_unsafe_xml_and_url(self):
        with self.assertRaises(ValueError):
            parse_feed(b'<!DOCTYPE rss><rss/>')
        with self.assertRaises(ValueError):
            self.c.ingest(SOURCE, self.item(url='javascript:alert(1)'))
    def test_outbox_only_carnac(self):
        self.c.ingest(SOURCE, self.item())
        self.c.export(self.tmp.name)
        import json
        r = json.loads((Path(self.tmp.name)/'carnac_outbox.jsonl').read_text())
        self.assertEqual(r['destination'], 'Carnac')
        self.assertNotIn('predicted_direction', r)

if __name__ == '__main__':
    unittest.main()
