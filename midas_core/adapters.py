"""Normalize existing agent outputs into the shared Midas evaluation record."""
import hashlib


def cronkite_records(observations, rules_version):
    rows=[]
    for item in observations:
        observation_id=f"cronkite:{item['observation_id']}"
        rows.append({
            "id":observation_id, "agent":"Cronkite",
            "type":"input" if item.get("destination")=="Carnac" else "rejection",
            "timestamp":item["observed_at"], "rules_version":rules_version,
            "input_ids":[], "story_id":item.get("story_id"),
            "destination":item.get("destination"), "status":item.get("status"),
            "freshness_age_hours":item.get("freshness_age_hours"),
            "affected_symbols":item.get("affected_symbols",[]),
        })
    return rows


def carnac_records(predictions):
    rows=[]
    for item in predictions:
        parents=[f"cronkite:{value}" for value in item.get("observation_ids",[]) if value is not None]
        rows.append({
            "id":item["prediction_id"], "agent":"Carnac", "type":"output",
            "timestamp":item.get("predicted_at") or item.get("created_at") or item["input_observed_at"],
            "rules_version":item["rules_version"],
            "input_ids":parents, "decision":item["decision"], "direction":item["direction"],
            "confidence":item["confidence"], "confidence_kind":item.get("confidence_kind", "heuristic_evidence_score"),
            "input_observed_at":item["input_observed_at"],
            "signal_age_seconds":item.get("signal_age_seconds"),
            "rule_ids":[r["rule_id"] for r in item.get("rules_fired",[])],
        })
    return rows


def jones_record(report, rules_version="jones-v2-boaz-candidates"):
    timestamps=[view["last_timestamp"] for view in report["timeframes"]]
    seed=f"{report['symbol']}|{report.get('source')}|{max(timestamps)}|{rules_version}"
    return {
        "id":"jones:"+hashlib.sha256(seed.encode()).hexdigest()[:20],
        "agent":"Mr. Jones", "type":"output", "timestamp":max(timestamps),
        "rules_version":rules_version, "input_ids":[],
        "symbol":report["symbol"], "timeframe_agreement":report["timeframe_agreement"],
        "timeframes":report["timeframes"],
    }

