# Contributing

Thanks for helping. Issues and pull requests are welcome.

## Rules for skills

- One folder per skill in `.agents/skills/<name>/`; `name` in `SKILL.md` equals the folder name.
- Add a symlink for Claude Code: `ln -s ../../.agents/skills/<name> .claude/skills/<name>`,
  and an entry in `.claude-plugin/marketplace.json`.
- Frontmatter: only the spec fields (`name`, `description`, `license`, `compatibility`,
  `metadata`, `allowed-tools`). The description says what the skill does and ends with
  "Use when …" triggers.
- `SKILL.md` body under 500 lines; put details in `references/`, templates and data in `assets/`.
- Scripts: Python 3.9+ standard library or POSIX/bash, `--help`, clear errors, tests in `tests/`.
- Text in English; Russian examples where they help. Write in your own words — no copied
  text from books or paid courses.
- Neutral names. Third-party trademarks only descriptively, with an ownership note.
- No secrets, tokens, personal data or real private examples.
- Dates in examples and tests come from code, never from mental arithmetic.

## Tests

- Standard library `unittest` only; no new dependencies. Tests must pass on Python
  3.9–3.13 on macOS and Linux. Shared paths and helpers live in `tests/support.py`.
- Changing `resolve.py` or `check_weekdays.py`: add a focused test to
  `tests/test_resolve_units.py` / `tests/test_check_weekdays_units.py`, and a case to
  `assets/examples.jsonl` when it is a user-facing phrase. Compute expected dates with
  `datetime`/`zoneinfo` (or check them with the script), never by hand.
- Changing a validator rule: test it in `tests/test_validate_rules.py` on a fixture repo.
  The skill validator and `scripts/validate.py` must keep agreeing.
- Installer tests run in a temporary `HOME`; never point them at a real one.
- New third-party names in skill text need an ownership note (`tests/test_content.py`
  checks the known ones). Add new marks to `TRADEMARKS` there.
- `python3 scripts/coverage.py --missing` shows lines the in-process tests never reach.

## Performance

- `python3 benchmarks/run.py --quick` before and after a change to a script; paste both
  tables in the PR if the numbers move.
- Token budgets in `tests/test_perf.py` always run: SKILL.md body under 5000 estimated
  tokens, metadata under 300 (aim for ~100–200). Timing budgets run with
  `LH_SKILLS_PERF=1` and are deliberately generous; do not tighten them to today's
  numbers, CI machines vary a lot.
- Update `benchmarks/RESULTS.md` only from a full run (`python3 benchmarks/run.py`),
  with the machine line it prints.

## Before opening a PR

```bash
python3 -m unittest discover
python3 scripts/validate.py --strict
python3 benchmarks/run.py --quick            # when you touched a script
LH_SKILLS_PERF=1 python3 -m unittest tests.test_perf
```

If you changed trigger wording, say which agents (and versions) you tried it in.

By contributing you agree that your contribution is dual-licensed under MIT OR Apache-2.0.
