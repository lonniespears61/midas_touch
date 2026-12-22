"""Cronkite: standalone news collection and review. Python 3.11+, standard library."""
import argparse
import calendar
from copy import deepcopy
import hashlib
import html
import json
import re
import sqlite3
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from relevance import assess
from social import parse_bluesky

BASE = Path(__file__).resolve().parent
STATUSES = {'official', 'reported', 'unverified', 'independently corroborated', 'disputed', 'debunked'}

def utc():
    return datetime.now(timezone.utc).isoformat()

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def clean(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', value or ''))).strip()

def stamp(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            return None
    return dt.astimezone(timezone.utc).isoformat() if dt.tzinfo else None


def assess_freshness(item, source, policy, now=None, allow_source_update=True):
    """Return (fresh, age_hours, window_hours, reason). None means age is unknown."""
    windows = policy.get('freshness_hours', {'social': 3, 'breaking': 12, 'official': 24})
    if source.get('kind') == 'bluesky' or item.get('platform'):
        kind = 'social'
    elif item.get('status') == 'official' or source.get('status') == 'official':
        kind = 'official'
    else:
        kind = 'breaking'
    window = float(windows[kind])
    timestamps = [item.get('published_at')]
    if allow_source_update:
        timestamps.append(item.get('effective_updated_at', item.get('source_updated_at')))
    parsed = []
    for value in timestamps:
        if value:
            try:
                dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
                if dt.tzinfo is not None:
                    parsed.append(dt.astimezone(timezone.utc))
            except (ValueError, OverflowError):
                pass
    current = now or datetime.now(timezone.utc)
    observed = stamp(item.get('observed_at'))
    cutoff = min(current, datetime.fromisoformat(observed)) if observed else current
    if not parsed or max(parsed) > cutoff:
        return None, None, window, 'Missing trustworthy source time at observation'
    age = (current - max(parsed)).total_seconds() / 3600
    fresh = age <= window
    reason = f'{kind} mention is {age:.1f} hours old; limit is {window:g} hours'
    return fresh, age, window, reason

def canonical(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.netloc:
        raise ValueError('Article URL must be HTTP(S)')
    query = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith('utm_')]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path, urlencode(query), ''))

def parse_feed(raw):
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('DTD/entity declarations are not accepted')
    root = ET.fromstring(raw)
    local = lambda node: node.tag.split('}')[-1]
    if local(root) not in ('rss', 'feed', 'RDF'):
        raise ValueError('Response is not an RSS/Atom feed')
    result = []
    for node in root.iter():
        if local(node) not in ('item', 'entry'):
            continue
        values = {}
        for child in node:
            name = local(child)
            if name == 'link' and child.get('href') and child.get('rel', 'alternate') == 'alternate':
                values['url'] = child.get('href')
            elif name == 'link' and child.text:
                values['url'] = child.text.strip()
            else:
                values.setdefault(name, ''.join(child.itertext()))
        result.append({'title': clean(values.get('title')), 'url': values.get('url', ''),
                       'published_at': stamp(values.get('pubDate') or values.get('published') or values.get('date')),
                       'source_updated_at': stamp(values.get('updated')),
                       'raw_content_hash': hashlib.sha256(ET.tostring(node)).hexdigest(),
                       'excerpt': clean(values.get('description') or values.get('summary') or values.get('content'))[:1200]})
    return result

def observation_fingerprint(item):
    """Compare source facts, not elapsed time or derived routing decisions."""
    fields = ('url', 'title', 'excerpt', 'published_at',
              'status', 'corroboration_links', 'platform', 'attention')
    facts = {k: item.get(k) for k in fields}
    facts['corroboration_links'] = sorted(set(item.get('corroboration_links') or []))
    facts['linked_article'] = item.get('linked_article')
    return digest(json.dumps(facts, sort_keys=True,
                             ensure_ascii=False))


class Collector:
    def __init__(self, path, config):
        self.config = config
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS polls(source TEXT PRIMARY KEY, attempted REAL, result TEXT);
        CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, story TEXT, source TEXT,
          identity TEXT, fingerprint TEXT, observed_at TEXT, payload TEXT);
        CREATE INDEX IF NOT EXISTS obs_source_identity ON observations(source, identity, id);
        CREATE INDEX IF NOT EXISTS obs_identity ON observations(identity);
        CREATE TABLE IF NOT EXISTS poll_history(source TEXT NOT NULL,
          attempted REAL NOT NULL, finished REAL, state TEXT NOT NULL,
          result TEXT, PRIMARY KEY(source,attempted));
        CREATE INDEX IF NOT EXISTS poll_history_time ON poll_history(attempted);
        ''')

    def reserve(self, source, now=None):
        now = time.time() if now is None else now
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT attempted FROM polls WHERE source=?', (source['id'],)).fetchone()
            interval = max(180, int(source.get('interval_seconds', 180)))
            if row and now - row[0] < interval:
                return False
            self.db.execute('INSERT OR REPLACE INTO polls VALUES(?,?,?)', (source['id'], now, 'in progress'))
            self.db.execute('INSERT INTO poll_history(source,attempted,state) VALUES(?,?,?)',
                            (source['id'],now,'in progress'))
        return True

    def ingest(self, source, item):
        item = dict(item)
        item['url'] = canonical(item['url'])
        item['title'] = clean(item['title'])
        if not item['title']:
            raise ValueError('Missing title')
        item['published_at'] = stamp(item.get('published_at'))
        item['source_updated_at'] = stamp(item.get('source_updated_at'))
        item['status'] = item.get('status', source.get('status', 'unverified'))
        if item['status'] not in STATUSES:
            raise ValueError('Unknown credibility status')
        item['excerpt'] = clean(item.get('excerpt'))[:1200]
        item.setdefault('attention', None)
        item.setdefault('corroboration_links', [])
        item['scope'] = self.config['instruments']
        item.setdefault('affected_symbols', [])
        item['relevance_status'], item['relevance'], symbols = assess(item['title'] + ' ' + item['excerpt'], source, self.config)
        item['affected_symbols'] = sorted(set(item['affected_symbols']) | set(symbols))
        item['rules_version'] = self.config['relevance_policy']['version']
        fingerprint = observation_fingerprint(item)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            previous = self.db.execute(
                'SELECT payload FROM observations WHERE source=? AND identity=? ORDER BY id DESC LIMIT 1',
                (source['id'], item['url'])).fetchone()
            prior = json.loads(previous[0]) if previous else None
            if (prior and observation_fingerprint(prior) == fingerprint and
                    set(prior.get('affected_symbols',[])) == set(item['affected_symbols'])):
                return False
            # A newly verified alias can reveal an existing article's relevance.
            # Preserve the new actual observation time, not a backdated discovery.
            # Attention can change without the publisher revising the story.
            same_text = prior and all(prior.get(k) == item.get(k) for k in
                                      ('title', 'excerpt', 'linked_article', 'status'))
            item['effective_updated_at'] = (prior.get('effective_updated_at', prior.get('source_updated_at'))
                                            if same_text else item['source_updated_at'])
            observed = utc()
            fresh, age, window, freshness_reason = assess_freshness(
                dict(item, observed_at=observed), source, self.config['relevance_policy'])
            item['freshness_status'] = 'fresh' if fresh else ('expired' if fresh is False else 'unknown')
            item['freshness_age_hours'] = round(age, 2) if age is not None else None
            item['freshness_window_hours'] = window
            if item['relevance_status'] == 'candidate' and fresh is False:
                item['relevance_status'] = 'filtered'
                item['relevance'] = freshness_reason + '; archived, not forwarded. ' + item['relevance']
            elif item['relevance_status'] == 'candidate' and fresh is None:
                item['relevance_status'] = 'needs relevance review'
                item['relevance'] = freshness_reason + '; freshness must be verified. ' + item['relevance']
            eligible = item['relevance_status'] == 'candidate'
            item['source_name'] = source['name']
            item['source_url'] = source.get('url')
            destination=self.config.get('handoff_destination','Carnac')
            item['destination'] = destination if eligible else ('filtered archive' if item['relevance_status'] == 'filtered' else 'review queue')
            # Stable URL keeps corrections together. Exact same title/date can group syndication.
            old = self.db.execute('SELECT story FROM observations WHERE identity=? LIMIT 1', (item['url'],)).fetchone()
            key = (item['title'].casefold() + '|' + item['published_at'][:10]) if item['published_at'] else item['url']
            story = old[0] if old else digest(key)[:20]
            payload = json.dumps(item, sort_keys=True, ensure_ascii=False)
            cur = self.db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                (story, source['id'], item['url'], fingerprint, observed, payload))
        return bool(cur.rowcount)

    def poll(self, source, fetch=None):
        if not self.reserve(source):
            return {'source': source['name'], 'state': 'not due', 'new': 0}
        attempted=self.db.execute('SELECT attempted FROM polls WHERE source=?',(source['id'],)).fetchone()[0]
        try:
            if fetch is None:
                req = urllib.request.Request(source['url'], headers={
                    'User-Agent': 'Mozilla/5.0 (compatible; Midas-Cronkite/0.1; RSS reader)',
                    'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.1'
                })
                with urllib.request.urlopen(req, timeout=25) as response:
                    raw = response.read(2_000_001)
            else:
                raw = fetch(source['url'])
            if len(raw) > 2_000_000:
                raise ValueError('Feed exceeds 2 MB limit')
            count, invalid = 0, 0
            for item in (parse_bluesky(raw) if source.get('kind') == 'bluesky' else parse_feed(raw)):
                try:
                    count += self.ingest(source, item)
                except (ValueError, KeyError):
                    invalid += 1
            result = {'source': source['name'], 'state': 'ok' if not invalid else 'partial', 'new': count, 'invalid': invalid}
        except Exception as error:
            result = {'source': source['name'], 'state': 'error', 'new': 0, 'error': type(error).__name__}
        with self.db:
            encoded=json.dumps(result)
            self.db.execute('UPDATE polls SET result=? WHERE source=? AND attempted=?',
                            (encoded,source['id'],attempted))
            self.db.execute('UPDATE poll_history SET finished=?,state=?,result=? WHERE source=? AND attempted=?',
                            (time.time(),result['state'],encoded,source['id'],attempted))
        return result

    def prune_poll_history(self, now):
        """Bound added poll metadata; original news observations stay append-only."""
        if now.utcoffset() is None:
            raise ValueError('Expected aware retention clock')
        now=now.astimezone(timezone.utc)
        year,month=divmod(now.year*12+now.month-1-6,12)
        month+=1
        boundary=now.replace(year=year,month=month,
                             day=min(now.day,calendar.monthrange(year,month)[1]))
        with self.db:
            self.db.execute('DELETE FROM poll_history WHERE attempted<?',(boundary.timestamp(),))

    def export(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        records = []
        for row in self.db.execute('SELECT id,story,source,observed_at,fingerprint,payload FROM observations ORDER BY id'):
            records.append(dict(observation_id=row[0], story_id=row[1], source_id=row[2], observed_at=row[3], content_hash=row[4], **json.loads(row[5])))
        (directory / 'observation_history.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
        latest = {}
        for r in records:
            key = (r['source_id'], r['url'])
            previous = latest.get(key)
            if previous and observation_fingerprint(previous) == observation_fingerprint(r):
                continue
            latest[key] = r
        records = [dict(r) for r in latest.values()]
        sources = {source['id']: source for source in self.config['sources']}
        for r in records:
            source = sources.get(r['source_id'], {})
            fresh, age, window, reason = assess_freshness(
                r, source, self.config['relevance_policy'])
            r['freshness_status'] = 'fresh' if fresh else ('expired' if fresh is False else 'unknown')
            r['freshness_age_hours'] = round(age, 2) if age is not None else None
            r['freshness_window_hours'] = window
            if r['destination'] == 'Carnac' and fresh is not True:
                r['destination'] = 'filtered archive' if fresh is False else 'review queue'
                r['relevance_status'] = 'filtered' if fresh is False else 'needs relevance review'
                r['relevance'] = reason + '; ' + r['relevance']
        # Local outbox only; no agent or notification service is invoked.
        (directory / 'carnac_outbox.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records if r['destination'] == 'Carnac'), encoding='utf-8')
        groups = {}
        for r in records:
            if r['destination'] != 'filtered archive':
                groups.setdefault(r['story_id'], []).append(r)
        lines = ['# Cronkite review', '', f'Generated: {utc()}', '',
                 'Collected feed items, not predictions. Expired mentions are archived; continuing events require a fresh development.', '',
                 'Coverage: starter RSS/Atom feeds plus a limited Bluesky author watchlist. X, Truth Social, Reddit and comprehensive company/social coverage are NOT connected.', '',
                 'Relevance screening: explicit US-market context plus a transmission channel, or official macro feeds. Unrelated celebrity and routine Brexit items are archived outside this report; uncertain items stay in the review queue. No impact ranking. Exact-title/date grouping only; paraphrases can remain separate.', '',
                 '## Source health', '']
        for source in self.config['sources']:
            row = self.db.execute('SELECT result FROM polls WHERE source=?', (source['id'],)).fetchone()
            lines.append(f"- {source['name']}: {row[0] if row else 'not checked'}")
        lines += ['', f'## Stories ({len(groups)} groups; {len(records)} observations)', '']
        # Review newest published stories first; no fabricated publication dates.
        ordered = sorted(groups.values(), key=lambda g: max(r['published_at'] or '' for r in g), reverse=True)
        for group in ordered:
            r = group[-1]
            lines += [f"### {r['title']}", '', f"- Routing: {r['destination']}",
                      f"- Status: {r['status']} (source attribution, not independent verification)",
                      f"- Published: {r['published_at'] or 'unknown'} | Observed: {r['observed_at']}",
                      f"- Freshness: {r.get('freshness_status', 'unknown')} ({r.get('freshness_age_hours')} hours; limit {r.get('freshness_window_hours')} hours)",
                      f"- Potential relevance: {r['relevance']}",
                      f"- Scope: {', '.join(r['scope'])}; affected symbols: {', '.join(r['affected_symbols']) or 'not determined'}",
                      f"- Attention: {json.dumps(r['attention']) if r['attention'] is not None else 'not supplied'}",
                      f"- Records: {len(group)}; unique source IDs: {len(set(x['source_id'] for x in group))} (not proof of independent origins)"]
            for x in group:
                lines.append(f"- [{x['source_name']}]({x['url']}) — {x['status']}; observation {x['observation_id']}")
            lines += ['']
        (directory / 'review.md').write_text('\n'.join(lines), encoding='utf-8')
        return len(records)

def continuous_config(base, inventory=None):
    """Reuse the collector's verified equity inventory and explicit aliases.

    No company names are inferred from bare tickers; cashtags are explicit.
    The caller verifies identities and keeps admitted candidates across days.
    Source URLs and polling policy are unchanged.
    """
    config=deepcopy(base)
    config['handoff_destination']='Ben'
    if inventory is None:
        return config
    markets=inventory.get('markets') if isinstance(inventory,dict) else None
    if not isinstance(markets,list) or not 1<=len(markets)<=1000:
        raise ValueError('Expected bounded verified collector equity inventory')
    symbols=set(config['instruments'])
    seen=set()
    for market in markets:
        if not isinstance(market,dict):
            raise ValueError('Invalid market identity')
        symbol=market.get('instrument')
        if (market.get('category') not in ('US_STOCK','US_ETF') or
                not isinstance(symbol,str) or not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,14}',symbol)
                or symbol in seen):
            raise ValueError('Invalid or duplicate verified equity identity')
        seen.add(symbol)
        aliases=market.get('news_aliases',[])
        if (not isinstance(aliases,list) or len(aliases)>32 or
                any(not isinstance(x,str) or not 2<=len(x.strip())<=120 for x in aliases)):
            raise ValueError('Invalid verified company aliases')
        symbols.add(symbol)
        config['symbol_aliases'][symbol]=sorted(set(config['symbol_aliases'].get(symbol,[]))|
                                                 {'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=BASE / 'sources.json')
    parser.add_argument('--state', type=Path, default=BASE / 'runtime' / 'cronkite.sqlite')
    parser.add_argument('--output', type=Path, default=BASE / 'runtime')
    parser.add_argument('--import-json', type=Path, help='Import a JSON list of supplied claims; does not poll feeds')
    parser.add_argument('--run',action='store_true',help='Continuous read-only-news collection; no exports or trading')
    parser.add_argument('--market-config',type=Path,help='Verified collector equity inventory JSON; optional news_aliases per market')
    args = parser.parse_args()
    if args.run and args.import_json:
        parser.error('Continuous collection cannot import manual claims')
    if args.market_config is not None and not args.run:
        parser.error('Market inventory applies to continuous Ben collection')
    config = json.loads(args.config.read_text(encoding='utf-8'))
    args.state.parent.mkdir(parents=True, exist_ok=True)
    collector = Collector(args.state, config)
    try:
        if args.run:
            last_prune=None
            while True:
                now=datetime.now(timezone.utc)
                if last_prune!=now.date():
                    collector.prune_poll_history(now)
                    last_prune=now.date()
                inventory=json.loads(args.market_config.read_text(encoding='utf-8')) if args.market_config else None
                continuous_pass(collector,config,inventory=inventory,
                                emit=lambda result: print(json.dumps(result),flush=True))
                time.sleep(next_pause(collector))
        if args.import_json:
            source = {'id': 'manual', 'name': 'Supplied claim', 'status': 'unverified', 'relevance': 'User-supplied candidate for review'}
            for item in json.loads(args.import_json.read_text(encoding='utf-8')):
                collector.ingest(source, item)
        else:
            for source in config['sources']:
                if source.get('enabled', True):
                    print(json.dumps(collector.poll(source)))
        print(f'{collector.export(args.output)} observations; review: {args.output / "review.md"}')
    finally:
        collector.db.close()

if __name__ == '__main__':
    main()
+symbol}|{x.strip() for x in aliases})
    config['instruments']=sorted(symbols)
    return config


def continuous_pass(collector,base,*,inventory=None,fetch=None,emit=None):
    """One bounded sweep; retain persisted rate limits and emit real attempts.

    A failed source does not prevent collection from the other enabled feeds.
    The supervisor consumes actual result/health evidence independently.
    No history exports or network requests for a source that is not due.
    """
    collector.config=continuous_config(base,inventory)
    results=[]
    for source in collector.config['sources']:
        if not source.get('enabled',True):
            continue
        result=collector.poll(source,fetch)
        if result['state']=='not due':
            continue
        results.append(result)
        if emit is not None:
            emit(result)
    return results


def next_pause(collector, *, now=None):
    """Wake for the next due source or inventory refresh, whichever is first."""
    now=time.time() if now is None else now
    waits=[]
    for source in collector.config['sources']:
        if not source.get('enabled',True):
            continue
        row=collector.db.execute('SELECT attempted FROM polls WHERE source=?',(source['id'],)).fetchone()
        interval=max(180,int(source.get('interval_seconds',180)))
        waits.append(max(0,row[0]+interval-now) if row else 0)
    return max(1,min(30,min(waits,default=30)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=BASE / 'sources.json')
    parser.add_argument('--state', type=Path, default=BASE / 'runtime' / 'cronkite.sqlite')
    parser.add_argument('--output', type=Path, default=BASE / 'runtime')
    parser.add_argument('--import-json', type=Path, help='Import a JSON list of supplied claims; does not poll feeds')
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding='utf-8'))
    args.state.parent.mkdir(parents=True, exist_ok=True)
    collector = Collector(args.state, config)
    try:
        if args.import_json:
            source = {'id': 'manual', 'name': 'Supplied claim', 'status': 'unverified', 'relevance': 'User-supplied candidate for review'}
            for item in json.loads(args.import_json.read_text(encoding='utf-8')):
                collector.ingest(source, item)
        else:
            for source in config['sources']:
                if source.get('enabled', True):
                    print(json.dumps(collector.poll(source)))
        print(f'{collector.export(args.output)} observations; review: {args.output / "review.md"}')
    finally:
        collector.db.close()

if __name__ == '__main__':
    main()
