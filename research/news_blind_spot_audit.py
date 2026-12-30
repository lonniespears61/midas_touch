"""Run the retrospective blind-spot audit on a private reviewed manifest."""
import argparse
from contextlib import closing
import json
import os
import tempfile
from pathlib import Path
import sqlite3

from midas_core.blind_spot_learning import news_case, review, search_plan, replay_leads


def run(manifest, journal=None, previous=None):
    previous = previous or {}
    observations = list(previous.get("observations", [])) + list(manifest.get("observations", []))
    corrections = list(previous.get("corrections", [])) + list(manifest.get("corrections", []))
    news = manifest.get("news_cases", [])
    cases = []
    if news:
        if journal is None:
            raise ValueError("News review requires actual local Cronkite journal")
        path = Path(journal).resolve(strict=True)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            cases = [news_case(db, case) for case in news]
    observations.extend(r for case in cases for r in case["observations"])
    replay = [replay_leads(
        json.loads(Path(r["path"]).read_text(encoding="utf-8")),r["strategy"],r["forward_start"])
        for r in manifest.get("replay_reviews",[])]
    return dict(news=cases, observations=observations, corrections=corrections, replay_reviews=replay,
                blind_spots=review(observations,corrections),
                retrospective_searches=[search_plan(m) for m in manifest.get("missed_moves",[])],
                historical_forecasts_changed=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Last private completed review checkpoint")
    parser.add_argument("--output", type=Path, required=True, help="New private review checkpoint; never overwrite")
    args=parser.parse_args()
    previous=json.loads(args.previous.read_text(encoding="utf-8")) if args.previous else None
    content=json.dumps(run(json.loads(args.manifest.read_text(encoding="utf-8-sig")),args.journal,previous),indent=2)
    # Create a standalone checkpoint through an atomic hard link, refusing to
    # overwrite any previous review even if the same daily job runs twice.
    target=args.output.resolve()
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(content+"\n")
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(tmp,target)
    finally:
        tmp.unlink()
    print("Daily blind-spot review saved.")


if __name__=="__main__":
    main()
