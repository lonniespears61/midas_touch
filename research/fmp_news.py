"""Historical FMP market/news comparison; read-only archives, no orders.

A separately accepted archive and a locally verified dated identity manifest
are prerequisites. Recorded news coverage is not comprehensive market coverage.
No fabricated quotes, receipt times, costs, or missing-as-no-news labels.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from midas_core.atomic_output import write_json_new
from midas_core.cronkite_trigger_context import recorded_health, NEWS, CLAIMS
from midas_core.ben_news_learning import STATUSES
from midas_core.pattern_profit_learning import canonical_news_for_instrument
from research.fmp_historical import (sessions, paths_for, observations, segments,
                                      context_keys, turning_points, MINUTE)


def instant(ns):
    return datetime.fromtimestamp(ns//1000000000,timezone.utc)


def read_only(path):
    db=sqlite3.connect(Path(path).resolve(strict=True).as_uri()+"?mode=ro",uri=True)
    db.execute("PRAGMA query_only=ON")
    return db


class HistoricalNews:
    """Original source/ingestion clocks and caller-verified dated mapping."""
    def __init__(self,ledger,journal,config,mapping):
        self.ledger,self.journal=ledger,journal
        self.sources={}
        for row in config["sources"]:
            if row.get("enabled",True) is False:continue
            name=row["id"];interval=row.get("interval_seconds",180)
            if not isinstance(name,str) or not name or name=="manual" or name in self.sources or type(interval) is not int or interval<=0:
                raise ValueError("Invalid actual source configuration")
            self.sources[name]=max(180,interval)
        if not 1<=len(self.sources)<=128:raise ValueError("Bounded source scope required")
        source,cursor=ledger.execute("SELECT source,cursor FROM news_evidence_config WHERE singleton=1").fetchone()
        actual=journal.execute("PRAGMA database_list").fetchone()[2]
        if Path(source).resolve()!=Path(actual).resolve():
            raise ValueError("Journal identity does not match evidence ledger")
        self.cursor=cursor
        self.scope=sha256(json.dumps([source,config],sort_keys=True).encode()).hexdigest()
        self.mapping={}
        for row in mapping:
            key=(row["day"],row["source_identity"])
            if key in self.mapping or not all(isinstance(row[k],str) and row[k].strip() for k in ("symbol","evidence_id","day","source_identity")):
                raise ValueError("Invalid or ambiguous dated identity evidence")
            self.mapping[key]=row
        self.earliest=journal.execute("SELECT MIN(attempted) FROM poll_history").fetchone()[0]
        self.health_cache={}

    def context(self,day,ident,start_ns,at_ns):
        row=self.mapping.get((day,ident))
        if row is None:return None
        start,at=instant(start_ns),instant(at_ns)
        if not start<at or self.earliest is None or self.earliest>start.timestamp():return None
        if self.journal.execute("SELECT 1 FROM observations WHERE id>? LIMIT 1",(self.cursor,)).fetchone():return None
        key=(start_ns,at_ns)
        if key not in self.health_cache:
            self.health_cache[key]=recorded_health(self.journal,self.sources,start,at)[0]
        if self.health_cache[key]!="recent_success":return None
        try:
            events=canonical_news_for_instrument(self.ledger,row["symbol"],start,at,at,require_ingested=True)
        except (ValueError,TypeError,KeyError,sqlite3.Error):
            return None
        if any(e["payload"].get("source") not in self.sources or e["payload"].get("status") not in STATUSES for e in events):
            return None
        latest={}
        for e in events:
            story=e["story"]
            if story not in latest or (e["seen_at"],e["id"])>(latest[story]["seen_at"],latest[story]["id"]):latest[story]=e
        statuses={e["payload"]["status"] for e in latest.values()}
        bucket=lambda values: next(iter(values)) if len(values)==1 else "mixed" if values else "none"
        label="covered_no_event" if not events else "news:"+bucket(statuses&NEWS)+"|rumor:"+bucket(statuses&CLAIMS)
        if self.journal.execute("SELECT 1 FROM observations WHERE id>? LIMIT 1",(self.cursor,)).fetchone():return None
        return {"label":label,"scope":self.scope,"event_ids":sorted(e["id"] for e in events),
                "identity_evidence":row["evidence_id"]}


def samples(db,previous,current,news,counts):
    """One deterministic price-pattern representation per observed checkpoint."""
    day=current.isoformat()
    for identity,seq,pc,co,cc in paths_for(db,previous,current):
        prior,_,_,_=observations(seq,pc,co)
        if prior is None:continue
        ident=f"{identity[0]}:{identity[1]}"
        for a,b in segments(seq,co,cc):
            if b-a<2:continue
            marks=[seq[j][1] for j in range(a,b)]+[seq[b-1][4]]
            ends=turning_points(marks)
            for j in range(a+1,b):
                keys=context_keys(seq,j-1,prior)
                if not keys:continue
                stamp=seq[j][0]
                ctx=news.context(day,ident,pc,stamp)
                if ctx is None:
                    counts["unknown_context"]+=1;continue
                k=j-a;end=ends[k]
                value=(marks[end]-marks[k])/marks[k]
                counts[ctx["label"]]+=1
                yield {"pattern":keys[-1],"context":ctx,"day":day,"identity":ident,
                       "at_ns":stamp,"gross_wave_return":value,"wave_minutes":end-k}


def update(stats,key,row):
    item=stats.setdefault(key,dict(n=0,wins=0,sum=0.0,minutes=0,days=[],identities=[]))
    item["n"]+=1;item["wins"]+=row["gross_wave_return"]>0
    item["sum"]+=row["gross_wave_return"];item["minutes"]+=row["wave_minutes"]
    for field,value in (("days",row["day"]),("identities",row["identity"])):
        if len(item[field])<2 and value not in item[field]:item[field].append(value)


def keys(row):
    base=json.dumps([row["pattern"],row["context"]["scope"]],separators=(",",":"))
    joint=json.dumps([base,row["context"]["label"]],separators=(",",":"))
    return base,joint


def compare(model,row):
    base,joint=keys(row)
    result=[]
    for k in (base,joint):
        item=model.get(k)
        if not item or len(item["days"])<2 or len(item["identities"])<2:return None
        result.append(dict(probability=item["wins"]/item["n"],
                           expected_gross=item["sum"]/item["n"],expected_wave_minutes=item["minutes"]/item["n"]))
    actual=int(row["gross_wave_return"]>0)
    return dict(market=result[0],market_news=result[1],
                brier_improvement=(result[0]["probability"]-actual)**2-(result[1]["probability"]-actual)**2)


def study_day(db,previous,current,news,adaptive,frozen,training):
    counts=Counter();delta={};scores={"adaptive":Counter(),"frozen":Counter()}
    for row in samples(db,previous,current,news,counts):
        if not training:
            for name,model in (("adaptive",adaptive),("frozen",frozen)):
                score=compare(model,row)
                if score is None:scores[name]["unscored"]+=1
                else:
                    scores[name]["paired"]+=1
                    scores[name]["brier_improvement_sum"]+=score["brier_improvement"]
                    scores[name]["probability_change_sum"]+=score["market_news"]["probability"]-score["market"]["probability"]
                    scores[name]["expected_gross_change_sum"]+=score["market_news"]["expected_gross"]-score["market"]["expected_gross"]
                    scores[name]["expected_minutes_change_sum"]+=score["market_news"]["expected_wave_minutes"]-score["market"]["expected_wave_minutes"]
        for key in keys(row):update(delta,key,row)
    # Complete all same-day comparisons before adding a single outcome.
    for key,row in delta.items():
        item=adaptive.setdefault(key,dict(n=0,wins=0,sum=0.0,minutes=0,days=[],identities=[]))
        for field in ("n","wins","sum","minutes"):item[field]+=row[field]
        for field in ("days","identities"):item[field]=list(dict.fromkeys(item[field]+row[field]))[:2]
    return dict(date=current.isoformat(),training=training,coverage=dict(counts),
                scores={k:dict(v) for k,v in scores.items()},state=adaptive,
                financial_basis="hypothetical_gross_wave",actual_fills=False,
                calibrated_net_probability=False)


def run(archive,ledger,journal,config,mapping,output):
    from midas_core.session_calendar import session_hours
    from copy import deepcopy
    archive=Path(archive);output=Path(output)
    report=json.loads((archive/"load-report.json").read_text())
    if not report["all_sources_processed"] or not report["usable_rows"]:
        raise ValueError("Completed archive required; owner acceptance separate")
    dates=sessions()
    if len(dates)!=157:raise ValueError("Expected 100/57 calendar")
    if output.exists():raise ValueError("Use a new private news study output")
    output.mkdir(parents=True)
    with read_only(archive/"archive.sqlite3") as bars, read_only(ledger) as evidence, read_only(journal) as source:
        # Read transactions pin both source snapshots for this offline run.
        evidence.execute("BEGIN");source.execute("BEGIN")
        news=HistoricalNews(evidence,source,json.loads(Path(config).read_text()),
                            json.loads(Path(mapping).read_text()))
        from research.fmp_historical import bounds
        if news.earliest is None or news.earliest>=instant(bounds(dates[-1])[1]).timestamp():
            raise ValueError("Recorded news polling does not overlap the historical FMP archive")
        adaptive={};frozen=None
        previous=dates[0]-timedelta(days=1)
        while session_hours(previous) is None:previous-=timedelta(days=1)
        for i,current in enumerate(dates):
            record=study_day(bars,previous,current,news,adaptive,frozen,i<100)
            write_json_new(output/(current.isoformat()+".json"),record)
            if i==99:
                frozen=deepcopy(adaptive)
                write_json_new(output/"frozen-day100.json",frozen)
            previous=current


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("archive","ledger","journal","config","mapping","output"):
        p.add_argument("--"+name,required=True)
    run(**vars(p.parse_args()))


if __name__=="__main__":main()
