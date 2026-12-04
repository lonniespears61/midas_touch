"""Exercise the inventory against disposable, invented delivery and billing records."""
import json
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from wp2h_inventory import component, day_ns, digest, inventory


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def delivery(folder, query, filenames):
    folder.mkdir(parents=True)
    write_json(folder / "metadata.json", {"job_id": folder.name, "query": query})
    for name in filenames:
        (folder / name).write_bytes(b"synthetic test bytes")
    entries = [{"filename": p.name, "size": p.stat().st_size, "hash": "sha256:" + digest(p)}
               for p in folder.iterdir()]
    write_json(folder / "manifest.json", {"job_id": folder.name, "files": entries})
    return [{"path": str(p), "bytes": p.stat().st_size, "sha256": digest(p)}
            for p in folder.iterdir()]


class InventoryTests(unittest.TestCase):
    def test_invalid_manifest_paths(self):
        for name in ("", "..", ".", "../file", "a/b", r"a\b", "C:relative"):
            with self.subTest(name=name):
                self.assertFalse(component(name))

    def test_detects_changed_payload_and_unlisted_files(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "fixture"
            delivery(folder, {}, ["one.dbn.zst"])
            (folder / "extra").touch()
            with self.assertRaisesRegex(ValueError, "Unlisted"):
                inventory(folder, folder.name)
            (folder / "extra").unlink()
            (folder / "one.dbn.zst").write_bytes(b"X" * len(b"synthetic test bytes"))
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                inventory(folder, folder.name)

    def test_complete_synthetic_inventory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(68)]
            requests = [{"start": str(day), "end": str(end), "symbols": ["TEST"]}
                        for day, end in zip(dates, dates[1:])]
            plan = root / "plan.json"
            write_json(plan, {"requests": requests})
            folder = root / "raw/OPRA.PILLAR/WP2H/test-options"
            files = delivery(folder, {"start": day_ns(str(dates[0])), "end": day_ns(str(dates[-1])),
                             "symbols": ["TEST"], "dataset": "OPRA.PILLAR", "schema": "cbbo-1m",
                             "stype_in": "raw_symbol"},
                             [f"opra-pillar-{day:%Y%m%d}.cbbo-1m.dbn.zst" for day in dates[:-1]])
            jobs = {r["start"]: {"downloaded": True, "id": folder.name, "estimate": 0, "files": files}
                    for r in requests}
            write_json(root / "WP2H_OPRA_purchase_state.json",
                       {"pending": False, "plan_sha256": digest(plan), "jobs": jobs})
            equity = root / "data/raw/EQUS.MINI"
            for job, symbol, start, end, count in (
                ("test-spy", "SPY", "2025-10-29", "2026-03-19", 96),
                ("test-market", "ALL_SYMBOLS", "2026-07-29", "2026-10-31", 67),
            ):
                delivery(equity / "WP2H" / job,
                         {"symbols": [symbol], "schema": "ohlcv-1m", "dataset": "EQUS.MINI",
                          "start": day_ns(start), "end": day_ns(end)},
                         [f"fixture-{i}.dbn.zst" for i in range(count)])
            archive = equity / "ohlcv-1m/2026-03-19_2026-07-29.dbn.zst"
            archive.parent.mkdir()
            archive.write_bytes(b"synthetic archive")
            write_json(archive.with_suffix(".zst.manifest.json"),
                       {"file_size_bytes": archive.stat().st_size, "sha256": digest(archive)})
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("wp2h_inventory.py")), str(root),
                 str(plan), "--spy-job", "test-spy", "--market-job", "test-market"],
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("RESULT SUCCESS", result.stdout)
