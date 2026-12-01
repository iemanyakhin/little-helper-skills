"""Shared paths and helpers for the test suite (standard library only)."""

import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".agents", "skills")
TEMPORAL = os.path.join(SKILLS, "temporal-extract-compute")
PACKAGING = os.path.join(SKILLS, "cross-agent-skill-packaging")
RESOLVE = os.path.join(TEMPORAL, "scripts", "resolve.py")
CHECK_WEEKDAYS = os.path.join(TEMPORAL, "scripts", "check_weekdays.py")
SKILL_VALIDATE = os.path.join(PACKAGING, "scripts", "validate.py")
REPO_VALIDATE = os.path.join(ROOT, "scripts", "validate.py")
INSTALL = os.path.join(PACKAGING, "scripts", "install.sh")
EXAMPLES = os.path.join(TEMPORAL, "assets", "examples.jsonl")
SKILL_NAMES = sorted(n for n in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md")))

_CACHE = {}


def load(path, name=None):
    """Import a script by path once and return the module."""
    if path not in _CACHE:
        name = name or "lhs_" + os.path.splitext(os.path.basename(path))[0]
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CACHE[path] = module
    return _CACHE[path]


def run(args, stdin=None, env=None, cwd=None, timeout=60):
    """Run a command; return (exit code, stdout text, stderr text)."""
    if isinstance(stdin, str):
        stdin = stdin.encode("utf-8")
    proc = subprocess.run(args, input=stdin, env=env, cwd=cwd, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


def run_py(script, *args, **kw):
    return run([sys.executable, script] + list(args), **kw)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()
