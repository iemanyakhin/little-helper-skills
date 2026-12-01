#!/usr/bin/env python3
"""Line-coverage summary for the skill scripts, standard library only.

Runs the unit tests (unittest discover) under a sys.settrace line tracer and prints,
for each Python script shipped in a skill, executed lines / executable lines.
"Executable lines" come from the compiled code objects (dis.findlinestarts), so the
numbers are close to, but not identical with, coverage.py. Code that only runs in a
subprocess (the CLI tests) is not traced, so `main()` functions read lower than they
are actually tested. Use it as a trend indicator, not a gate.

Usage: python3 scripts/coverage.py [--missing] [--json]
Exit code: the test run's (0 = tests passed).
"""

import argparse
import dis
import glob
import json
import os
import sys
import threading
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = sorted(os.path.realpath(p) for p in glob.glob(os.path.join(ROOT, ".agents", "skills", "*", "scripts", "*.py")))
TARGETS.append(os.path.realpath(os.path.join(ROOT, "scripts", "validate.py")))


def executable_lines(path):
    with open(path, encoding="utf-8") as fh:
        code = compile(fh.read(), path, "exec")
    lines, stack = set(), [code]
    while stack:
        co = stack.pop()
        lines.update(line for _, line in dis.findlinestarts(co) if line)
        stack.extend(c for c in co.co_consts if isinstance(c, types.CodeType))
    # Docstring-only lines and the module line 0 are not interesting.
    return lines


def compress(numbers):
    out, start, prev = [], None, None
    for n in sorted(numbers):
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(str(start) if start == prev else "%d-%d" % (start, prev))
            start = prev = n
    if start is not None:
        out.append(str(start) if start == prev else "%d-%d" % (start, prev))
    return ", ".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--missing", action="store_true", help="list line numbers that never ran")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = ap.parse_args(argv)

    wanted = set(TARGETS)
    hits = {p: set() for p in TARGETS}

    def local(frame, event, arg):
        if event == "line":
            hits[frame.f_code.co_filename].add(frame.f_lineno)
        return local

    def tracer(frame, event, arg):
        if frame.f_code.co_filename in wanted:
            hits[frame.f_code.co_filename].add(frame.f_lineno)
            return local
        return None

    os.chdir(ROOT)
    sys.path.insert(0, ROOT)
    devnull = open(os.devnull, "w")
    real_stdout = sys.stdout
    sys.settrace(tracer)  # before discovery, so module-level lines count too
    threading.settrace(tracer)
    try:
        suite = unittest.defaultTestLoader.discover(ROOT)
        sys.stdout = devnull  # scripts called in-process print their own output
        result = unittest.TextTestRunner(stream=devnull, verbosity=0).run(suite)
    finally:
        sys.settrace(None)
        threading.settrace(None)
        sys.stdout = real_stdout
        devnull.close()

    rows = []
    for path in TARGETS:
        exe = executable_lines(path)
        run = hits[path] & exe
        rows.append({"file": os.path.relpath(path, ROOT), "lines": len(exe), "covered": len(run),
                     "percent": round(100.0 * len(run) / len(exe), 1) if exe else 100.0,
                     "missing": compress(exe - run)})
    total_exe = sum(r["lines"] for r in rows)
    total_run = sum(r["covered"] for r in rows)
    summary = {"tests": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "skipped": len(result.skipped), "files": rows,
               "total_percent": round(100.0 * total_run / total_exe, 1) if total_exe else 100.0}
    if args.json:
        json.dump(summary, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print("%-72s %6s %6s %6s" % ("file (in-process line coverage)", "lines", "run", "%"))
        for r in rows:
            print("%-72s %6d %6d %5.1f%%" % (r["file"], r["lines"], r["covered"], r["percent"]))
            if args.missing and r["missing"]:
                print("    missing: " + r["missing"])
        print("%-72s %6d %6d %5.1f%%" % ("TOTAL", total_exe, total_run, summary["total_percent"]))
        print("tests: %d run, %d failures, %d errors, %d skipped (subprocess runs are not traced)"
              % (result.testsRun, len(result.failures), len(result.errors), len(result.skipped)))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
