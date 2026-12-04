"""Verify local WP2H compressed deliveries. This command has no provider client or decoder."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path, PureWindowsPath
from time import monotonic


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def component(name):
    return (isinstance(name, str) and name not in {"", ".", ".."}
            and name == PureWindowsPath(name).name and ":" not in name)


def inventory(directory, job_id):
    manifest = load(directory / "manifest.json")
    require(manifest["job_id"] == job_id, "Manifest job mismatch")
    files = {}
    for entry in manifest["files"]:
        name = entry["filename"]
        require(component(name) and name not in files and name != "manifest.json", "Invalid manifest filename")
        path = directory / name
        size = path.stat().st_size
        require(size == entry["size"], f"Size mismatch in {job_id}")
        sha = digest(path)
        require(entry["hash"] == "sha256:" + sha, f"SHA-256 mismatch in {job_id}")
        files[name] = (size, sha)
    require({p.name for p in directory.iterdir()} == set(files) | {"manifest.json"},
            f"Unlisted or missing files in {job_id}")
    metadata = load(directory / "metadata.json")
    require(metadata["job_id"] == job_id, "Metadata job mismatch")
    files["manifest.json"] = ((directory / "manifest.json").stat().st_size, digest(directory / "manifest.json"))
    return metadata["query"], files


def day_ns(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()) * 10**9


def verify(root, plan_path, spy_job, market_job):
    require(all(component(name) for name in (spy_job, market_job)) and spy_job != market_job,
            "Expected distinct local equity job folder names")
    plan = load(plan_path)
    state = load(root / "WP2H_OPRA_purchase_state.json")
    require(not state["pending"] and state["plan_sha256"] == digest(plan_path), "Pending or different plan")
    requests = {r["start"]: r for r in plan["requests"]}
    jobs = state["jobs"]
    require(len(requests) == len(plan["requests"]) == 67 and requests.keys() == jobs.keys(), "Session mismatch")
    directory = root / "raw" / "OPRA.PILLAR" / "WP2H"
    groups = {}
    for day, row in jobs.items():
        require(row.get("downloaded") is True, f"Incomplete download on {day}")
        require(component(row["id"]), "Invalid option job folder name")
        groups.setdefault(row["id"], []).append(day)
    require(set(groups) == {p.name for p in directory.iterdir() if p.is_dir()}, "Untracked or missing job")
    opra_bytes = opra_entries = 0
    for job_id, days in groups.items():
        days.sort()
        folder = directory / job_id
        query, files = inventory(folder, job_id)
        planned_symbols = {s for d in days for s in requests[d]["symbols"]}
        require(query["dataset"] == "OPRA.PILLAR" and query["schema"] == "cbbo-1m"
                and query["stype_in"] == "raw_symbol" and set(query["symbols"]) == planned_symbols
                and query["start"] == day_ns(days[0]) and query["end"] == day_ns(requests[days[-1]]["end"]),
                f"Request metadata differs in {job_id}")
        expected = {f"opra-pillar-{d.replace('-', '')}.cbbo-1m.dbn.zst" for d in days}
        require(expected == {n for n in files if n.endswith(".dbn.zst")}, f"Payload date mismatch in {job_id}")
        for d in days:
            saved = {Path(f["path"]).resolve(): (f["bytes"], f["sha256"]) for f in jobs[d]["files"]}
            require(saved == {folder / n: info for n, info in files.items()}, f"Ledger mismatch on {d}")
        opra_entries += len(files) - 1
        opra_bytes += sum(files[n][0] for n in expected)
    print(f"OPRA {len(groups)} jobs, {len(requests)} sessions, {opra_entries} manifest entries, "
          f"{opra_bytes} compressed payload bytes, {sum(len(r['symbols']) for r in requests.values())} contract-days")
    print("Ledger estimates total USD", sum(Decimal(str(v["estimate"])) for v in jobs.values()))
    equity = root / "data" / "raw" / "EQUS.MINI"
    for job_id, symbols, start, end, count in (
            (spy_job, ["SPY"], "2025-10-29", "2026-03-19", 96),
            (market_job, ["ALL_SYMBOLS"], "2026-07-29", "2026-10-31", 67)):
        query, files = inventory(equity / "WP2H" / job_id, job_id)
        require(query["symbols"] == symbols and query["schema"] == "ohlcv-1m" and query["dataset"] == "EQUS.MINI"
                and query["start"] == day_ns(start) and query["end"] == day_ns(end), "Equity metadata differs")
        payloads = [v[0] for name, v in files.items() if name.endswith(".dbn.zst")]
        require(len(payloads) == count, "Equity payload count differs")
        print(f"{job_id} {count} payloads, {len(files)-1} manifest entries, {sum(payloads)} compressed payload bytes")
    archive = equity / "ohlcv-1m" / "2026-03-19_2026-07-29.dbn.zst"
    receipt = load(archive.with_suffix(".zst.manifest.json"))
    require(archive.stat().st_size == receipt["file_size_bytes"] and digest(archive) == receipt["sha256"],
            "Prior archive receipt differs")
    print("Prior equity archive matches local receipt,", archive.stat().st_size, "compressed bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--spy-job", required=True, help="Local early SPY equity job folder name")
    parser.add_argument("--market-job", required=True, help="Local market-wide equity job folder name")
    args = parser.parse_args()
    started = monotonic()
    print("STARTING WP2H inventory", datetime.now(timezone.utc).isoformat(), flush=True)
    try:
        print("RUNNING metadata, manifest and compressed-byte checks", flush=True)
        verify(args.root.resolve(), args.plan, args.spy_job, args.market_job)
    except (ValueError, KeyError, TypeError, OSError) as error:
        print("RESULT FAILED", error)
        return 1
    finally:
        print("FINISHED", datetime.now(timezone.utc).isoformat(), f"{monotonic()-started:.1f}s")
    print("RESULT SUCCESS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
