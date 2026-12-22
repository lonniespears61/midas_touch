"""Local supervision of the existing observation, learning, news and report services."""
import argparse
from contextlib import closing, redirect_stdout
from datetime import datetime,timedelta,timezone
import http.client
import importlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading

from midas_core.collector_service import Store,alert,FEED,BASIS,utcnow
from midas_core.collector_inventory import read,active_markets,final_close
from midas_core.recovery_lock import exclusive_operation
from midas_core.session_calendar import ET


def load_environment():
    if os.name=='nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as key:
            for name in ('WEBULL_APP_KEY','WEBULL_APP_SECRET','WEBULL_ACCOUNT_ID',
                         'MIDAS_TELEGRAM_BOT_TOKEN','MIDAS_TELEGRAM_CHAT_ID','MIDAS_HEALTHCHECKS_URL'):
                if not os.getenv(name):
                    try:os.environ[name]=winreg.QueryValueEx(key,name)[0]
                    except FileNotFoundError:pass


def state(directory,component,status,detail=None):
    with closing(sqlite3.connect(directory/'observation-ops.sqlite3',timeout=15)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS service_state(component TEXT PRIMARY KEY,at TEXT,status TEXT,detail TEXT)')
        db.execute('INSERT OR REPLACE INTO service_state VALUES (?,?,?,?)',
                   (component,utcnow().isoformat(),status,json.dumps(detail or {})))


def notify(directory,code):
    store=Store(directory/'webull-evidence.sqlite3')
    try:return alert(store,code)
    finally:store.close()


def health_ping(result):
    # Reuse the existing watchdog's fixed-host, no-payload Healthchecks protocol.
    url=os.getenv('MIDAS_HEALTHCHECKS_URL','')
    if not re.fullmatch(r'https://hc-ping\.com/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}',url):
        return False
    path='/'+url.rsplit('/',1)[1]+('/fail' if result=='fail' else '')
    try:
        with closing(http.client.HTTPSConnection('hc-ping.com',timeout=4)) as client:
            client.request('POST',path,body=b'')
            with client.getresponse() as response:
                return response.status==200 and response.read(32).strip()==b'OK'
    except Exception:return False


class EvidenceOutput(io.TextIOBase):
    """Consume existing CLI JSON events without copying news or private data to logs."""
    def __init__(self,directory,component):
        self.directory=directory;self.component=component;self.buffer=''
    def write(self,value):
        self.buffer+=value
        while '\n' in self.buffer:
            line,self.buffer=self.buffer.split('\n',1)
            try:row=json.loads(line)
            except (ValueError,TypeError):continue
            summary={k:row[k] for k in ('state','source','instrument','captures','graded','learned','issued','rejected_bars','news_completed') if k in row}
            failed=row.get('state') in ('failed','error','partial')
            state(self.directory,self.component,'failed' if failed else 'running',summary)
            if failed:notify(self.directory,self.component+'_source_failure')
        return len(value)
    def flush(self):pass


def managed(directory,component,config):
    root=Path(__file__).resolve().parents[1]
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(30):state(directory,component+'_process','running')
    lock=directory/(component+'-process')
    with exclusive_operation(lock):
        state(directory,component+'_process','running')
        thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
        try:
            if component=='news':
                sys.path.insert(0,str(root/'agents'/'01-cronkite'))
                module=importlib.import_module('cronkite')
                args=['cronkite','--run','--state',config['news_journal'],'--market-config',config['market_config']]
            else:
                module=importlib.import_module('midas_core.market_learning_bridge')
                args=['market_learning_bridge','--run','--collector',str(directory/'webull-evidence.sqlite3'),
                      '--ledger',str(directory/'spy-learning.sqlite3'),'--verified-feed',FEED,
                      '--price-basis',BASIS,'--bar-time','start','--market-config',config['market_config'],
                      '--verified-news-journal',config['news_journal'],'--candidate','0,5,1','--candidate','1,5,1']
            original=sys.argv
            try:
                sys.argv=args
                with redirect_stdout(EvidenceOutput(directory,component)):module.main()
            finally:sys.argv=original
        except Exception as exc:
            state(directory,component,'failed',{'error':type(exc).__name__})
            notify(directory,component+'_critical_failure')
            return 1
        finally:
            stop.set();state(directory,component+'_process','stopped')
    return 0


def check(directory,config):
    now=utcnow();failures=[]
    with closing(sqlite3.connect(directory/'observation-ops.sqlite3')) as db:
        rows={c:(at,status) for c,at,status in db.execute('SELECT component,at,status FROM service_state')}
    for component in ('news_process','learning_process'):
        row=rows.get(component)
        if row is None or row[1]!='running' or not 0<=(now-datetime.fromisoformat(row[0])).total_seconds()<120:
            failures.append(component)
    row=rows.get('learning')
    if row is None or row[1]!='running' or not 0<=(now-datetime.fromisoformat(row[0])).total_seconds()<90:
        failures.append('learning_progress')
    store=Store(directory/'webull-evidence.sqlite3')
    try:
        if active_markets(read(config['market_config']),now) and not store.get('paused',False):
            last=store.db.execute('SELECT finished,status FROM collector_cycles ORDER BY minute DESC LIMIT 1').fetchone()
            if last is None or last[0] is None or (now-datetime.fromisoformat(last[0])).total_seconds()>150:
                failures.append('market_collection_stalled')
        # News stays independent of market hours. Inspect durable source health.
        with closing(sqlite3.connect(Path(config['news_journal']).resolve().as_uri()+'?mode=ro',uri=True)) as db:
            latest=list(db.execute('SELECT source,attempted,result FROM polls'))
            if not latest or all(now.timestamp()-r[1]>600 for r in latest):failures.append('news_poll_stalled')
            for _,attempted,result in latest:
                try:failed=json.loads(result).get('state') in ('error','failed','partial')
                except (ValueError,TypeError,AttributeError):failed=now.timestamp()-attempted>180
                if failed:
                    failures.append('news_source_failure');break
        for code in failures:alert(store,code)
        healthy=not failures
        ping=health_ping('ok' if healthy else 'fail')
        if not ping:alert(store,'external_heartbeat_failed')
        state(directory,'watchdog','ok' if healthy and ping else 'failed',{'failures':failures,'heartbeat_delivered':ping})
        return {'healthy':healthy,'heartbeat_delivered':ping,'failures':failures}
    finally:store.close()


def report(directory,config):
    from midas_core.jimmy_daily_report import build
    from midas_core.report_delivery import send_current
    now=utcnow();day=now.astimezone(ET).date()
    close=final_close(read(config['market_config']),day)
    if close is None or now<close+timedelta(minutes=5):return {'report':'not_due'}
    with closing(sqlite3.connect(Path(config['delivery_journal']).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        existing=db.execute("SELECT state FROM newsboy WHERE day=? AND kind='jimmy-daily'",(day.isoformat(),)).fetchone()
    if existing:return {'report':existing[0]}
    result=build(day,learning_ledger=directory/'spy-learning.sqlite3',cronkite_journal=config['news_journal'],
                 expected_close=close,now=now,provenance='forward_observation')
    delivery=send_current(result,config['delivery_journal'],now)
    state(directory,'jimmy',delivery)
    if delivery!='sent':notify(directory,'daily_report_delivery_failure')
    return {'report':delivery}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('news','learning','check','report','market'))
    parser.add_argument('--directory',type=Path,default=Path('C:/Dev/midas_data'))
    args=parser.parse_args();load_environment()
    config=json.loads((args.directory/'observation-config.json').read_text())
    try:
        if args.mode in ('news','learning'):return managed(args.directory,args.mode,config)
        if args.mode=='check':result=check(args.directory,config)
        elif args.mode=='report':result=report(args.directory,config)
        else:
            from midas_core.collector_service import main as collect_main
            sys.argv=['collector','--directory',str(args.directory),'--market-config',config['market_config'],
                      '--targets',str(args.directory/'verified-eligibility.json')]
            return collect_main()
        print(json.dumps(result));return 0
    except Exception as exc:
        state(args.directory,args.mode,'failed',{'error':type(exc).__name__})
        notify(args.directory,args.mode+'_critical_failure')
        print(json.dumps({'status':'failed','error':type(exc).__name__}))
        return 1


if __name__=='__main__':raise SystemExit(main())
