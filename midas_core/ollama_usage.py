"""Tracked, loopback-only structured classification for advisory Midas tasks."""
import json
import ctypes
import math
import os
import re
import sqlite3
import subprocess
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Ollama redirect refused")


def api(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request("http://127.0.0.1:11434/api/" + path, data=data,
                      headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), LocalOnly()).open(request, timeout=90) as response:
        return json.load(response)


def gpu_sample():
    """Board power and activity on GPU 0, including other processes."""
    try:
        result = subprocess.run(["nvidia-smi", "-i", "0", "--query-gpu=power.draw,utilization.gpu",
                                 "--format=csv,noheader,nounits"], capture_output=True,
                                timeout=3, check=True, text=True)
        watts, utilization = map(float, result.stdout.strip().split(","))
        return (watts if math.isfinite(watts) and watts >= 0 else None,
                utilization if 0 <= utilization <= 100 else None)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, None


def cpu_times():
    """Windows machine-wide idle and total scheduler ticks."""
    if os.name == "nt":
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel),
                                                ctypes.byref(user)):
            return idle.value, kernel.value + user.value
    return None


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def default_db():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "Midas" / "ollama_usage.sqlite3"


SCHEMA = """CREATE TABLE IF NOT EXISTS usage (
 id TEXT PRIMARY KEY, started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL,
 model TEXT NOT NULL, digest TEXT, agent TEXT NOT NULL, task TEXT NOT NULL,
 prompt_tokens INTEGER, output_tokens INTEGER, wall_seconds REAL, server_ns INTEGER,
 load_ns INTEGER, prompt_eval_ns INTEGER, eval_ns INTEGER, resident_bytes INTEGER,
 vram_bytes INTEGER, gpu_watts_before REAL, gpu_watts_after REAL, gpu_wh_est REAL,
 tariff_usd_kwh REAL, gpu_cost_usd_est REAL, api_cost_usd REAL NOT NULL DEFAULT 0,
 error_kind TEXT, quality_correct INTEGER
)"""


def classify(agent, task, model, instruction, text, labels, *, db=None, expected=None,
             tariff_usd_kwh=None):
    """Return (request ID, label or None). No prompts, answers or exceptions are logged."""
    for name in (agent, task, model):
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", name):
            raise ValueError("Use stable short identifiers")
    if not labels or len(set(labels)) != len(labels) or expected is not None and expected not in labels:
        raise ValueError("Invalid label set or reference")
    if tariff_usd_kwh is not None and (not math.isfinite(tariff_usd_kwh) or tariff_usd_kwh < 0):
        raise ValueError("Invalid electricity tariff")
    path = Path(db) if db is not None else default_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    call_id = uuid.uuid4().hex
    with closing(sqlite3.connect(path, timeout=15)) as conn:
        conn.execute(SCHEMA)
        conn.execute("""CREATE TABLE IF NOT EXISTS resource_sample (
            id TEXT PRIMARY KEY REFERENCES usage(id), cpu_system_pct REAL,
            gpu_pct_before REAL, gpu_pct_after REAL)""")
        with conn:
            conn.execute("""INSERT INTO usage(id, started, status, model, agent, task, tariff_usd_kwh)
                            VALUES (?, ?, 'started', ?, ?, ?, ?)""",
                         (call_id, utc_now(), model, agent, task, tariff_usd_kwh))
        fields = {}
        answer = None
        before = None
        gpu_before = gpu_after = None
        cpu_before = cpu_times()
        started = time.monotonic()
        try:
            installed = next((m for m in api("tags")["models"] if m["name"] == model), None)
            if not installed or installed.get("remote_model") or installed.get("remote_host") or "cloud" in model:
                raise ValueError("A local installed model is required")
            details = api("show", {"model": model})
            if (details.get("remote_model") or details.get("remote_host")
                    or "completion" not in details.get("capabilities", [])):
                raise ValueError("A local completion model is required")
            fields["digest"] = installed["digest"]
            before, gpu_before = gpu_sample()
            start_inference = time.monotonic()
            response = api("generate", {
                "model": model, "system": instruction, "prompt": text, "stream": False,
                "think": False, "keep_alive": "1m",
                "options": {"temperature": 0, "seed": 7, "num_ctx": 2048, "num_predict": 48},
                "format": {"type": "object", "properties": {"label": {"type": "string", "enum": labels}},
                           "required": ["label"], "additionalProperties": False}})
            fields["server_ns"] = response.get("total_duration")
            for col, key in (("prompt_tokens", "prompt_eval_count"), ("output_tokens", "eval_count"),
                             ("load_ns", "load_duration"), ("prompt_eval_ns", "prompt_eval_duration"),
                             ("eval_ns", "eval_duration")):
                fields[col] = response.get(key)
            if not response.get("done") or response.get("done_reason") == "length":
                raise ValueError("Incomplete response")
            obj = json.loads(response["response"])
            if not isinstance(obj, dict) or set(obj) != {"label"} or obj["label"] not in labels:
                raise ValueError("Invalid structured label")
            answer = obj["label"]
        except Exception as exc:
            fields["error_kind"] = type(exc).__name__
        finally:
            finished = time.monotonic()
            cpu_after = cpu_times()
            cpu_pct = None
            if cpu_before and cpu_after and cpu_after[1] > cpu_before[1]:
                cpu_pct = 100 * (1 - (cpu_after[0]-cpu_before[0]) / (cpu_after[1]-cpu_before[1]))
            if before is not None:
                after, gpu_after = gpu_sample()
                fields.update(gpu_watts_before=before, gpu_watts_after=after)
                if after is not None:
                    wh = (before + after) / 2 * (finished - start_inference) / 3600
                    fields.update(gpu_wh_est=wh, gpu_cost_usd_est=None if tariff_usd_kwh is None
                                  else wh * tariff_usd_kwh / 1000)
            try:
                resident = next((m for m in api("ps")["models"] if m["name"] == model), {})
                fields.update(resident_bytes=resident.get("size"), vram_bytes=resident.get("size_vram"))
            except Exception:
                # A failed residency probe must not erase a completed inference record.
                pass
            fields.update(finished=utc_now(), status="success" if answer is not None else "failed",
                          wall_seconds=finished-started, quality_correct=None if expected is None
                          else int(answer == expected))
            with conn:
                conn.execute("INSERT INTO resource_sample VALUES (?, ?, ?, ?)",
                             (call_id, cpu_pct, gpu_before, gpu_after))
                conn.execute("UPDATE usage SET " + ", ".join(k+"=?" for k in fields) + " WHERE id=?",
                             [*fields.values(), call_id])
    return call_id, answer
