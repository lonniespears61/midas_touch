"""Offline cross-symbol runner discovery and replay. Never submits orders."""
import argparse
from collections import defaultdict, Counter
from datetime import date, timedelta
import json
import math
from pathlib import Path
import sqlite3
from itertools import islice

from midas_core.session_calendar import session_hours
from midas_core.atomic_output import write_json_new

VERSION = "fmp-historical-v5"
RESEARCH_FEATURES = "momentum-first-v1"
MINUTE = 60_000_000_000
SCALES = (2, 5, 10, 20)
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


BATCH_SIZE = 50000
FIELDS = ("publisher_id","instrument_id","ts_event","open","high","low","close","volume")
MAX_I64 = 2**63-1


def open_db(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS bars(
      publisher INTEGER NOT NULL, instrument INTEGER NOT NULL, t INTEGER NOT NULL,
      o INTEGER NOT NULL, h INTEGER NOT NULL, l INTEGER NOT NULL,
      c INTEGER NOT NULL, v INTEGER NOT NULL,
      PRIMARY KEY(publisher,instrument,t)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS load_cursor(
      path TEXT PRIMARY KEY, identity TEXT NOT NULL,
      ordinal INTEGER NOT NULL, complete INTEGER NOT NULL,
      counts TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS quarantine(
      path TEXT NOT NULL, ordinal INTEGER NOT NULL, reason TEXT NOT NULL,
      record_json TEXT NOT NULL, PRIMARY KEY(path,ordinal,reason));
    CREATE TABLE IF NOT EXISTS conflicted(
      publisher INTEGER, instrument INTEGER, t INTEGER,
      PRIMARY KEY(publisher,instrument,t)) WITHOUT ROWID;
    CREATE INDEX IF NOT EXISTS bars_time ON bars(t);
    """)
    return db


def reject_reason(row):
    """Local record validation; never coerce questionable values into bars."""
    p,i,t,o,h,l,c,v=row
    if any(x < -MAX_I64-1 or x > MAX_I64 for x in row):
        return "integer_out_of_storage_range"
    if p<=0 or i<=0:return "invalid_identity"
    if t<=0 or t%MINUTE:return "off_minute_timestamp"
    if max(o,h,l,c)>=MAX_I64:return "undefined_price"
    if min(o,h,l,c)<=0:return "nonpositive_price"
    if l>min(o,c):return "low_above_open_or_close"
    if h<max(o,c):return "high_below_open_or_close"
    if v<=0:return "nonpositive_volume"
    return None


def quarantine(db,path,ordinal,reason,row):
    db.execute("INSERT INTO quarantine VALUES (?,?,?,?)",
               (path,ordinal,reason,json.dumps(row,separators=(",",":"))))


def save_batch(db,path,identity,cursor,batch,counts):
    """Rows, quarantine, conflict tombstones and cursor commit atomically."""
    totals=Counter(counts)
    with db:
        for ordinal,row in enumerate(batch,cursor+1):
            totals["scanned"]+=1
            reason=reject_reason(row)
            if reason:
                quarantine(db,path,ordinal,reason,row)
                totals["rejected"]+=1;totals["reason:"+reason]+=1
                continue
            key=row[:3]
            if db.execute("SELECT 1 FROM conflicted WHERE publisher=? AND instrument=? AND t=?",key).fetchone():
                quarantine(db,path,ordinal,"previous_conflict",row)
                totals["conflict_records"]+=1
                continue
            # Fast path: new records use one INSERT and no separate lookup.
            result=db.execute("INSERT OR IGNORE INTO bars VALUES (?,?,?,?,?,?,?,?)",row)
            if result.rowcount:
                totals["inserted"]+=1
                continue
            prior=db.execute("SELECT * FROM bars WHERE publisher=? AND instrument=? AND t=?",key).fetchone()
            if prior==row:
                totals["identical_duplicates"]+=1
                continue
            # Neither side of a contradictory overlap is trusted. Tombstone
            # prevents a third occurrence from silently reintroducing it.
            quarantine(db,path,ordinal,"conflicting_incoming",row)
            quarantine(db,path,ordinal,"conflicting_prior",prior)
            db.execute("INSERT INTO conflicted VALUES (?,?,?)",key)
            db.execute("DELETE FROM bars WHERE publisher=? AND instrument=? AND t=?",key)
            totals["conflict_records"]+=1;totals["removed_prior"]+=1
        cursor+=len(batch)
        db.execute("""INSERT INTO load_cursor VALUES (?,?,?,?,?)
            ON CONFLICT(path) DO UPDATE SET ordinal=excluded.ordinal,
            counts=excluded.counts""",
            (path,identity,cursor,0,json.dumps(totals,sort_keys=True)))
    return cursor,totals


def load_records(db,path,identity,records,batch_size=BATCH_SIZE):
    """Consume a streaming decoder, resume committed prefix without reinserting.

    Compressed files may require decoding the prefix on resume. No previous
    committed record is revalidated or rewritten. Decoder/schema failures
    stop; the last committed batch survives.
    """
    old=db.execute("SELECT identity,ordinal,complete,counts FROM load_cursor WHERE path=?",(path,)).fetchone()
    if old and old[0]!=identity:raise ValueError("Archive changed; new output required")
    if old and old[2]:return json.loads(old[3])
    cursor=old[1] if old else 0
    counts=Counter(json.loads(old[3])) if old else Counter()
    iterator=iter(records)
    for _ in range(cursor):
        try:next(iterator)
        except StopIteration:raise ValueError("Archive shorter than committed cursor") from None
    while True:
        batch=list(islice(iterator,batch_size))
        if not batch:break
        cursor,counts=save_batch(db,path,identity,cursor,batch,counts)
        if cursor % (20*batch_size)==0:
            print("Load checkpoint",Path(path).name,"scanned",cursor,
                  "rejected",counts["rejected"],"conflicts",counts["conflict_records"],flush=True)
    if not cursor:raise ValueError("Source contains no OHLCV records")
    with db:
        db.execute("UPDATE load_cursor SET complete=1 WHERE path=?",(path,))
    return dict(counts)


def decoded_records(store):
    for r in store:
        if not all(hasattr(r,k) for k in FIELDS):
            raise ValueError("Expected OHLCV records only; systemic schema failure")
        yield tuple(int(getattr(r,k)) for k in FIELDS)


def import_archive(db,paths):
    import databento as d
    for p in paths:
        path=str(p.resolve())
        identity=json.dumps(fingerprint([p])[0],sort_keys=True)
        old=db.execute("SELECT identity,complete FROM load_cursor WHERE path=?",(path,)).fetchone()
        if old and old[0]!=identity:raise ValueError("Archive changed; new output required")
        if old and old[1]:continue
        counts=load_records(db,path,identity,decoded_records(d.DBNStore.from_file(p)))
        if identity!=json.dumps(fingerprint([p])[0],sort_keys=True):
            raise ValueError("Source changed during import; do not use output")
        print("Source complete",p.name,counts,flush=True)


def coverage_report(db,dates):
    """Observed counts only. Sparse trades are not proof of complete coverage."""
    sources=[];totals=Counter()
    for path,ordinal,complete,counts in db.execute(
            "SELECT path,ordinal,complete,counts FROM load_cursor ORDER BY path"):
        c=json.loads(counts);totals.update(c)
        sources.append({"source":Path(path).name,"scanned":ordinal,
                        "complete":bool(complete),"counts":c})
    days=[]
    prior=dates[0]-timedelta(days=1)
    while session_hours(prior) is None:prior-=timedelta(days=1)
    for day in dates:
        _,pc=bounds(prior);co,cc=bounds(day)
        close_count=db.execute("SELECT COUNT(*) FROM bars WHERE t=?",(pc-MINUTE,)).fetchone()[0]
        extended=db.execute("SELECT COUNT(*),COUNT(DISTINCT t) FROM bars WHERE t>=? AND t<?",(pc,co)).fetchone()
        core=db.execute("SELECT COUNT(*),COUNT(DISTINCT t) FROM bars WHERE t>=? AND t<?",(co,cc)).fetchone()
        days.append({"date":day.isoformat(),"prior_close_proxy_rows":close_count,
            "extended_rows":extended[0],"extended_observed_minutes":extended[1],
            "extended_calendar_minutes":(co-pc)//MINUTE,
            "core_rows":core[0],"core_observed_minutes":core[1],
            "core_expected_minutes":(cc-co)//MINUTE})
        prior=day
    usable=db.execute("SELECT COUNT(*) FROM bars").fetchone()[0]
    conflicted=db.execute("SELECT COUNT(*) FROM conflicted").fetchone()[0]
    quarantined=db.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    if usable!=totals["inserted"]-totals["removed_prior"]:
        raise ValueError("Loaded row accounting mismatch")
    if totals["scanned"]!=sum(totals[k] for k in
            ("inserted","rejected","identical_duplicates","conflict_records")):
        raise ValueError("Source record accounting mismatch")
    if quarantined!=totals["rejected"]+totals["conflict_records"]+totals["removed_prior"]:
        raise ValueError("Quarantine accounting mismatch")
    return {"version":VERSION,"source_files":sources,"totals":dict(totals),
            "usable_rows":usable,"quarantined_rows":quarantined,
            "conflicted_keys":conflicted,"sessions":days,
            "all_sources_processed":bool(sources) and all(s["complete"] for s in sources),
            "coverage_verified":False,"dated_symbol_mapping_verified":False,
            "note":"Observed trade bars only; gaps and excluded records are not zero activity."}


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
        volume=band(100*(r[5]/vbase-1)) if vbase>0 else "unknown"
        spread=band((max(x[2] for x in window)-min(x[3] for x in window))*10000/old)
        gap=band((r[4]-prior)*10000/prior)
        # Time relative to session not ticker; raw shape and combined clues.
        out.extend((f"{n}|{shape}",f"{n}|{change}|{volume}|{spread}|{gap}"))
    # Independent price/volume features; no catalyst or country assumption.
    # Volume is observed trade volume, not order-book pressure.
    for n in (1,*SCALES):
        if i<n:continue
        w=seq[i-n:i+1]
        if any(b[0]-a[0]!=MINUTE for a,b in zip(w,w[1:])):continue
        old=w[0][4];price=r[4]
        change=band(10000*(price-old)/old)
        high=max(x[2] for x in w)
        retreat=band(10000*(price-high)/high)
        prior_volume=sum(x[5] for x in w[:-1])/n
        vol=band(100*(r[5]/prior_volume-1)) if prior_volume>0 else "unknown"
        loc=band(100*(2*price-r[2]-r[3])/(r[2]-r[3])) if r[2]>r[3] else 0
        out.extend((f"momentum:{n}|{change}|{vol}",
                    f"exhaustion:{n}|{change}|{retreat}|{vol}|{loc}"))
        if n>=2:
            previous=w[-2][4]
            first=(previous-old)/old/(n-1)
            last=(price-previous)/previous
            accel=band(10000*(last-first))
            out.append(f"acceleration:{n}|{change}|{accel}|{vol}")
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
    """Prefix-only decision points, regardless of future observations."""
    for i,r in enumerate(seq):
        t=r[0]
        if pc<=t<cc and intraday_window(t+MINUTE,t+2*MINUTE,co,cc):
            ks=clues(seq,i,prior)
            if ks:yield i,ks


def context_keys(seq,i,prior,entry=None,peak=None):
    keys=clues(seq,i,prior)
    if not keys:return []
    if entry is not None:
        price=seq[i][4]
        gain=band((price-entry)*10000/entry)
        retreat=band((price-peak)*10000/peak)
        keys=[f"{k}|position:{gain}:{retreat}" for k in keys]+keys
    return keys


def add(stats,key,ret,event,day,identity):
    r=stats.setdefault(key,{"n":0,"wins":0,"sum":0.0,"events":0,"days":[],
                            "identities":[]})
    r["n"]+=1;r["wins"]+=ret>0;r["sum"]+=ret;r["events"]+=bool(event)
    if len(r["days"])<2 and day not in r["days"]:r["days"].append(day)
    if len(r["identities"])<2 and identity not in r["identities"]:r["identities"].append(identity)


def feedback_basis(feedback,key):
    """Completed episodes take precedence; abstained paths are a distinct label."""
    for basis, cohort in (("simulated_episode_gross","patterns"),
                          ("entry_timing_wave","entry_timing"),
                          ("abstained_path_wave","abstentions"),
                          ("actual_position_continuation_wave","hold_timing")):
        row=(feedback or {}).get(cohort,{}).get(key)
        if row and row["n"]>0 and len(row["days"])>=2 and (
                cohort=="patterns" or len(row["identities"])>=2):
            return basis,row
    return "price_wave",None


def choose(stats,keys,action,feedback=None):
    options=[]
    for k in keys:
        key=f"{action}:{k}";r=stats.get(key)
        if (r and len(r["days"])>=2 and len(r["identities"])>=2
                and (action!="entry" or r["events"]>0)):
            options.append((r["sum"]/r["n"],r["wins"]/r["n"],key))
    # Prefer observed simulated episode evidence when supported across days.
    # The wave fallback and the episode frequency are distinct targets.
    episode_options=[]
    if feedback:
        for p in options:
            _,q=feedback_basis(feedback,p[2])
            if q is not None:
                episode_options.append((q["sum"]/q["n"],q["wins"]/q["n"],p[2]))
            else:
                episode_options.append(p)
        options=episode_options
    # Compare only states with a positive signed historical wave expectation.
    # Wilson lower score is a conservative ranking heuristic, NOT a
    # calibrated probability: overlapping bars are dependent observations.
    options = [p for p in options if p[0] > 0]
    if not options:return None
    def rank(p):
        _,episode = feedback_basis(feedback,p[2])
        n = episode["n"] if episode is not None else stats[p[2]]["n"]
        q = p[1]
        z = 1.96
        lower = (q + z*z/(2*n) - z*math.sqrt(q*(1-q)/n + z*z/(4*n*n))) / (1+z*z/n)
        return (lower, p[0], "position:" in p[2], n, p[2])
    return max(options,key=rank)


def segments(seq,co,cc):
    """Same-day contiguous trade-minute segments; never bridge missing data."""
    a=None
    for i,r in enumerate(seq):
        valid=intraday_window(r[0],r[0]+MINUTE,co,cc)
        if not valid or (a is not None and r[0]-seq[i-1][0]!=MINUTE):
            if a is not None:yield a,i
            a=None
        if valid and a is None:a=i
    if a is not None:yield a,len(seq)


def turning_points(marks):
    """Next observed directional-run endpoint for every mark, in O(n).

    A flat stretch inherits the next direction. Downward runs produce
    negative targets, upward runs positive ones; no fixed elapsed time.
    The endpoint is a hindsight label, never a replay feature.
    """
    ends=list(range(len(marks)))
    direction=0
    for i in range(len(marks)-2,-1,-1):
        move=(marks[i+1]>marks[i])-(marks[i+1]<marks[i])
        if move==0 or move==direction:
            ends[i]=ends[i+1]
        else:
            ends[i]=i+1
            direction=move
    return ends


def discover(seq,pc,co,cc,prior,delta,event,day,ident):
    """Learn signed variable-length continuation from observed price waves.

    Record best same-day gross window per contiguous segment and local
    trough-to-peak opportunities, subject to a completed prefix before
    entry. All comparable observations, including falling/flat waves and
    non-event paths, contribute signed continuation targets. No fixed
    holding timer, no intrabar high/low order, no bridge across gaps.
    """
    windows={}
    for a,b in segments(seq,co,cc):
        if b-a<2:continue
        marks=[seq[j][1] for j in range(a,b)]
        clocks=[seq[j][0] for j in range(a,b)]
        # Last observed close is a proxy mark, not an assumed execution.
        marks.append(seq[b-1][4]);clocks.append(seq[b-1][0]+MINUTE)
        ends=turning_points(marks)
        low=None;peak=None
        best_global=None
        for j in range(a,b):
            k=j-a
            entry=marks[k];entry_at=clocks[k]
            if j>a:
                ks=context_keys(seq,j-1,prior)
                if ks and intraday_window(entry_at,clocks[k+1],co,cc):
                    end=ends[k]
                    ret=(marks[end]-entry)/entry
                    for key in ks:add(delta,"entry:"+key,ret,event,day,ident)
                    # Best attainable entry must itself have a usable prefix.
                    if low is None or entry<low:low=entry;peak=entry
                    if end>k and ret>0 and (k==1 or
                            marks[k]<=marks[k-1] or ends[k-1]!=end):
                        windows[(entry_at,clocks[end])]=ret
                    # Best gross opportunity across local reversals, too.
            if low is None:continue
            peak=max(peak,seq[j][4])
            if j+1<b:
                immediate=marks[k+1];end=ends[k+1]
                incremental=(marks[end]-immediate)/immediate
                for key in context_keys(seq,j,prior,low,peak):
                    add(delta,"hold:"+key,incremental,event,day,ident)
        # Scan for the best actionable trough-to-later-peak pair separately.
        low_idx=None
        for k,price in enumerate(marks):
            if low_idx is not None and price>marks[low_idx]:
                ret=price/marks[low_idx]-1
                if best_global is None or ret>best_global[0]:
                    best_global=(ret,clocks[low_idx],clocks[k])
            j=a+k
            if j<b and j>a and context_keys(seq,j-1,prior):
                if low_idx is None or price<marks[low_idx]:low_idx=k
        if best_global:
            ret,entry_at,exit_at=best_global
            windows[(entry_at,exit_at)]=ret
    return [{"entry_at_ns":entry,"exit_at_ns":exit,"gross_return":ret}
            for (entry,exit),ret in sorted(windows.items())]


def replay(seq,pc,co,cc,prior,model,ident,feedback=None,decision_log=None):
    """State machine: entry and each hold/sell decision use completed bars only.

    Orders are hypothetical next-minute open marks. A missing next minute
    produces an unresolved event, never a fabricated trade. No fixed horizon.
    """
    records=[];pending=None;position=None;blocked=False;last=None
    for i,r in enumerate(seq):
        t,o,h,l,c,v=r
        if not intraday_window(t,t+MINUTE,co,cc):continue
        if last is not None and t-last!=MINUTE:
            if position is not None:
                position.update(status="unresolved_exit",gross_return=None)
                records.append(position);position=None;blocked=True
            elif pending is not None:
                pending.update(status="unresolved_entry",gross_return=None)
                records.append(pending);pending=None
        last=t
        if blocked:continue
        if pending is not None:
            if pending["entry_expected_at_ns"]!=t:
                pending.update(status="unresolved_entry",gross_return=None)
                records.append(pending);pending=None
            else:
                position=pending;pending=None
                position.update(entry_at_ns=t,entry_nano=o,peak_nano=o,hold_decisions=[])
        if position is not None and position.get("sell_expected_at_ns") is not None:
            if position["sell_expected_at_ns"]!=t:raise ValueError("Unexpected exit clock")
            position.update(status="closed",exit_at_ns=t,exit_nano=o,
                            gross_return=(o-position["entry_nano"])/position["entry_nano"])
            if not intraday_window(position["entry_at_ns"],t,co,cc):
                raise ValueError("Invalid simulated holding")
            records.append(position);position=None
        if position is not None:
            position["peak_nano"]=max(position["peak_nano"],c)
            # Mandatory liquidation uses last regular bar close proxy, not
            # a discretionary time horizon or proof of execution.
            if t+MINUTE==cc:
                position.update(status="closed",exit_at_ns=cc,exit_nano=c,
                    exit_reason="mandatory_regular_close",
                    gross_return=(c-position["entry_nano"])/position["entry_nano"])
                records.append(position);position=None;continue
            keys=context_keys(seq,i,prior,position["entry_nano"],position["peak_nano"])
            hold=choose(model,keys,"hold",feedback)
            # Unknown/nonpositive incremental evidence favors exit, not a
            # fabricated holding time. Research choice, not production rule.
            keep=hold is not None and hold[0]>0
            if decision_log is not None:
                decision_log.append({"at_ns":t+MINUTE,"action":"hold" if keep else "sell",
                                     "keys":["hold:"+k for k in keys]})
            position["hold_decisions"].append({"at_ns":t+MINUTE,
                "action":"hold" if keep else "sell","rule":hold[2] if hold else None,
                "expected_incremental_gross":hold[0] if hold else None})
            if not keep:
                position["sell_expected_at_ns"]=t+MINUTE
                position["exit_reason"]="nonpositive_or_unknown_continuation"
            continue
        if not intraday_window(t+MINUTE,t+2*MINUTE,co,cc):continue
        keys=context_keys(seq,i,prior)
        pick=choose(model,keys,"entry",feedback)
        if decision_log is not None:
            decision_log.append({"at_ns":t+MINUTE,"action":"buy" if pick and pick[0]>0 else "wait",
                                 "keys":["entry:"+k for k in keys]})
        if pick and pick[0]>0:
            pending={"source_identity":ident,"pattern":pick[2],
                "signal_at_ns":t+MINUTE,"entry_expected_at_ns":t+MINUTE,
                "expected_price_wave_gross":model[pick[2]]["sum"]/model[pick[2]]["n"],
                "prior_positive_wave_frequency":model[pick[2]]["wins"]/model[pick[2]]["n"],
                "ranking_expected_gross":pick[0],"ranking_positive_frequency":pick[1],
                "ranking_basis":feedback_basis(feedback,pick[2])[0],
                "net_return":None}
    if pending is not None:
        pending.update(status="unresolved_entry",gross_return=None);records.append(pending)
    if position is not None:
        position.update(status="unresolved_exit",gross_return=None);records.append(position)
    return records


def evaluate_path(records, windows):
    """Score hypothetical completed trades and unmatched hindsight windows.
    Windows overlap and are not additive profits or executable fills.
    Unknown costs remain unknown; wave frequency is not trade probability.
    """
    counts=Counter()
    closed=[]
    for rec in records:
        if rec["status"]!="closed":
            counts["unresolved"]+=1
            continue
        closed.append(rec)
        gross=rec["gross_return"]
        counts["gross_wins" if gross>0 else "gross_losses" if gross<0 else "gross_flat"]+=1
        counts["net_unknown"]+=1
    missed=[]
    for w in windows:
        if not any(r["entry_at_ns"]<w["exit_at_ns"] and
                   r["exit_at_ns"]>w["entry_at_ns"] for r in closed):
            missed.append(w)
    return {"counts":dict(counts),"gross_return_sum":sum(r["gross_return"] for r in closed),
            "net_return":None,"unmatched_hindsight_windows":missed,
            "unresolved_overlap_possible":bool(counts["unresolved"])}


def timing_feedback(seq,co,cc,decisions,day,ident,cohorts):
    """Grade alternative decisions only after the day, at observed wave endpoints.

    The immediate mark and later endpoint must be in one contiguous segment.
    Positive/negative/flat labels describe a price-wave alternative, not an
    executable trade, fixed holding period, or optimal hindsight strategy.
    """
    observed={}
    for a,b in segments(seq,co,cc):
        if b-a<2:continue
        marks=[seq[j][1] for j in range(a,b)]
        clocks=[seq[j][0] for j in range(a,b)]
        marks.append(seq[b-1][4]);clocks.append(seq[b-1][0]+MINUTE)
        ends=turning_points(marks)
        for i in range(len(marks)-1):
            observed[clocks[i]]=(marks[ends[i]]-marks[i])/marks[i]
    counts=Counter()
    for d in decisions:
        action=d["action"]
        # Buy episodes already have separate realized-in-replay feedback.
        if action=="buy":continue
        if d["at_ns"] not in observed:
            counts["unknown_"+action]+=1
            continue
        value=observed[d["at_ns"]]
        outcome="positive" if value>0 else "negative" if value<0 else "flat"
        counts[action+"_"+outcome]+=1
        cohort="entry_timing" if action=="wait" else "hold_timing"
        for key in set(d["keys"]):
            add(cohorts[cohort],key,value,False,day,ident)
    return dict(counts)


def day_run(db,previous,current,adaptive,frozen,training,feedback=None):
    from midas_core.ben_learning import fmp_replay_feedback
    feedback=feedback or {}
    day=current.isoformat()
    delta={};abstentions={};timing={"entry_timing":{},"hold_timing":{}};events=[];trades={"adaptive":[],"frozen":[]};windows=[]
    counts=Counter()
    evaluations={"adaptive":[],"frozen":[]}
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
        path_records={};decisions={}
        if not training:
            for name,model in (("adaptive",adaptive),("frozen",frozen)):
                decisions[name]=[]
                records=replay(seq,pc,co,cc,prior,model,ident,feedback if name=="adaptive" else None,decisions[name])
                path_records[name]=records
                trades[name].extend(records)
                counts[name+"_matched_paths"]+=bool(records)
                for rec in records:counts[name+"_"+rec["status"]]+=1
        path_delta={}
        found=discover(seq,pc,co,cc,prior,path_delta,event,day,ident)
        # Entire paths with no simulated entries are unambiguous abstentions.
        # Do not interpret unresolved entries or partially traded paths as such.
        for key,row in path_delta.items():
            targets=[delta]
            if not training and not path_records["adaptive"] and key.startswith("entry:"):
                targets.append(abstentions)
            for target in targets:
                dest=target.setdefault(key,dict(n=0,wins=0,sum=0.0,events=0,days=[],identities=[]))
                for field in ("n","wins","sum","events"):
                    dest[field]+=row[field]
                for field in ("days","identities"):
                    dest[field]=list(dict.fromkeys(dest[field]+row[field]))[:2]
        counts["observed_oracle_windows"]+=len(found)
        if not training:
            for name,records in path_records.items():
                result=evaluate_path(records,found)
                grades=timing_feedback(seq,co,cc,decisions[name],day,ident,
                    timing if name=="adaptive" else {"entry_timing":{},"hold_timing":{}})
                evaluations[name].append(dict(result,source_identity=ident,timing=grades))
        if event:
            windows.extend(dict(w,source_identity=ident) for w in found)
    # Neither model observes any current-day labels before its decisions.
    for k,x in delta.items():
        r=adaptive.setdefault(k,{"n":0,"wins":0,"sum":0.0,"events":0,"days":[],"identities":[]})
        for field in ("n","wins","sum","events"):r[field]+=x[field]
        for field in ("days","identities"):
            r[field]=list(dict.fromkeys(r[field]+x[field]))[:2]
    if not training:
        feedback=fmp_replay_feedback(feedback,day=day,trades=trades["adaptive"],evaluations=evaluations["adaptive"],abstentions=abstentions,timing=timing)
    return {"date":day,"phase":"discovery" if training else "replay",
            "research_features":RESEARCH_FEATURES,"news_required":False,
            "ben_feedback":feedback,
            "counts":dict(counts),"events":events,"oracle_windows_on_event_paths":windows,
            "trades":trades,"state":adaptive,"trade_evaluations":evaluations,
            "coverage":"observed EQUS.MINI only; missing intervals unknown",
            "identity":"publisher/instrument IDs; dated ticker and corporate actions unverified",
            "actual_fills":False,"order_authorized":False,"costs":None,
            "holding_policy":"conditional_continuation_same_Eastern_date_exit_by_regular_close"}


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
            report_path=output/"load-report.json"
            if report_path.exists():
                report=json.loads(report_path.read_text())
            else:
                report=coverage_report(db,dates)
                write_json_new(report_path,report)
            if not report["all_sources_processed"] or not report["usable_rows"]:
                raise ValueError("No completed usable archive load")
            print("Load complete; usable rows",report["usable_rows"],
                  "quarantined rows",report["quarantined_rows"],flush=True)
            if phase=="load":return
            adaptive={};frozen=None;feedback={}
            prior=dates[0]-timedelta(days=1)
            while session_hours(prior) is None:prior-=timedelta(days=1)
            for index,current in enumerate(dates):
                training=index<100
                if not training and phase=="discovery":break
                p=output/(current.isoformat()+".json")
                if p.exists():
                    record=json.loads(p.read_text())
                    if record["date"]!=current.isoformat():raise ValueError("Checkpoint mismatch")
                    if "ben_feedback" not in record or record.get("research_features")!=RESEARCH_FEATURES:
                        raise ValueError("Incompatible research checkpoint; preserve previous results and use separate research output")
                    adaptive=record["state"];feedback=record["ben_feedback"]
                else:
                    record=day_run(db,prior,current,adaptive,frozen,training,feedback)
                    feedback=record["ben_feedback"]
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
    p.add_argument("--phase",choices=("load","discovery","all"),default="load")
    a=p.parse_args()
    run(a.root,a.output,a.phase)


if __name__=="__main__":main()
