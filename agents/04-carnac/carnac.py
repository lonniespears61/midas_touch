"""Carnac: transparent, context-guarded hypotheses from Cronkite candidates."""
import argparse
import hashlib
import json
import re
from datetime import datetime,timezone
from pathlib import Path
NEGATION=re.compile(r"\b(no|not|never|deny|denies|denied|refute|refutes|refuted|false|fake|without|unlikely)\b",re.I)
def contains(text,term): return term.casefold() in text.casefold()
def affirmed_matches(text,terms):
    results=[]; folded=text.casefold()
    for term in terms:
        start=folded.find(term.casefold())
        while start>=0:
            if not NEGATION.search(text[max(0,start-55):start]): results.append(term); break
            start=folded.find(term.casefold(),start+len(term))
    return results
def prediction_id(record,version):
    return hashlib.sha256(f"{record.get('story_id')}|{record.get('content_hash')}|{version}".encode()).hexdigest()[:20]
def predict(record,rules):
    text=(record.get("title","")+" "+record.get("excerpt","")).strip(); fired=[]
    symbols=list(record.get("affected_symbols") or [])
    for rule in rules["direction_rules"]:
        matched=affirmed_matches(text,rule["terms"]); required=rule.get("required_terms",[])
        if matched and len(affirmed_matches(text,required))==len(required):
            fired.append({"rule_id":rule["id"],"direction":rule["direction"],"matched_terms":matched,"reason":rule["reason"]})
            if rule.get("symbol") and rule["symbol"] not in symbols:
                symbols.append(rule["symbol"])
    directions=sorted({x["direction"] for x in fired}); systemic=affirmed_matches(text,rules["systemic_terms"])
    if systemic and "SPY" not in symbols:symbols.append("SPY")
    if not fired: direction,decision,explanation="no prediction","no prediction","No approved, affirmed directional rule matched."
    elif len(directions)>1: direction,decision,explanation="no prediction","no prediction","Approved rules conflict; Carnac does not break the tie."
    elif not symbols: direction,decision,explanation="no prediction","no prediction","Directional language matched, but no affected symbol or systemic pathway was identified."
    else: direction,decision,explanation=directions[0],"prediction","; ".join(x["reason"] for x in fired)
    official=record.get("status")=="official"
    confidence=min(rules["review_confidence_cap"],max(0,35+(15 if official else 0)+(10 if symbols else 0)+min(20,10*len(fired))-(10 if record.get("status")=="unverified" else 0)))
    if decision!="prediction":confidence=0
    age=record.get("freshness_age_hours"); high=affirmed_matches(text,rules["high_impact_terms"])
    invalidation=[] if decision!="prediction" else ["Credible correction, retraction or debunking changes the underlying fact.","A newer development reverses the event pathway.","The expected transmission channel fails within the stated horizon."]
    if decision=="prediction" and record.get("status")=="unverified":
        invalidation.insert(0,"The claim is not confirmed by a credible independent or official source.")
    return {"prediction_id":prediction_id(record,rules["version"]),"rules_version":rules["version"],
        "story_id":record.get("story_id"),"observation_id":record.get("observation_id"),
        "observation_ids":record.get("observation_ids",[record.get("observation_id")]),"input_record_count":record.get("record_count",1),
        "title":record.get("title"),"source_name":record.get("source_name"),"source_status":record.get("status"),
        **({"steady_band_percent":rules["steady_band_percent"]} if "steady_band_percent" in rules else {}),
        "symbols":sorted(set(symbols)),"decision":decision,"direction":direction,
        "magnitude":"unknown" if decision!="prediction" else "low" if direction=="hold steady" else "high" if high else "medium",
        "horizon":"unknown" if decision!="prediction" else "minutes-to-hours" if age is not None and age<=3 else "same-session-to-3-sessions",
        "confidence":confidence,"confidence_kind":"heuristic_evidence_score_not_probability",
        "systemic_terms":systemic,"rules_fired":fired,"explanation":explanation,
        "invalidation_conditions":invalidation,"input_published_at":record.get("published_at"),
        "input_observed_at":record.get("observed_at"),"predicted_at":record.get("prediction_created_at") or record.get("observed_at"),
        "signal_age_seconds":record.get("signal_age_seconds")}

def run(input_path,output_dir,rules_path):
    rules=json.loads(Path(rules_path).read_text(encoding="utf-8")); records=[json.loads(x) for x in Path(input_path).read_text(encoding="utf-8").splitlines() if x.strip()]
    grouped={}
    for record in (x for x in records if x.get("destination")=="Carnac"):
        grouped.setdefault(record.get("story_id") or record.get("content_hash") or record.get("url"),[]).append(record)
    consolidated=[]
    for group in grouped.values():
        primary=dict(max(group,key=lambda x:x.get("observed_at") or ""))
        primary["affected_symbols"]=sorted({s for x in group for s in (x.get("affected_symbols") or [])})
        primary["source_name"]="; ".join(sorted({x.get("source_name","unknown") for x in group}))
        primary["observation_ids"]=sorted({x.get("observation_id") for x in group if x.get("observation_id") is not None})
        primary["record_count"]=len(group); primary["prediction_created_at"]=datetime.now(timezone.utc).isoformat()
        observed=primary.get("observed_at")
        if observed:
            start=datetime.fromisoformat(observed.replace("Z","+00:00")); primary["signal_age_seconds"]=max(0,(datetime.now(timezone.utc)-start.astimezone(timezone.utc)).total_seconds())
        consolidated.append(primary)
    predictions=[predict(x,rules) for x in consolidated]; output_dir=Path(output_dir); output_dir.mkdir(parents=True,exist_ok=True)
    (output_dir/"predictions.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in predictions),encoding="utf-8")
    lines=["# Carnac first review","","Predictions are hypotheses, not trades. Confidence is a heuristic evidence score, not a probability.",""]
    for p in predictions: lines += [f"## {p['title']}","",f"- Decision: {p['decision']}",f"- Symbols: {', '.join(p['symbols']) or 'not determined'}",f"- Direction: {p['direction']} | magnitude: {p['magnitude']} | horizon: {p['horizon']}",f"- Heuristic evidence score: {p['confidence']}",f"- Explanation: {p['explanation']}",""]
    (output_dir/"review.md").write_text("\n".join(lines),encoding="utf-8"); return predictions
def main():
    base=Path(__file__).resolve().parent; parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--input",type=Path,required=True); parser.add_argument("--output",type=Path,default=base/"runtime"); parser.add_argument("--rules",type=Path,default=base/"rules.json")
    args=parser.parse_args(); predictions=run(args.input,args.output,args.rules); print(f"{len(predictions)} Carnac results; review: {args.output/'review.md'}")
if __name__=="__main__":main()
