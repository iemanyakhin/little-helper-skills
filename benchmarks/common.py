"""Shared helpers for the benchmarks (standard library only)."""

import datetime
import importlib.util
import os
import platform
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".agents", "skills")
TEMPORAL = os.path.join(SKILLS, "temporal-extract-compute")
RESOLVE = os.path.join(TEMPORAL, "scripts", "resolve.py")
CHECK_WEEKDAYS = os.path.join(TEMPORAL, "scripts", "check_weekdays.py")
EXAMPLES = os.path.join(TEMPORAL, "assets", "examples.jsonl")
SKILL_VALIDATE = os.path.join(SKILLS, "cross-agent-skill-packaging", "scripts", "validate.py")
REPO_VALIDATE = os.path.join(ROOT, "scripts", "validate.py")

_MODULES = {}


def load(path):
    if path not in _MODULES:
        name = "lhs_bench_" + os.path.splitext(os.path.basename(path))[0]
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULES[path] = module
    return _MODULES[path]


def now_ns():
    return time.perf_counter_ns()


def percentile(values, pct):
    """Linear interpolation between closest ranks (like numpy's default)."""
    if not values:
        return float("nan")
    data = sorted(values)
    k = (len(data) - 1) * pct / 100.0
    lo = int(k)
    hi = min(lo + 1, len(data) - 1)
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


def summarize(samples_s):
    """Seconds -> summary dict in milliseconds."""
    ms = [s * 1000.0 for s in samples_s]
    return {
        "n": len(ms),
        "p50_ms": round(percentile(ms, 50), 4),
        "p95_ms": round(percentile(ms, 95), 4),
        "p99_ms": round(percentile(ms, 99), 4),
        "min_ms": round(min(ms), 4),
        "max_ms": round(max(ms), 4),
        "mean_ms": round(sum(ms) / len(ms), 4),
    }


def cpu_name():
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=5)
            name = out.stdout.decode().strip()
            if name:
                return name
        if os.path.exists("/proc/cpuinfo"):
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.lower().startswith(("model name", "hardware", "cpu model")):
                        return line.split(":", 1)[1].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return platform.processor() or platform.machine() or "unknown"


def memory_gb():
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=5)
            return round(int(out.stdout.decode().strip()) / 2 ** 30, 1)
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        return round(int(line.split()[1]) / 2 ** 20, 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def machine_info():
    if sys.platform == "darwin":
        os_name = "macOS %s" % (platform.mac_ver()[0] or platform.release())
    else:
        os_name = "%s %s" % (platform.system(), platform.release())
    return {
        "os": os_name,
        "arch": platform.machine(),
        "cpu": cpu_name(),
        "cpu_count": os.cpu_count(),
        "memory_gb": memory_gb(),
        "python": "%s %s" % (platform.python_implementation(), platform.python_version()),
        "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
