# Frontmatter rules

Source: https://agentskills.io/specification (checked 2026-12-01).

| Field | Required | Rule |
|---|---|---|
| `name` | yes | 1–64 chars; lowercase `a-z`, `0-9`, `-`; no leading/trailing hyphen; no `--`; equals the parent folder name |
| `description` | yes | 1–1024 chars; what it does **and** when to use it; keywords users say |
| `license` | no | short: SPDX id or the name of a bundled licence file |
| `compatibility` | no | 1–500 chars; only if there are real requirements (runtime, packages, network) |
| `metadata` | no | map of string → string; use distinctive keys (`author`, `version`, `source`) |
| `allowed-tools` | no | space-separated pre-approved tools; experimental, support varies |

## YAML pitfalls

- Quote values that contain `: ` or start with `[`, `{`, `*`, `&`, `!`, `%`, `@`, or a
  backtick. Example: `description: "Fix: broken links"`.
- Quote version numbers: `version: "1.0"` (unquoted `1.0` is a float).
- Keep `description` on one line or use a block scalar (`>`); some simple parsers don't
  handle multi-line plain scalars.
- No tabs for indentation.
- The file must start with `---` on the first line (no BOM, no blank line).

## Writing a description that triggers

1. Lead with the job: "Turns dates in user text into exact timestamps…".
2. Then the triggers: "Use when a task mentions deadlines, reminders, 'next Thursday'…".
3. Include the user's words in each language you support ("через полторы недели").
4. Name near-misses only if they cause false triggers ("Not for time-series analysis").
5. Avoid `<` and `>`: Claude Code escapes them, other clients may strip them.
6. Test: a natural prompt that doesn't name the skill should trigger it (see
   `testing-in-agents.md`).

## Naming and trademarks

Use neutral, descriptive names (`weekly-review-coach`, not a methodology's brand). Mention
third-party marks only descriptively in the body, with a short ownership note. Never imply
endorsement or certification.
