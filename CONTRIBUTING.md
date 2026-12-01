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

## Before opening a PR

```bash
python3 -m unittest discover
python3 scripts/validate.py --strict
```

If you changed trigger wording, say which agents (and versions) you tried it in.

By contributing you agree that your contribution is dual-licensed under MIT OR Apache-2.0.
