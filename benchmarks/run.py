#!/usr/bin/env python3
"""Run the skill benchmarks (standard library only).

Usage:
  python3 benchmarks/run.py                 # full run (~8 s on a MacBook Air M3)
  python3 benchmarks/run.py --quick         # fewer repeats (~4 s), used in CI
  python3 benchmarks/run.py --json out.json # also write every number as JSON
  python3 benchmarks/run.py --only resolve,context

Benchmarks: resolve (in-process latency per expression, cold CLI start),
check_weekdays (1 MB RU/EN text throughput, typical answers), validate (this repo's
skills, 500 generated skills), context (estimated tokens per skill vs agentskills.io
guidance). Prints Markdown tables; see benchmarks/RESULTS.md for reference numbers.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks import bench_check_weekdays, bench_resolve, bench_validate, context_cost  # noqa: E402
from benchmarks.common import machine_info  # noqa: E402

BENCHES = [
    ("resolve", bench_resolve),
    ("check_weekdays", bench_check_weekdays),
    ("validate", bench_validate),
    ("context", context_cost),
]


def row(*cells):
    return "| " + " | ".join(str(c) for c in cells) + " |"


def fmt_ms(v):
    return "%.3f" % v if v < 1 else ("%.1f" % v if v < 100 else "%.0f" % v)


def report(results):
    out = []
    m = results["machine"]
    out.append("Machine: %s, %s (%s cores, %s GB), %s, %s" % (
        m["os"], m["cpu"], m["cpu_count"], m["memory_gb"], m["python"], m["date"]))
    out.append("Mode: %s; total %.1f s" % ("quick" if results["quick"] else "full", results["elapsed_s"]))
    timing = [row("benchmark", "n", "p50 ms", "p95 ms", "max ms", "notes"), row(*["---"] * 6)]

    def add(name, s, note=""):
        timing.append(row(name, s["n"], fmt_ms(s["p50_ms"]), fmt_ms(s["p95_ms"]), fmt_ms(s["max_ms"]), note))

    r = results.get("resolve")
    if r:
        ip = r["in_process"]
        add("resolve: one expression, in-process", ip, "%d examples x %d" % (ip["examples"], ip["repeats"]))
        add("resolve: CLI cold start (1 expr)", r["cli"], "subprocess wall time")
        add("python -c pass (reference)", r["cli"]["python_startup"], "interpreter start only")
    c = results.get("check_weekdays")
    if c:
        b = c["bulk_1mb"]
        add("check_weekdays: 1 MB RU/EN text", b, "%.2f MB/s median; %d/%d pairs found"
            % (b["mb_per_s_median"], b["pairs_found"], b["pairs_inserted"]))
        t = c["typical_answers"]
        add("check_weekdays: typical answer", t, "%d answers, ~%d bytes each" % (t["answers"], t["avg_answer_bytes"]))
    v = results.get("validate")
    if v:
        add("validate: all %d repo skills + wiring" % v["repo_skills"]["skills"], v["repo_skills"])
        g = v["generated_500"]
        add("validate: 500 generated skills", g, "%.2f ms/skill" % g["per_skill_ms"])
    out.append("")
    out.extend(timing)

    ctx = results.get("context")
    if ctx:
        out.append("")
        out.append("Context cost, estimated tokens (%s); guidance: metadata ~%d, body < %d"
                   % (ctx["estimate"], ctx["guidance"]["metadata_tokens"], ctx["guidance"]["body_tokens"]))
        out.append("")
        out.append(row("skill", "metadata", "body", "body lines", "largest resource", "tokens"))
        out.append(row(*["---"] * 6))
        for s in ctx["skills"]:
            lr = s["largest_resource"] or {"file": "-", "tokens": 0}
            out.append(row(s["skill"], s["metadata_tokens"], s["body_tokens"], s["body_lines"], lr["file"], lr["tokens"]))
        out.append(row("all skills (startup)", ctx["total_metadata_tokens"], "", "", "", ""))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the skill benchmarks.")
    ap.add_argument("--quick", action="store_true", help="fewer repeats (CI); numbers are noisier")
    ap.add_argument("--json", metavar="PATH", help="write all results as JSON to PATH")
    ap.add_argument("--only", help="comma-separated subset: " + ",".join(n for n, _ in BENCHES))
    args = ap.parse_args(argv)
    selected = [n for n, _ in BENCHES]
    if args.only:
        selected = [s.strip() for s in args.only.split(",") if s.strip()]
        unknown = set(selected) - {n for n, _ in BENCHES}
        if unknown:
            ap.error("unknown benchmark(s): %s" % ", ".join(sorted(unknown)))
    results = {"machine": machine_info(), "quick": args.quick}
    t0 = time.perf_counter()
    for name, module in BENCHES:
        if name in selected:
            sys.stderr.write("running %s...\n" % name)
            results[name] = module.run(quick=args.quick)
    results["elapsed_s"] = round(time.perf_counter() - t0, 2)
    print(report(results))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
