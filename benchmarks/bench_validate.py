"""validate.py speed: this repository's skills and a generated set of 500 skills."""

import os
import shutil
import tempfile

from benchmarks.common import REPO_VALIDATE, SKILL_VALIDATE, SKILLS, load, now_ns, summarize

SKILL_TEMPLATE = """---
name: {name}
description: Generated skill number {i} for benchmarking the validator. It does nothing useful. Use when benchmarking.
license: MIT
metadata:
  author: bench
  version: "0.0.{i}"
---

# Generated skill {i}

{lines}
See [the guide](references/guide.md) and run `scripts/tool.py`.
"""


def all_skills(validator, repo):
    t0 = now_ns()
    results = [validator.validate_skill(p) for p in validator.find_skills(SKILLS)]
    problems = repo.repo_checks()
    dt = (now_ns() - t0) / 1e9
    if any(r["errors"] for r in results) or problems:
        raise RuntimeError("repository skills are not clean")
    return dt


def generate(base, count):
    body_line = "Step text with a little detail so the body is not trivially short. " * 2
    for i in range(count):
        name = "gen-skill-%04d" % i
        path = os.path.join(base, name)
        os.makedirs(os.path.join(path, "references"))
        os.makedirs(os.path.join(path, "scripts"))
        with open(os.path.join(path, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(SKILL_TEMPLATE.format(name=name, i=i, lines="\n".join([body_line] * 60)))
        with open(os.path.join(path, "references", "guide.md"), "w", encoding="utf-8") as fh:
            fh.write("# Guide\n\n" + body_line * 40)
        with open(os.path.join(path, "scripts", "tool.py"), "w", encoding="utf-8") as fh:
            fh.write("print('hello')\n" * 20)


def generated(validator, count, repeats):
    base = tempfile.mkdtemp(prefix="lhs-bench-skills-")
    try:
        t0 = now_ns()
        generate(base, count)
        gen_s = (now_ns() - t0) / 1e9
        samples = []
        for _ in range(repeats):
            t0 = now_ns()
            results = [validator.validate_skill(p) for p in validator.find_skills(base)]
            samples.append((now_ns() - t0) / 1e9)
            bad = [r for r in results if r["errors"] or r["warnings"]]
            if len(results) != count or bad:
                raise RuntimeError("generated skills did not validate cleanly: %r" % bad[:1])
    finally:
        shutil.rmtree(base)
    out = summarize(samples)
    out["skills"] = count
    out["generate_ms"] = round(gen_s * 1000, 1)
    out["per_skill_ms"] = round(out["p50_ms"] / count, 4)
    return out


def run(quick=False):
    validator = load(SKILL_VALIDATE)
    repo = load(REPO_VALIDATE)
    all_skills(validator, repo)  # warm-up
    samples = [all_skills(validator, repo) for _ in range(10 if quick else 50)]
    repo_all = summarize(samples)
    repo_all["skills"] = len(validator.find_skills(SKILLS))
    return {"repo_skills": repo_all, "generated_500": generated(validator, 500, 1 if quick else 3)}
