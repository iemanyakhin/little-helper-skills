"""resolve.py latency: in-process per-expression calls and cold CLI start."""

import json
import subprocess
import sys

from benchmarks.common import EXAMPLES, RESOLVE, load, now_ns, summarize

CLI_PAYLOAD = json.dumps({"kind": "weekday", "weekday": "thu", "which": "next", "part_of_day": "afternoon"})


def load_cases():
    with open(EXAMPLES, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def in_process(repeats):
    """Every example x `repeats`, timed one call at a time (after one warm-up pass)."""
    resolve = load(RESOLVE).resolve
    cases = load_cases()
    for c in cases:  # warm-up: imports, zoneinfo cache, regex compilation
        resolve(c["expr"], c["now"], c["tz"], c.get("prefs"))
    samples, by_kind = [], {}
    for _ in range(repeats):
        for c in cases:
            t0 = now_ns()
            resolve(c["expr"], c["now"], c["tz"], c.get("prefs"))
            dt = (now_ns() - t0) / 1e9
            samples.append(dt)
            by_kind.setdefault(c["expr"]["kind"], []).append(dt)
    out = summarize(samples)
    out["examples"] = len(cases)
    out["repeats"] = repeats
    out["by_kind"] = {k: summarize(v) for k, v in sorted(by_kind.items())}
    return out


def _spawn(args, stdin=None):
    t0 = now_ns()
    proc = subprocess.run(args, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    dt = (now_ns() - t0) / 1e9
    if proc.returncode != 0:
        raise RuntimeError("%s failed: %s" % (args, proc.stderr.decode()))
    return dt


def cli(repeats):
    """Wall time of `python3 resolve.py` for one expression, plus bare interpreter start for reference."""
    args = [sys.executable, RESOLVE, "--now", "2026-12-01T09:48:00+03:00", "--tz", "Europe/Moscow"]
    payload = CLI_PAYLOAD.encode()
    _spawn(args, payload)  # warm the OS file cache
    samples = [_spawn(args, payload) for _ in range(repeats)]
    baseline = [_spawn([sys.executable, "-c", "pass"]) for _ in range(repeats)]
    out = summarize(samples)
    out["python_startup"] = summarize(baseline)
    return out


def run(quick=False):
    return {
        "in_process": in_process(20 if quick else 200),
        "cli": cli(10 if quick else 40),
    }
