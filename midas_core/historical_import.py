"""Convert normalized historical exports into monthly replay packets.

Provider-specific DBN decoding and timestamp provenance must be verified upstream.
No broker, network, model inference or reserved data access occurs here.
"""
import argparse
import csv
import json
from pathlib import Path
from datetime import date
from midas_core.paper_session import stamp, ET

def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def build_packet(config, bars, quotes, stories):
    dates = config["trading_dates"]
    if not dates or dates != sorted(set(dates)) or len({date.fromisoformat(d).strftime("%Y-%m") for d in dates}) != 1:
        raise ValueError("Register unique chronological dates in one month")
    sessions = {d: {"session": d, "symbol": "SPY", "bars": [], "quotes": [], "stories": []} for d in dates}
    for kind, rows, clock, numeric in (
        ("bars", bars, "timestamp", ("open", "high", "low", "close", "volume")),
        ("quotes", quotes, "timestamp", ("bid", "ask", "bid_size", "ask_size")),
        ("stories", stories, "observed_at", ())):
        for raw in rows:
            row = dict(raw)
            day = stamp(row[clock]).astimezone(ET).date().isoformat()
            if day not in sessions:
                raise ValueError("Input row outside registered dates")
            for field in numeric:
                row[field] = float(row[field])
                if not __import__("math").isfinite(row[field]):
                    raise ValueError("Nonfinite historical value")
            if kind == "quotes":
                row["delay_minutes"] = int(row["delay_minutes"])
            if kind != "stories":
                if stamp(row["available_at"]) < stamp(row["timestamp"]):
                    raise ValueError("Availability precedes event")
            elif stamp(row["observed_at"]) < stamp(row["published_at"]):
                raise ValueError("Observation precedes publication")
            sessions[day][kind].append(row)
    # Coverage must be explicitly reviewed, not inferred from row presence.
    packet = {**config, "sessions": list(sessions.values())}
    return packet

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "bars", "quotes", "stories", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    packet = build_packet(config, read_rows(args.bars), read_rows(args.quotes), read_rows(args.stories))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(packet, stream, indent=2, allow_nan=False)

if __name__ == "__main__":
    main()
