#!/usr/bin/env python3
"""Validate every skill in this repository.

Runs the offline validator shipped with the cross-agent-skill-packaging skill over
.agents/skills/*, then checks repository wiring: .claude/skills symlinks and
.claude-plugin/marketplace.json entries. Exit code 0 = clean, 1 = problems.

Usage: python3 scripts/validate.py [--strict] [--json]
"""

import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".agents", "skills")
VALIDATOR = os.path.join(SKILLS, "cross-agent-skill-packaging", "scripts", "validate.py")


def load_validator():
    spec = importlib.util.spec_from_file_location("skill_validate", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def repo_checks():
    problems = []
    names = sorted(n for n in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md")))
    link_dir = os.path.join(ROOT, ".claude", "skills")
    for name in names:
        link = os.path.join(link_dir, name)
        if not os.path.islink(link):
            problems.append(".claude/skills/%s is missing or not a symlink" % name)
        elif os.path.realpath(link) != os.path.realpath(os.path.join(SKILLS, name)):
            problems.append(".claude/skills/%s points to %s" % (name, os.readlink(link)))
    if os.path.isdir(link_dir):
        for entry in os.listdir(link_dir):
            if entry not in names:
                problems.append(".claude/skills/%s has no matching skill in .agents/skills" % entry)
    mp_path = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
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
        if not os.path.isfile(os.path.join(ROOT, src, "SKILL.md")):
            problems.append("marketplace.json: %s has no SKILL.md" % src)
        listed.append(os.path.basename(src.rstrip("/")))
        if entry.get("name") != os.path.basename(src.rstrip("/")):
            problems.append("marketplace.json: plugin name %r differs from folder" % entry.get("name"))
    for name in names:
        if name not in listed:
            problems.append("marketplace.json: skill %s is not listed" % name)
    return problems


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    validator = load_validator()
    code = validator.main(argv + ["--root", SKILLS])
    problems = repo_checks()
    for p in problems:
        print("repo error: " + p)
    if not problems:
        print("repo wiring ok (.claude/skills symlinks, marketplace.json)")
    return 1 if (code or problems) else 0


if __name__ == "__main__":
    sys.exit(main())
