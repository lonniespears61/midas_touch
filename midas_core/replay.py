"""Build a validated replay record from Cronkite, Carnac and Jones outputs."""
import argparse
import json
from pathlib import Path

from midas_core.adapters import carnac_records, cronkite_records, jones_record
from midas_core.evaluation import validate_records


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def build(cronkite_history, carnac_predictions, jones_reports, cronkite_rules_version):
    records=cronkite_records(cronkite_history,cronkite_rules_version)
    records.extend(carnac_records(carnac_predictions))
    records.extend(jones_record(report) for report in jones_reports)
    validate_records(records)
    return records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cronkite",type=Path,required=True)
    parser.add_argument("--carnac",type=Path,required=True)
    parser.add_argument("--jones",type=Path,action="append",required=True)
    parser.add_argument("--cronkite-rules-version",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    reports=[json.loads(path.read_text(encoding="utf-8")) for path in args.jones]
    records=build(read_jsonl(args.cronkite),read_jsonl(args.carnac),reports,args.cronkite_rules_version)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text("".join(json.dumps(row,ensure_ascii=False)+"\n" for row in records),encoding="utf-8")
    print(f"{len(records)} validated evaluation records: {args.output}")


if __name__=="__main__": main()

