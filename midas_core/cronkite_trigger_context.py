"""Connect actual Cronkite credibility labels to existing Pi/Ben context.

Only the recorded, authorized journal is covered. A successful poll is not
proof of comprehensive feed or market news coverage. No sentiment or price
direction is inferred from a headline, source, or credibility status.
"""
import json
from pathlib import Path
import sqlite3
from copy import deepcopy

from midas_core.ben_news_learning import NewsEvidence,STATUSES
from midas_core.pattern_profit_learning import Conditions,canonical_news_observations
from midas_core.trade_opportunity import VerifiedQuote,FRESH,_id
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc

VERSION="cronkite-credibility.v1"
MAX_SOURCES=128
NEWS=frozenset(("official","reported","independently corroborated"))
CLAIMS=frozenset(("unverified","disputed","debunked"))


def _bucket(values):
    return next(iter(values)) if len(values)==1 else "mixed" if values else "none"


def recorded_health(source,sources,start,as_of):
    """Shared recorded polling coverage at the original decision clock."""
    receipts=[]
    healthy=True
    stamp=as_of.timestamp()
    begin=start.timestamp()
    for ident,interval in sorted(sources.items()):
        row=source.execute("""SELECT attempted,finished,state FROM poll_history
            WHERE source=? AND attempted<=? ORDER BY attempted DESC LIMIT 1""",
            (ident,stamp)).fetchone()
        if row is None:
            healthy=False
            continue
        attempted,finished,state=row
        # Poll that finished after this observation was still in progress
        # then. Do not backdate its success.
        if (finished is None or not attempted<=finished<=stamp
                or state!="ok" or stamp-finished>interval):
            healthy=False
        # Verify the entire requested interval, not merely current health.
        anchor=source.execute("""SELECT attempted,finished,state FROM poll_history
            WHERE source=? AND attempted<=? ORDER BY attempted DESC LIMIT 1""",
            (ident,begin)).fetchone()
        if anchor is None or anchor[1] is None or not anchor[0]<=anchor[1]<=begin or anchor[2]!="ok" or begin-anchor[1]>interval:
            healthy=False
        else:
            prior=anchor[1]
            receipts.append([ident,*anchor])
            for a,f,state_at in source.execute("""SELECT attempted,finished,state FROM poll_history
                WHERE source=? AND attempted>? AND attempted<=? ORDER BY attempted""",
                (ident,anchor[0],stamp)):
                if f is None or not a<=f<=stamp or state_at!="ok" or f-prior>interval:
                    healthy=False
                    break
                receipts.append([ident,a,f,state_at])
                prior=f
            if stamp-prior>interval:
                healthy=False
        if finished is not None and attempted<=finished<=stamp:
            receipts.append([ident,attempted,finished,state])
        else:
            receipts.append([ident,attempted,None,"unknown_at_clock"])
    return ("recent_success" if healthy else "degraded"),receipts


class CronkiteTriggerContext:
    """Read-only callbacks for the existing pattern-learning service.

    The explicit config must be the independently verified actual Cronkite
    source config, not an assumed source list. Scope is recorded journal
    coverage, NOT complete external news coverage. A no-recorded-event
    classification requires recent successful polls of configured sources.
    Known relevant events can still be learned during degraded source health;
    the health label keeps those conditions separate from healthy samples.

    No provider calls, writes, new collection, or broker access.
    """
    def __init__(self,evidence,config):
        if not isinstance(evidence,NewsEvidence):
            raise ValueError("Existing verified Cronkite consumer required")
        if not isinstance(config,dict) or not isinstance(config.get("sources"),list):
            raise ValueError("Actual verified Cronkite source configuration required")
        sources={}
        for row in config["sources"]:
            if not isinstance(row,dict):
                raise ValueError("Invalid source definition")
            if row.get("enabled",True) is False:
                continue
            ident=row.get("id")
            interval=row.get("interval_seconds",180)
            if (not isinstance(ident,str) or not ident.strip() or ident=="manual"
                    or ident in sources or type(interval) is not int or interval<=0):
                raise ValueError("Invalid or duplicate monitored source")
            sources[ident]=max(180,interval)
        if not 1<=len(sources)<=MAX_SOURCES:
            raise ValueError("Bounded actual source scope required")
        self.evidence=evidence
        self.db=evidence.db
        self.source=evidence.source
        self.sources=sources
        # Separate source configurations and journal identities rather than
        # pooling different watchlists. Private path is hashed, never emitted.
        journal=self.db.execute("SELECT source FROM news_evidence_config WHERE singleton=1").fetchone()[0]
        self.scope="cronkite-recorded:"+_id([VERSION,journal,config])
        self.cache_key=None
        self.cache_value=(None,None)

    @classmethod
    def from_config(cls,evidence,path):
        return cls(evidence,json.loads(Path(path).read_text(encoding="utf-8-sig")))

    def _health(self,start,as_of):
        return recorded_health(self.source,self.sources,start,as_of)

    def _read(self,reference,start,as_of):
        if not isinstance(reference,VerifiedQuote):
            raise ValueError("Verified quote required")
        start,as_of=utc(start),utc(as_of)
        if (not start<reference.event_at<=reference.available_at<=as_of
                or as_of>reference.event_at+FRESH
                or as_of>utc(self.evidence.ledger.clock())):
            return None,None
        # Retained, append-only source journal must have been consumed.
        # A pending row could change the relevant cohort; no invented absence.
        cursor=self.db.execute("SELECT cursor FROM news_evidence_config WHERE singleton=1").fetchone()[0]
        if self.source.execute("SELECT 1 FROM observations WHERE id>? LIMIT 1",(cursor,)).fetchone():
            return None,None
        canonical=canonical_news_observations(self.db,reference,start,as_of,as_of,
                                              require_ingested=True)
        if any(row["payload"].get("source") not in self.sources
               or row["payload"].get("status") not in STATUSES for row in canonical):
            return None,None
        health,receipts=self._health(start,as_of)
        if not canonical and health!="recent_success":
            return None,None
        # Recheck append-only cursor after reading receipts; a racing source
        # append must not be interpreted as a complete recorded cohort.
        if self.source.execute("SELECT 1 FROM observations WHERE id>? LIMIT 1",(cursor,)).fetchone():
            return None,None
        # A newer distinct version of the same story supersedes its earlier
        # credibility state for classification; both remain in the evidence.
        latest={}
        for row in canonical:
            key=row["story"]
            if key not in latest or (row["seen_at"],row["id"])>(latest[key]["seen_at"],latest[key]["id"]):
                latest[key]=row
        statuses={row["payload"]["status"] for row in latest.values()}
        labels=(("news",_bucket(statuses&NEWS)),
                ("rumor",_bucket(statuses&CLAIMS)),
                ("source_health",health),("recorded_scope",self.scope))
        ids=sorted(row["id"] for row in canonical)
        evidence_id=_id([VERSION,self.scope,_iso(start),_iso(reference.event_at),
                         _iso(as_of),ids,receipts])
        coverage=dict(scope=self.scope,coverage_id=evidence_id,start=start,
                      through=as_of,available_at=as_of,event_ids=ids)
        conditions=Conditions(VERSION,labels,
                    tuple([evidence_id]+[_id([self.scope,row["id"],row["version"]])
                                         for row in canonical]),reference.evidence_id,as_of)
        if len(ids)>255:
            return None,None
        return coverage,conditions

    def _pair(self,reference,start,as_of):
        # Coverage and Conditions must describe the same snapshot, even if
        # a new source observation arrives between the two callback calls.
        key=(_id(reference.record()),_iso(start),_iso(as_of))
        if key!=self.cache_key:
            try:
                self.cache_value=self._read(reference,start,as_of)
            except (ValueError,TypeError,KeyError,IndexError,sqlite3.Error):
                self.cache_value=(None,None)
            self.cache_key=key
        return self.cache_value

    def coverage(self,reference,start,as_of):
        return deepcopy(self._pair(reference,start,as_of)[0])

    def conditions(self,reference,start,as_of):
        return self._pair(reference,start,as_of)[1]
