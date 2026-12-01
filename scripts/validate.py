#!/usr/bin/env python3
"""Validate every skill in this repository.

Runs the offline validator shipped with the cross-agent-skill-packaging skill over
.agents/skills/*, then checks repository wiring: .claude/skills symlinks and
.claude-plugin/marketplace.json entries. Exit code 0 = clean, 1 = problems,
2 = usage problem.

Usage: python3 scripts/validate.py [--strict] [--json] [--repo DIR]
  --repo DIR   check another checkout with the same layout (default: this repository);
               the validator script itself always comes from this repository.
"""

import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VALIDATOR = os.path.join(ROOT, ".agents", "skills", "cross-agent-skill-packaging", "scripts", "validate.py")


def load_validator():
    spec = importlib.util.spec_from_file_location("skill_validate", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def skills_dir(root):
    return os.path.join(root, ".agents", "skills")


def repo_checks(root=ROOT):
    problems = []
    skills = skills_dir(root)
    names = sorted(n for n in os.listdir(skills) if os.path.isfile(os.path.join(skills, n, "SKILL.md")))
    link_dir = os.path.join(root, ".claude", "skills")
    for name in names:
        link = os.path.join(link_dir, name)
        if not os.path.islink(link):
            problems.append(".claude/skills/%s is missing or not a symlink" % name)
        elif os.path.realpath(link) != os.path.realpath(os.path.join(skills, name)):
            problems.append(".claude/skills/%s points to %s" % (name, os.readlink(link)))
    if os.path.isdir(link_dir):
        for entry in sorted(os.listdir(link_dir)):
            if entry not in names:
                problems.append(".claude/skills/%s has no matching skill in .agents/skills" % entry)
    mp_path = os.path.join(root, ".claude-plugin", "marketplace.json")
    try:
        with open(mp_path, encoding="utf-8") as fh:
            mp = json.load(fh)
    except (OSError, ValueError) as exc:
        return problems + ["marketplace.json: %s" % exc]
    for key in ("name", "owner", "plugins"):
        if key not in mp:
            problems.append("marketplace.json: missing %s" % key)
    listed = []
    for entry in mp.get("plugins", []):
        src = entry.get("source", "")
        if not isinstance(src, str) or not src.startswith("./"):
            problems.append("marketplace.json: plugin %r source must be a ./relative path" % entry.get("name"))
            continue
        if not os.path.isfile(os.path.join(root, src, "SKILL.md")):
            problems.append("marketplace.json: %s has no SKILL.md" % src)
        listed.append(os.path.basename(src.rstrip("/")))
        if entry.get("name") != os.path.basename(src.rstrip("/")):
            problems.append("marketplace.json: plugin name %r differs from folder" % entry.get("name"))
    for name in names:
        if name not in listed:
            problems.append("marketplace.json: skill %s is not listed" % name)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate all skills and the repository wiring.")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--repo", default=ROOT, help="repository root to check (default: this one)")
    args = ap.parse_args(argv)
    if not os.path.isdir(skills_dir(args.repo)):
        sys.stderr.write("not a skills repository (no .agents/skills): %s\n" % args.repo)
        return 2
    validator = load_validator()
    problems = repo_checks(args.repo)
    if args.json:
        results = [validator.validate_skill(p) for p in validator.find_skills(skills_dir(args.repo))]
        n_err = sum(len(r["errors"]) for r in results)
        n_warn = sum(len(r["warnings"]) for r in results)
        json.dump({"results": results, "errors": n_err, "warnings": n_warn, "repo_problems": problems},
                  sys.stdout, indent=2)
        sys.stdout.write("\n")
        code = 1 if n_err or (args.strict and n_warn) else 0
    else:
        code = validator.main((["--strict"] if args.strict else []) + ["--root", skills_dir(args.repo)])
        for p in problems:
            print("repo error: " + p)
        if not problems:
            print("repo wiring ok (.claude/skills symlinks, marketplace.json)")
    return 1 if (code or problems) else 0


if __name__ == "__main__":
    sys.exit(main())
