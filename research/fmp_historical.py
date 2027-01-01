"""Offline cross-symbol runner discovery and replay. Never submits orders."""
import argparse
from collections import defaultdict, Counter
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import sqlite3

from midas_core.session_calendar import session_hours
from midas_core.atomic_output import write_json_new

VERSION = "fmp-historical-v3"
MINUTE = 60_000_000_000
SCALES = (2, 5, 10, 20)
HOLDS = (5, 15, 30)
START = date(2026, 3, 19)
END = date(2026, 10, 30)


def sessions():
    return [d for i in range((END-START).days+1)
            if session_hours(d := START+timedelta(days=i))]


def bounds(d):
    return tuple(int(t.timestamp())*1_000_000_000 for t in session_hours(d))


def files(root):
    root = Path(root)
    old = root / "ohlcv-1m" / "2026-03-19_2026-07-29.dbn.zst"
    later = root / "WP2H" / "EQUS-20261126-M3NQCLVH4Q"
    found = sorted(p for p in later.rglob("*.dbn*") if p.is_file()
                   and (p.name.endswith(".dbn") or p.name.endswith(".dbn.zst")))
    if not old.is_file() or not found:
        raise ValueError("Required existing EQUS.MINI deliveries absent")
    return [old, *found]


def fingerprint(paths):
    return [{"path": str(p.resolve()), "size": p.stat().st_size,
             "mtime_ns": p.stat().st_mtime_ns} for p in paths]


def open_db(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS bars(
      publisher INTEGER, instrument INTEGER, t INTEGER,
      o INTEGER, h INTEGER, l INTEGER, c INTEGER, v INTEGER,
      PRIMARY KEY(publisher,instrument,t)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS imported(path TEXT PRIMARY KEY, identity TEXT);
    CREATE INDEX IF NOT EXISTS bars_time ON bars(t);
    """)
    return db


def import_archive(db, paths):
    # Existing installed SDK only; no network, credentials or data downloads.
    import databento as d
    for p in paths:
        ident = json.dumps(fingerprint([p])[0], sort_keys=True)
        old = db.execute("SELECT identity FROM imported WHERE path=?",
                         (str(p.resolve()),)).fetchone()
        if old:
            if old[0] != ident:
                raise ValueError("Archive changed; new output required")
            continue
        store = d.DBNStore.from_file(p)
        batch = []
        # DBNStore iteration returns raw DBN records; prices are fixed point.
        with db:
            for r in store:
                if not all(hasattr(r,k) for k in ("open","high","low","close","volume")):
                    raise ValueError("Expected OHLCV records only")
                row = tuple(int(getattr(r,k)) for k in (
                    "publisher_id","instrument_id","ts_event",
                    "open","high","low","close","volume"))
                _,_,t,o,h,l,c,v = row
                if t % MINUTE or min(o,h,l,c)<=0 or max(o,h,l,c)>=2**63-1 or l>min(o,c) or h<max(o,c) or v<=0:
                    raise ValueError("Invalid source OHLCV")
                batch.append(row)
                if len(batch)>=50000:
                    insert(db,batch);batch.clear()
            if batch: insert(db,batch)
            db.execute("INSERT INTO imported VALUES (?,?)",(str(p.resolve()),ident))
        print("Imported",p.name,flush=True)


def insert(db, batch):
    # Identical overlaps are safe; conflicting bars must not be silently ignored.
    db.executemany("""INSERT INTO bars VALUES (?,?,?,?,?,?,?,?)
      ON CONFLICT(publisher,instrument,t) DO UPDATE SET
      o=CASE WHEN bars.o=excluded.o AND bars.h=excluded.h AND bars.l=excluded.l
      AND bars.c=excluded.c AND bars.v=excluded.v THEN bars.o ELSE NULL END
      """, batch)
    if db.execute("SELECT 1 FROM bars WHERE o IS NULL LIMIT 1").fetchone():
        raise ValueError("Conflicting source bars")


def paths_for(db, previous, current):
    po,pc=bounds(previous);co,cc=bounds(current)
    # Exact final regular minute as close proxy, not official closing auction.
    sql="""SELECT b.publisher,b.instrument,b.t,b.o,b.h,b.l,b.c,b.v
      FROM bars b WHERE b.t>=? AND b.t<?
      ORDER BY b.publisher,b.instrument,b.t"""
    # Include prior core only for its final minute and earlier observed baseline.
    rows=db.execute(sql,(po,cc))
    key=None;seq=[]
    for p,i,t,o,h,l,c,v in rows:
        k=(p,i)
        if k!=key:
            if seq: yield key,seq,pc,co,cc
            key=k;seq=[]
        seq.append((t,o,h,l,c,v))
    if seq: yield key,seq,pc,co,cc


def band(x):
    return 0 if x==0 else int(math.copysign(1+int(math.log2(1+abs(x))),x))


def observations(rows,pc,co):
    """Features at completed bars only; no ticker identity in a rule."""
    prior=next((r[4] for r in rows if r[0]==pc-MINUTE),None)
    ext=[r for r in rows if pc<=r[0]<co]
    crossing=next((r[0] for r in ext if prior and 5*r[2]>=6*prior),None)
    peak=max((r[2] for r in ext),default=None)
    return prior,ext,crossing,peak


def clues(seq,i,prior):
    r=seq[i]; out=[]
    for n in SCALES:
        if i<n or r[0]-seq[i-n][0]!=n*MINUTE: continue
        window=seq[i-n:i+1]
        if any(b[0]-a[0]!=MINUTE for a,b in zip(window,window[1:])):continue
        old=window[0][4]
        shape="".join("U" if b[4]>a[4] else "D" if b[4]<a[4] else "F"
                      for a,b in zip(window,window[1:]))
        change=band((r[4]-old)*10000/old)
        vbase=sum(x[5] for x in window[:-1])/n
        volume=band(100*(r[5]/vbase-1))
        spread=band((max(x[2] for x in window)-min(x[3] for x in window))*10000/old)
        gap=band((r[4]-prior)*10000/prior)
        # Time relative to session not ticker; raw shape and combined clues.
        out.extend((f"{n}|{shape}",f"{n}|{change}|{volume}|{spread}|{gap}"))
    return out


def intraday_window(entry_at, exit_at, co, cc):
    """Explicit same-Eastern-date holding and regular close cutoff."""
    from datetime import datetime, timezone
    from midas_core.session_calendar import ET
    def eastern_date(ns):
        return datetime.fromtimestamp(ns // 1_000_000_000, timezone.utc).astimezone(ET).date()
    return (entry_at < exit_at <= cc and
            eastern_date(entry_at) == eastern_date(exit_at) == eastern_date(co))


def signals(seq,pc,co,cc,prior):
    """Causal decision opportunities, independent of future bar availability."""
    for i,r in enumerate(seq):
        t=r[0]
        if not pc<=t<cc:continue
        ks=clues(seq,i,prior)
        if not ks:continue
        for hold in HOLDS:
            entry_at=t+MINUTE
            exit_at=t+(hold+1)*MINUTE
            if intraday_window(entry_at,exit_at,co,cc):
                yield i,hold,ks


def outcome(seq,i,hold):
    """Resolve a previously selected horizon; gaps are not simulated fills."""
    start=seq[i][0]
    j=i+hold
    if i+1>=len(seq) or seq[i+1][0]!=start+MINUTE:
        return "unresolved_entry",None,None,None
    entry=seq[i+1][1]
    if j>=len(seq) or seq[j][0]!=start+hold*MINUTE:
        return "unresolved_exit",entry,None,None
    if any(y[0]-x[0]!=MINUTE for x,y in zip(seq[i:j],seq[i+1:j+1])):
        return "unresolved_exit",entry,None,None
    exit=seq[j][4]
    return "closed",entry,exit,(exit-entry)/entry


def samples(seq,pc,co,cc,prior):
    """Resolved discovery samples only; replay uses signals before scoring."""
    for i,hold,ks in signals(seq,pc,co,cc,prior):
        status,entry,exit,ret=outcome(seq,i,hold)
        if status=="closed":
            yield i,i+hold,hold,ks,ret,entry,exit


def add(stats,key,ret,event,day,identity):
    r=stats.setdefault(key,{"n":0,"wins":0,"sum":0.0,"events":0,"days":[],
                            "identities":[]})
    r["n"]+=1;r["wins"]+=ret>0;r["sum"]+=ret;r["events"]+=bool(event)
    if len(r["days"])<2 and day not in r["days"]:r["days"].append(day)
    if len(r["identities"])<2 and identity not in r["identities"]:r["identities"].append(identity)


def choose(stats,keys,hold):
    options=[]
    for k in keys:
        key=f"{hold}:{k}";r=stats.get(key)
        if r and len(r["days"])>=2 and len(r["identities"])>=2 and r["sum"]>0:
            options.append((r["sum"]/r["n"],r["wins"]/r["n"],key))
    return max(options,default=None)


def day_run(db,previous,current,adaptive,frozen,training):
    day=current.isoformat()
    delta={}; events=[]; trades={"adaptive":[],"frozen":[]}
    counts=Counter()
    for identity,seq,pc,co,cc in paths_for(db,previous,current):
        counts["observed_instrument_paths"]+=1
        prior,ext,crossing,peak=observations(seq,pc,co)
        if prior is None:
            counts["missing_close_proxy"]+=1;continue
        if not ext:counts["no_observed_extended_bars"]+=1
        else:counts["paths_with_extended_bars"]+=1
        event=crossing is not None
        ident=f"{identity[0]}:{identity[1]}"
        if event:
            counts["observed_20pct_paths"]+=1
            events.append({"source_identity":ident,"crossing_interval_ns":crossing,
                           "peak_nano":peak,"prior_close_proxy_nano":prior,
                           "extended_bars":len(ext),"last_extended_close_nano":ext[-1][4]})
        next_free={"adaptive":-1,"frozen":-1}
        matched=False
        for i,hold,ks in signals(seq,pc,co,cc,prior):
            signal_at=seq[i][0]+MINUTE
            entry_at=signal_at
            exit_at=seq[i][0]+(hold+1)*MINUTE
            # Commit the causal decision before inspecting future bars.
            decisions=[]
            if not training:
                for name,model in (("adaptive",adaptive),("frozen",frozen)):
                    if signal_at<next_free[name]:continue
                    pick=choose(model,ks,hold)
                    if pick:
                        mean,prob,key=pick
                        if not intraday_window(entry_at,exit_at,co,cc):
                            raise ValueError("Overnight or after-cutoff simulated holding")
                        rec={"source_identity":ident,"pattern":key,
                             "signal_at_ns":signal_at,"entry_expected_at_ns":entry_at,
                             "exit_expected_at_ns":exit_at,
                             "expected_gross_return":mean,
                             "prior_positive_frequency":prob,"net_return":None}
                        trades[name].append(rec)
                        decisions.append((name,rec))
                        next_free[name]=exit_at
                        matched=True
            status,entry,exit,ret=outcome(seq,i,hold)
            for name,rec in decisions:
                rec.update(status=status,entry_at_ns=entry_at if entry is not None else None,
                           exit_at_ns=exit_at if exit is not None else None,
                           entry_nano=entry,exit_nano=exit,gross_return=ret)
                counts[name+"_"+status]+=1
                # Unresolved position: no more modeled buys for this instrument today.
                if status=="unresolved_exit":next_free[name]=cc
            if status=="closed":
                for k in ks:add(delta,f"{hold}:{k}",ret,event,day,ident)
            else:
                counts["learning_"+status]+=1
        counts["matched_paths"]+=matched
    # End-of-day merge only; predictions for all instruments used prior state.
    for k,x in delta.items():
        r=adaptive.setdefault(k,{"n":0,"wins":0,"sum":0.0,"events":0,"days":[],"identities":[]})
        for field in ("n","wins","sum","events"):r[field]+=x[field]
        for field in ("days","identities"):
            r[field]=list(dict.fromkeys(r[field]+x[field]))[:2]
    return {"date":day,"phase":"discovery" if training else "replay",
            "counts":dict(counts),"events":events,"trades":trades,
            "state":adaptive,"coverage":"observed EQUS.MINI only; missing intervals unknown",
            "identity":"publisher/instrument IDs; dated ticker and corporate actions unverified",
            "actual_fills":False,"order_authorized":False,"costs":None,
            "holding_policy":"same_Eastern_date_exit_by_regular_close_no_overnight"}


def run(root,output,phase):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    source=files(root)
    dates=sessions()
    if len(dates)!=157:raise ValueError(f"Calendar count {len(dates)} differs from 157")
    config={"version":VERSION,"files":fingerprint(source),"dates":[d.isoformat() for d in dates],
            "discovery":100,"replay":57}
    config_file=output/"config.json"
    if config_file.exists():
        if json.loads(config_file.read_text())!=config:raise ValueError("Configuration changed")
    else:write_json_new(config_file,config)
    with sqlite3.connect(output/"run-lock.sqlite3",timeout=0) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        db=open_db(output/"archive.sqlite3")
        try:
            import_archive(db,source)
            adaptive={};frozen=None
            prior=dates[0]-timedelta(days=1)
            while session_hours(prior) is None:prior-=timedelta(days=1)
            for index,current in enumerate(dates):
                training=index<100
                if not training and phase=="discovery":break
                p=output/(current.isoformat()+".json")
                if p.exists():
                    record=json.loads(p.read_text())
                    if record["date"]!=current.isoformat():raise ValueError("Checkpoint mismatch")
                    adaptive=record["state"]
                else:
                    record=day_run(db,prior,current,adaptive,frozen,training)
                    write_json_new(p,record)
                    print(current,record["phase"],record["counts"],flush=True)
                if index==99:
                    frozen=json.loads(json.dumps(adaptive))
                    fp=output/"frozen-day100.json"
                    if not fp.exists():write_json_new(fp,frozen)
                    elif json.loads(fp.read_text())!=frozen:raise ValueError("Frozen model mismatch")
                prior=current
        finally:db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--phase",choices=("discovery","all"),default="discovery")
    a=p.parse_args()
    run(a.root,a.output,a.phase)


if __name__=="__main__":main()
