#!/usr/bin/env python3
"""Offline validator for Agent Skills folders (agentskills.io format).

Checks every skill directory given (or every */SKILL.md under a skills root):
  errors   - SKILL.md present; YAML frontmatter between '---' lines;
             name: 1-64 chars, a-z 0-9 and single hyphens, no leading/trailing hyphen,
                   equals the folder name;
             description: 1-1024 chars;
             compatibility: <= 500 chars if present;
             metadata: a mapping of string keys to string values;
             body under 500 lines;
             files referenced from SKILL.md (scripts/, references/, assets/) exist.
  warnings - frontmatter keys outside the spec (some uploaders reject them);
             description without a "use when" style trigger;
             angle brackets in description (escaped by some clients);
             body over ~5000 tokens (estimated: Latin chars / 4, Cyrillic chars / 2.5);
             reference files nested more than one level deep;
             strings that look like secrets; broken symlinks.
Standard library only. Exit code 0 = no errors, 1 = errors, 2 = usage problem.

Usage:
  python3 validate.py path/to/skill [more/skills ...]
  python3 validate.py --root .agents/skills
  python3 validate.py --root .agents/skills --json --strict   # warnings fail too
"""

import argparse
import json
import os
import re
import sys

SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REF_RE = re.compile(r"(?<![\w/.-])((?:scripts|references|assets)/[\w./-]+[\w-])")
TRIGGER_RE = re.compile(r"\b(use (it )?(when|for|if)|when the user|triggers?|use this)\b", re.I)
SECRET_RES = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
TEXT_EXT = {".md", ".py", ".sh", ".json", ".jsonl", ".yaml", ".yml", ".txt", ".toml", ".js", ".ts"}


def estimate_tokens(text):
    """Rough token count without a tokenizer: Latin and other characters / 4,
    Cyrillic characters / 2.5 (Cyrillic splits into more tokens per character).
    Pure English text gives chars/4, pure Russian chars/2.5. Expect +-30% against a
    real tokenizer; use it for budgets, not billing."""
    cyrillic = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    return int(round(cyrillic / 2.5 + (len(text) - cyrillic) / 4.0))


def parse_scalar(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        inner = raw[1:-1]
        if raw[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    return raw


def parse_frontmatter(text):
    """Parse the small YAML subset skills use: scalars, quoted strings, block
    scalars (| and >), and one nested mapping level (metadata). Returns (dict, body, error)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, "SKILL.md must start with a '---' frontmatter line"
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None, text, "frontmatter is not closed with '---'"
    fm_lines = lines[1:end]
    body = "\n".join(lines[end + 1:])
    data = {}
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if line[0] in " \t":
            return None, body, "unexpected indentation in frontmatter line %d" % (i + 2)
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            return None, body, "cannot parse frontmatter line %d: %r" % (i + 2, line)
        key, rest = m.group(1), m.group(2)
        if key in data:
            return None, body, "duplicate frontmatter key %r" % key
        i += 1
        if rest in ("|", ">", "|-", ">-", "|+", ">+"):
            block = []
            while i < len(fm_lines) and (not fm_lines[i].strip() or fm_lines[i][0] in " \t"):
                block.append(fm_lines[i].strip())
                i += 1
            joiner = "\n" if rest.startswith("|") else " "
            data[key] = joiner.join(block).strip()
        elif rest == "":
            nested = {}
            while i < len(fm_lines) and (not fm_lines[i].strip() or fm_lines[i][0] in " \t"):
                sub = fm_lines[i].strip()
                i += 1
                if not sub or sub.startswith("#"):
                    continue
                sm = re.match(r"^([^:]+):\s*(.*)$", sub)
                if not sm:
                    return None, body, "cannot parse nested line under %r: %r" % (key, sub)
                nested[parse_scalar(sm.group(1))] = parse_scalar(sm.group(2))
            data[key] = nested
        else:
            if rest[:1] in "[{":
                data[key] = rest  # flow collections kept as raw text
            else:
                data[key] = parse_scalar(rest)
    return data, body, None


def validate_skill(path):
    errors, warnings = [], []
    path = os.path.normpath(path)
    folder = os.path.basename(os.path.realpath(path)) if os.path.islink(path) else os.path.basename(path)
    skill_md = os.path.join(path, "SKILL.md")
    if not os.path.isfile(skill_md):
        return {"skill": path, "errors": ["missing SKILL.md"], "warnings": []}
    with open(skill_md, encoding="utf-8") as fh:
        text = fh.read()
    fm, body, err = parse_frontmatter(text)
    if err:
        return {"skill": path, "errors": [err], "warnings": []}

    name = fm.get("name")
    if not isinstance(name, str) or not name:
        errors.append("name is required")
    else:
        if len(name) > 64:
            errors.append("name is %d chars (max 64)" % len(name))
        if not NAME_RE.match(name):
            errors.append("name %r must use a-z, 0-9 and single hyphens, no leading/trailing hyphen" % name)
        if name != folder:
            errors.append("name %r does not match folder %r" % (name, folder))

    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append("description is required")
    else:
        if len(desc) > 1024:
            errors.append("description is %d chars (max 1024)" % len(desc))
        if not TRIGGER_RE.search(desc):
            warnings.append("description has no 'Use when ...' trigger phrase")
        if "<" in desc or ">" in desc:
            warnings.append("description contains angle brackets (some clients escape them)")

    comp = fm.get("compatibility")
    if comp is not None and (not isinstance(comp, str) or not (1 <= len(comp) <= 500)):
        errors.append("compatibility must be 1-500 chars")
    meta = fm.get("metadata")
    if meta is not None and not isinstance(meta, dict):
        errors.append("metadata must be a mapping of string keys to string values")
    extra = sorted(set(fm) - SPEC_KEYS)
    if extra:
        warnings.append("non-spec frontmatter keys %s (fine in some agents, rejected by strict uploaders)"
                        % ", ".join(extra))

    body_lines = body.count("\n") + 1 if body else 0
    if body_lines >= 500:
        errors.append("body is %d lines (keep under 500; move details to references/)" % body_lines)
    body_tokens = estimate_tokens(body)
    if body_tokens > 5000:
        warnings.append("body is ~%d tokens (recommended < 5000)" % body_tokens)

    for ref in sorted(set(REF_RE.findall(body))):
        ref = ref.rstrip(".")
        target = os.path.join(path, ref)
        if not os.path.exists(target):
            errors.append("referenced file not found: %s" % ref)
        elif ref.startswith("references/") and ref.count("/") > 1:
            warnings.append("reference nested more than one level deep: %s" % ref)

    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for fname in files:
            fpath = os.path.join(root, fname)
            if os.path.islink(fpath) and not os.path.exists(fpath):
                warnings.append("broken symlink: %s" % os.path.relpath(fpath, path))
                continue
            if os.path.splitext(fname)[1].lower() not in TEXT_EXT:
                continue
            try:
                with open(fpath, encoding="utf-8") as fh:
                    content = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            for rx in SECRET_RES:
                if rx.search(content):
                    warnings.append("possible secret in %s (pattern %s)"
                                    % (os.path.relpath(fpath, path), rx.pattern[:20]))
    return {"skill": path, "name": name, "errors": errors, "warnings": warnings}


def find_skills(root):
    found = []
    for entry in sorted(os.listdir(root)):
        p = os.path.join(root, entry)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "SKILL.md")):
            found.append(p)
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate Agent Skills folders offline.")
    ap.add_argument("skills", nargs="*", help="skill directories")
    ap.add_argument("--root", action="append", default=[], help="directory containing skill folders")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args(argv)
    targets = list(args.skills)
    for root in args.root:
        if not os.path.isdir(root):
            sys.stderr.write("not a directory: %s\n" % root)
            return 2
        targets.extend(find_skills(root))
    if not targets:
        sys.stderr.write("no skills given (pass skill dirs or --root)\n")
        return 2
    results = [validate_skill(t) for t in targets]
    n_err = sum(len(r["errors"]) for r in results)
    n_warn = sum(len(r["warnings"]) for r in results)
    if args.json:
        json.dump({"results": results, "errors": n_err, "warnings": n_warn}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        for r in results:
            status = "FAIL" if r["errors"] else ("WARN" if r["warnings"] else "ok")
            print("%-4s %s" % (status, r["skill"]))
            for e in r["errors"]:
                print("     error: " + e)
            for w in r["warnings"]:
                print("     warning: " + w)
        print("%d skill(s), %d error(s), %d warning(s)" % (len(results), n_err, n_warn))
    return 1 if n_err or (args.strict and n_warn) else 0


if __name__ == "__main__":
    sys.exit(main())
