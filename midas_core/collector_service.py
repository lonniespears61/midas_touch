"""Independent bounded market collection. No order or trading-runtime entry point."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, time, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
from time import monotonic

from midas_core.webull_evidence import Journal, FIELDS, stamp, valid_symbol, targets_from_positions
from midas_core.webull_paper import create_trade_client, select_paper_account, read_position_rows, paper_request
from midas_core.webull_position_observation import _contract_id
from midas_core.archive_contracts import discover_contracts
from midas_core.archive_runtime import RequestBudget
from midas_core.market_archive import cutoff
from midas_core.option_quotes import quote_status
from midas_core.recovery_lock import exclusive_operation
from midas_core.session_calendar import ET, session_hours
from midas_core.telegram_alerts import TelegramAlerts
from midas_core.collector_inventory import publish, read as read_inventory, active_markets
from midas_core.equity_learning_sessions import equity_windows

FEED = 'webull.openapi.sandbox.market-data.v3'
BASIS = 'unadjusted_trade_price'
EXTRA = ('instrument_id','exchange_code','currency','currency_code','open_interest',
         'multiplier','underlying_symbol','expiration_date','strike_price','option_type')
CONTRACT = ('symbol',)+EXTRA+('root_symbol','listed_exchanges')
BAR = ('time','open','high','low','close','volume','trading_sessions')


def utcnow():
    return datetime.now(timezone.utc)


def event_time(value):
    if isinstance(value, (int,float)) or isinstance(value,str) and value.isdigit():
        n = float(value)
        return datetime.fromtimestamp(n/1000 if n>10_000_000_000 else n,timezone.utc)
    result = datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.utcoffset() is None:
        raise ValueError('Missing event timezone')
    return result.astimezone(timezone.utc)


def session(now):
    local = now.astimezone(ET)
    bounds = session_hours(local.date())
    if not bounds:
        return 'closed'
    if time(4) <= local.time() < time(9,30):
        return 'premarket'
    if bounds[0] <= local < bounds[1]:
        return 'regular'
    # Final completed bar and late endpoints can arrive after the close.
    if bounds[1] <= local < bounds[1]+timedelta(minutes=20):
        return 'finalizing'
    return 'closed'


def eligible(row, now):
    """Evidence adapter, not a substitute for a dated public-float source."""
    try:
        if not valid_symbol(row['symbol'],'US_STOCK'):
            return False
        previous=now.astimezone(ET).date()-timedelta(days=1)
        today=session_hours(now.astimezone(ET).date())
        if today and now>=today[1]:previous=now.astimezone(ET).date()
        while session_hours(previous) is None:
            previous-=timedelta(days=1)
        for field in ('price','previous_close','public_float'):
            if not row[field+'_source'] or not 0 <= (now-event_time(row[field+'_available_at'])).total_seconds():
                return False
        price=Decimal(str(row['price'])); prior=Decimal(str(row['previous_close']))
        floating=Decimal(str(row['public_float']))
        return (all(v.is_finite() for v in (price,prior,floating)) and
                0<price<4 and prior>0 and 0<floating<=1_000_000 and price/prior>=Decimal('1.2') and
                0<=(now-event_time(row['price_at'])).total_seconds()<=120 and
                row['previous_close_date']==previous.isoformat() and
                0<=(now-event_time(row['public_float_asof'])).total_seconds()<=86400 and
                event_time(row['price_at'])<=event_time(row['price_available_at']) and
                event_time(row['public_float_asof'])<=event_time(row['public_float_available_at']))
    except (KeyError,ValueError,TypeError,ArithmeticError):
        return False


class Store(Journal):
    def __init__(self,path):
        super().__init__(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS collector_state(name TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS collector_cycles(minute TEXT PRIMARY KEY,finished TEXT,status TEXT NOT NULL,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS collector_requests(at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS market_bars(category TEXT,symbol TEXT,event_at TEXT,received TEXT,payload TEXT,
          PRIMARY KEY(category,symbol,event_at));
        CREATE TABLE IF NOT EXISTS bar_corrections(category TEXT,symbol TEXT,event_at TEXT,received TEXT,payload TEXT,
          PRIMARY KEY(category,symbol,event_at,received));
        CREATE TABLE IF NOT EXISTS collector_alerts(code TEXT PRIMARY KEY,first_at TEXT,last_at TEXT,delivered INTEGER);
        CREATE TABLE IF NOT EXISTS collection_gaps(minute TEXT PRIMARY KEY,bars_recovered INTEGER NOT NULL DEFAULT 0,
          quote_status TEXT NOT NULL DEFAULT 'historical_quote_not_available');
        CREATE INDEX IF NOT EXISTS captures_market_cursor ON captures(category,symbol,kind,received);
        ''')

    def get(self,name,default=None):
        row=self.db.execute('SELECT payload FROM collector_state WHERE name=?',(name,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self,name,value):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO collector_state VALUES (?,?)',(name,json.dumps(value,allow_nan=False)))

    def begin(self,now):
        minute=stamp(now.replace(second=0,microsecond=0))
        previous=self.db.execute('SELECT max(minute) FROM collector_cycles WHERE minute<?',(minute,)).fetchone()[0]
        with self.db:
            self.db.execute("UPDATE collector_cycles SET status='interrupted' WHERE status='started' AND minute<?",(minute,))
            if previous:
                start=max(event_time(previous)+timedelta(minutes=1),now.replace(second=0,microsecond=0)-timedelta(days=2))
                # Bounded detection. Older outages remain an explicit summary.
                if event_time(previous)<start-timedelta(minutes=1):
                    self.db.execute('INSERT OR REPLACE INTO collector_state VALUES (?,?)',
                                    ('older_gap',json.dumps(dict(after=previous,before=stamp(start),status='outside_bounded_recovery'))))
                while start<now.replace(second=0,microsecond=0):
                    if session(start) in ('regular','premarket'):
                        self.db.execute('INSERT OR IGNORE INTO collection_gaps(minute) VALUES (?)',(stamp(start),))
                    start+=timedelta(minutes=1)
            inserted=self.db.execute('INSERT OR IGNORE INTO collector_cycles VALUES (?,NULL,?,?)',
                                     (minute,'started','{}')).rowcount
        return minute if inserted else None

    def finish(self,minute,report,now):
        with self.db:
            self.db.execute('UPDATE collector_cycles SET finished=?,status=?,payload=? WHERE minute=?',
                            (stamp(now),'partial' if report.get('errors') else 'observed',json.dumps(report),minute))

    def prune_all(self,now):
        boundary=cutoff(now)
        self.prune(datetime.fromisoformat(boundary))
        with self.db:
            for table,column in (('market_bars','event_at'),('bar_corrections','event_at'),('collector_cycles','minute'),('collection_gaps','minute')):
                self.db.execute(f'DELETE FROM {table} WHERE {column}<?',(boundary,))
            self.db.execute('DELETE FROM collector_requests WHERE at<?',(now.timestamp()-60,))
            cached=self.get('chain',{})
            if cached.get('received','')<boundary:
                self.db.execute("DELETE FROM collector_state WHERE name='chain'")

    def history(self,category,group,received):
        symbol=group['symbol']; rows=[]; rejected=0; inserts=[]; corrections=[]; seen=set()
        for raw in group['result']:
            try:
                event=event_time(raw['time'])
                values=[Decimal(str(raw[k])) for k in ('open','high','low','close','volume')]
                o,h,l,c,v=values
                if not all(x.is_finite() for x in values) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
                    raise ValueError('OHLCV')
                if event.second or event.microsecond or event<datetime.fromisoformat(cutoff(received)):
                    raise ValueError('Bar time')
                if event+timedelta(minutes=1)>received:
                    continue
                row={k:raw.get(k) for k in BAR}
                serialized=json.dumps(row,sort_keys=True,allow_nan=False)
                key=(category,symbol,stamp(event))
                if key in seen:raise ValueError('Duplicate bar')
                seen.add(key)
                old=self.db.execute('SELECT payload FROM market_bars WHERE category=? AND symbol=? AND event_at=?',key).fetchone()
                if old and old[0]!=serialized:
                    corrections.append((*key,stamp(received),serialized))
                inserts.append((*key,stamp(received),serialized))
                rows.append(row)
            except (KeyError,ValueError,TypeError,ArithmeticError,OverflowError):
                rejected+=1
        with self.db:
            self.db.executemany('INSERT OR IGNORE INTO bar_corrections VALUES (?,?,?,?,?)',corrections)
            self.db.executemany('INSERT OR IGNORE INTO market_bars VALUES (?,?,?,?,?)',inserts)
            if category=='US_ETF' and symbol=='SPY':
                self.db.executemany('UPDATE collection_gaps SET bars_recovered=1 WHERE minute=?',[(r[2],) for r in inserts])
        payload=dict(bars=rows,delay_minutes=group.get('delay_minutes'),provider=FEED,
                     price_basis=BASIS,bar_time='start',received_at=stamp(received),rejected_bars=rejected)
        self.record(received,category,symbol,'history','received_unverified',payload)
        return len(rows)


class Budget:
    """Reuse RequestBudget while preserving its rolling window across processes."""
    def __init__(self,store):
        self.store=store
        self.budget=RequestBudget()
        wall=utcnow().timestamp(); mono=monotonic()
        for (at,) in store.db.execute('SELECT at FROM collector_requests WHERE at>? ORDER BY at',(wall-60,)):
            self.budget.events.append((mono-(wall-at),True))

    def acquire(self):
        if not self.budget.acquire():
            return False
        with self.store.db:
            self.store.db.execute('INSERT INTO collector_requests VALUES (?)',(utcnow().timestamp(),))
        return True


class Provider:
    def __init__(self,budget):
        self.budget=budget
        # Account/config initialization requests count against the shared budget.
        if not budget.acquire(): raise RuntimeError('budget_exhausted')
        self.client=create_trade_client(os.getenv('WEBULL_APP_KEY'),os.getenv('WEBULL_APP_SECRET'))
        from webull.data.quotes.market_data import MarketData
        from webull.data.quotes.option_market_data import OptionMarketData
        from webull.data.quotes.instrument import Instrument
        from webull.data.quotes.screener import Screener
        api=self.client.account_v2.client
        self.market=MarketData(api); self.options=OptionMarketData(api)
        self.instrument=Instrument(api); self.screener=Screener(api)

    def call(self,label,method,*args,**kwargs):
        if not self.budget.acquire(): raise RuntimeError('budget_exhausted')
        return paper_request(label,method,*args,**kwargs)

    def holdings(self):
        if not self.budget.acquire(): raise RuntimeError('budget_exhausted')
        explicit=os.getenv('WEBULL_ACCOUNT_ID')
        account=select_paper_account(self.client,explicit,account_class=None if explicit else 'INDIVIDUAL_CASH')
        if not self.budget.acquire(): raise RuntimeError('budget_exhausted')
        return read_position_rows(self.client,account['account_id'])


def alert(store,code,send=None):
    """Durable episode with retry; provider errors and credentials never enter text."""
    now=stamp(utcnow())
    with store.db:
        store.db.execute('INSERT OR IGNORE INTO collector_alerts VALUES (?,?,?,0)',(code,now,now))
        store.db.execute('UPDATE collector_alerts SET last_at=? WHERE code=?',(now,code))
    pending=store.db.execute('SELECT delivered FROM collector_alerts WHERE code=?',(code,)).fetchone()[0]
    if pending: return True
    try:
        send=send or TelegramAlerts.from_environment().send_newsboy
        delivered=send('MIDAS NEWSBOY | Market Data Service | '+code+' | Observation only; trading remains suspended.') is True
    except Exception:
        delivered=False
    if delivered:
        with store.db: store.db.execute('UPDATE collector_alerts SET delivered=1 WHERE code=?',(code,))
    return delivered


def chain(provider,store,now):
    day=now.astimezone(ET).date().isoformat()
    saved=store.get('chain',{})
    if saved.get('day')==day and saved.get('complete') and (now-event_time(saved['received'])).total_seconds()<900:
        return saved
    cursor=None; found={}; complete=False
    for _ in range(6):
        raw=provider.call('option contracts',provider.instrument.list_option_contracts,
                          underlying_symbols='SPY',start_date=day,end_date=day,pagination_key=cursor)
        if not isinstance(raw,dict) or not isinstance(raw.get('data'),list):
            raise ValueError('Unknown contract response')
        for row in raw['data']:
            s=row.get('symbol')
            if not valid_symbol(s,'US_OPTION') or row.get('expiration_date')!=day:
                raise ValueError('Contract identity mismatch')
            found[s]={k:row.get(k) for k in CONTRACT}
        next_cursor=raw.get('pagination_key')
        if not next_cursor:
            complete=True; break
        if next_cursor==cursor: raise ValueError('Repeated chain cursor')
        cursor=next_cursor
    symbols,verified=discover_contracts(stamp(now),lambda day:dict(symbols=list(found),complete=complete),lambda:True)
    result=dict(day=day,received=stamp(utcnow()),complete=verified,contracts={s:found[s] for s in symbols})
    store.put('chain',result)
    return result


def batches(symbols):
    for i in range(0,len(symbols),20): yield symbols[i:i+20]


def rotated(store,name,symbols,maximum):
    if not symbols:return []
    start=store.get(name,0)%len(symbols)
    items=(symbols[start:]+symbols[:start])[:maximum]
    store.put(name,(start+len(items))%len(symbols))
    return items


def collect_once(store,private_path,targets_path=None,provider_factory=Provider,allow_closed=False,market_config=None):
    now=utcnow(); mode=session(now)
    inventory=read_inventory(market_config) if market_config else None
    if inventory:
        active=active_markets(inventory,now)
        if active:
            modes=[kind for m in active for kind,(start,end,_) in equity_windows(now.astimezone(ET).date(),m.get('session_policy')).items() if start<=now<end]
            mode='regular' if 'regular' in modes else modes[0] if modes else 'finalizing'
        else:mode='closed'
    store.prune_all(now)
    if mode=='closed' and not allow_closed: return dict(status='outside_collection_session',order_authorized=False)
    minute=store.begin(now)
    if minute is None:return dict(status='already_attempted',order_authorized=False)
    report=dict(session=mode,snapshots=0,bars=0,errors=[],order_authorized=False)
    try:
        provider=provider_factory(Budget(store))
        targets={('US_ETF','SPY')}
        if inventory:
            targets.update((m['category'],m['instrument']) for m in active_markets(inventory,now))
        rows=provider.holdings()
        held,unknown=targets_from_positions(rows,_contract_id)
        targets.update(held)
        if market_config:
            inventory=publish(market_config,[dict(category=c,instrument=s,session_policy=None,origin='verified_holding') for c,s in held],now)
        # Store quantities separately; never retain account IDs or balance data.
        with closing(sqlite3.connect(private_path)) as db,db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS holdings(received TEXT PRIMARY KEY,payload TEXT)')
            db.execute('DELETE FROM holdings WHERE received<?',(cutoff(now),))
            db.execute('INSERT INTO holdings VALUES (?,?)',(stamp(utcnow()),json.dumps(dict(mode='sandbox',
                account_class='explicit' if os.getenv('WEBULL_ACCOUNT_ID') else 'INDIVIDUAL_CASH',
                holdings=[{k:r.get(k) for k in ('symbol','instrument_type','quantity','option_strategy')} for r in rows],
                unsupported=unknown))))
        report.update(holdings_count=len(rows),unsupported_holdings=unknown)
        contracts={}
        if mode in ('regular','finalizing') or allow_closed:
            try:
                discovered=chain(provider,store,now);contracts=discovered['contracts']
                targets.update(('US_OPTION',s) for s in contracts)
                report.update(chain_count=len(contracts),chain_complete=discovered['complete'])
            except Exception as exc:report['errors'].append('chain_'+type(exc).__name__)
        if targets_path and Path(targets_path).is_file():
            incoming=json.loads(Path(targets_path).read_text())
            if not isinstance(incoming,list) or len(incoming)>200:raise ValueError('Unbounded eligibility inventory')
            accepted=[r for r in incoming if eligible(r,now)]
            targets.update(('US_STOCK',r['symbol']) for r in accepted)
            if market_config:
                inventory=publish(market_config,[dict(category='US_STOCK',instrument=r['symbol'],
                    session_policy=r.get('verified_session_policy'),news_aliases=r.get('verified_news_aliases',[]),
                    origin='qualified_FMP',eligibility=r) for r in accepted],now)
            store.record(utcnow(),'US_STOCK','PREMARKET','eligibility','evaluated',
                         dict(accepted=accepted,rejected=len(incoming)-len(accepted)))
            report['eligible_candidates']=len(accepted)
        else:report['eligibility_gap']='dated_public_float_and_prior_close_evidence_unavailable'
        if mode in ('premarket','regular','afterhours'):
            try:
                ranking=provider.call('premarket discovery',provider.screener.list_gainers_losers,
                    rank_type={'premarket':'PRE_MARKET','regular':'DAY_1','afterhours':'AFTER_MARKET'}[mode],category='US_STOCK',sort_by='CHANGE_RATIO',direction='DESC')
                if not isinstance(ranking,list):raise ValueError('Scanner response')
                store.record(utcnow(),'US_STOCK','PREMARKET','discovery','eligibility_unverified',
                    {'provider':FEED,'rows':[{k:r.get(k) for k in ('symbol','instrument_id','price','pre_close','last_trade_time','change_ratio')} for r in ranking[:200]],
                     'missing':['public_float','public_float_asof','previous_close_date','input_availability']})
            except Exception as exc:report['errors'].append('scanner_'+type(exc).__name__)
        if inventory and not allow_closed:
            supported={(m['category'],m['instrument']) for m in active_markets(inventory,now)}
            targets={item for item in targets if item in supported or item[0]=='US_OPTION' and mode in ('regular','finalizing')}
        for category in ('US_ETF','US_STOCK','US_OPTION'):
            universe=sorted(s for c,s in targets if c==category)
            # Fair rotation within the existing request allowance, with explicit gaps.
            selected=rotated(store,'quotes_'+category,universe,160 if category=='US_OPTION' else 40)
            report[category+'_expected']=len(universe)
            report[category+'_not_requested']=len(universe)-len(selected)
            received_symbols=set()
            for batch in batches(selected):
                try:
                    method=provider.options.get_option_snapshot if category=='US_OPTION' else provider.market.get_snapshot
                    kwargs={'extend_hour_required':True} if mode in ('premarket','afterhours') and category!='US_OPTION' else {}
                    raw=provider.call('snapshot',method,','.join(batch),category,**kwargs)
                    if not isinstance(raw,list):raise ValueError('Snapshot response')
                    seen=set()
                    for row in raw:
                        s=row.get('symbol')
                        if s not in batch or s in seen:raise ValueError('Snapshot identity')
                        seen.add(s); received=utcnow()
                        payload={k:row.get(k) for k in FIELDS+EXTRA}
                        payload.update(provider=FEED,price_basis=BASIS,received_at=stamp(received),session=mode,
                                       missing_fields=[k for k in FIELDS+EXTRA if row.get(k) is None],
                                       quote_status=quote_status({k:row.get(k) for k in ('bid','ask','quote_time','delay_minutes')},int(received.timestamp()*1000)),
                                       contract=contracts.get(s))
                        store.record(received,category,s,'snapshot','received_unverified',payload)
                        received_symbols.add(s); report['snapshots']+=1
                except Exception as exc:
                    report['errors'].append('snapshot_'+type(exc).__name__);break
            report[category+'_missing_snapshots']=sorted(set(selected)-received_symbols)
        # SPY is first; retain up to 200 completed bars for bounded outage recovery.
        # Actual receipt stays current. Recovered history never becomes old knowledge.
        for category in ('US_ETF','US_STOCK','US_OPTION'):
            universe=sorted(s for c,s in targets if c==category)
            selected=rotated(store,'bars_'+category,universe,100 if category=='US_OPTION' else 40)
            report[category+'_history_not_requested']=len(universe)-len(selected)
            for batch in batches(selected):
                try:
                    method=provider.options.get_option_history_bars if category=='US_OPTION' else provider.market.get_batch_history_bar
                    kwargs={'trading_sessions':['PRE','RTH','ATH']} if category!='US_OPTION' else {}
                    raw=provider.call('minute history',method,batch,category,'M1',count='200',**kwargs)
                    groups=raw.get('result') if isinstance(raw,dict) else raw
                    if not isinstance(groups,list):raise ValueError('History envelope')
                    seen=set()
                    for group in groups:
                        s=group.get('symbol')
                        if s not in batch or s in seen or not isinstance(group.get('result'),list):raise ValueError('History identity')
                        seen.add(s); report['bars']+=store.history(category,group,utcnow())
                    if set(batch)-seen:report['errors'].append('missing_history_symbols')
                except Exception as exc:
                    report['errors'].append('history_'+type(exc).__name__);break
    except Exception as exc:
        report['errors'].append('connection_or_collection_'+type(exc).__name__)
    store.finish(minute,report,utcnow())
    if report['errors']:
        report['alert_delivered']=alert(store,'collection_failure')
    else:
        with store.db:store.db.execute("DELETE FROM collector_alerts WHERE code='collection_failure'")
    return report


def learning_tick(database,ledger,market_config=None,news_journal=None):
    from midas_core.market_learning_bridge import MarketLearningBridge
    from midas_core.prospective_outcome_ledger import ProspectiveLedger
    from midas_core.ben_news_learning import NewsEvidence
    from contextlib import ExitStack
    with ProspectiveLedger(ledger,provenance='forward_observation') as book, ExitStack() as stack:
        news=stack.enter_context(NewsEvidence(news_journal,book)) if news_journal else None
        if news:
            news.prune(utcnow());news.ingest(utcnow())
        markets=read_inventory(market_config)['markets'] if market_config else [dict(category='US_ETF',instrument='SPY')]
        results=[]
        for market in markets:
            with MarketLearningBridge(database,book,verified_feed=FEED,price_basis=BASIS,bar_time='start',
                    candidates=((0,5,1),(1,5,1)),instrument=market['instrument'],category=market['category'],
                    session_policy=market.get('session_policy'),news=news) as bridge:
                results.append(bridge.tick())
        return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,default=Path('C:/Dev/midas_data'))
    parser.add_argument('--targets',type=Path)
    parser.add_argument('--market-config',type=Path)
    parser.add_argument('--verified-news-journal',type=Path)
    parser.add_argument('--learn',action='store_true',help='Run integrated SPY bridge after committed collection')
    parser.add_argument('--alert-test',action='store_true')
    parser.add_argument('--probe',action='store_true',help='One authorized read-only diagnostic outside session; never implies fresh quotes')
    parser.add_argument('--stop',action='store_true',help='Persist planned pause; no broker calls')
    parser.add_argument('--resume',action='store_true',help='Clear planned pause; collection occurs next tick')
    args=parser.parse_args(); args.directory.mkdir(parents=True,exist_ok=True)
    database=args.directory/'webull-evidence.sqlite3'
    try:
        with exclusive_operation(database):
            store=Store(database)
            try:
                if args.stop or args.resume:
                    store.put('paused',bool(args.stop));report={'paused':bool(args.stop)}
                elif args.alert_test:
                    report={'alert_delivered':alert(store,'collector_notification_test')}
                elif store.get('paused',False):report={'status':'planned_pause'}
                else:
                    report=collect_once(store,args.directory/'collector-private.sqlite3',args.targets,allow_closed=args.probe,market_config=args.market_config)
                    if args.learn:
                        try:report['learning']=learning_tick(database,args.directory/'spy-learning.sqlite3',args.market_config,args.verified_news_journal)
                        except Exception as exc:
                            report['learning_error']=type(exc).__name__
                            report['learning_alert_delivered']=alert(store,'learning_bridge_failure')
                print(json.dumps(report),flush=True)
                return int(bool(report.get('errors') or report.get('learning_error')))
            finally:store.close()
    except RuntimeError:
        print(json.dumps({'status':'collector_busy_or_lock_unavailable','order_authorized':False}))
        return 2


if __name__=='__main__':
    raise SystemExit(main())
