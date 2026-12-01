# Testing a skill in three agents

Goal: the skill is **discovered**, **triggers on natural prompts**, **does not trigger on
near-misses**, and its **scripts run** from the installed location. Pick at least three of
Claude Code, Codex, Gemini CLI, Cursor, GitHub Copilot. Use a scratch repo so project-level
installs don't touch real work.

## Setup

```bash
mkdir -p /tmp/skill-test && cd /tmp/skill-test && git init -q
/path/to/install.sh /path/to/my-skill --scope project --project . --apply   # dry run first
```

## Per agent

| Step | Claude Code | Codex | Gemini CLI |
|---|---|---|---|
| Is it listed? | `/skills` or ask "what skills do you have?" | `/skills` or type `$` | `/skills list` or `gemini skills list` |
| Explicit run | `/my-skill` | `$my-skill` | ask for it by name |
| Implicit trigger | a natural prompt without the skill name | same | same (Gemini asks for consent to activate) |

Commands per the vendors' docs on 2026-12-01; check `--help` / docs if they differ.
Cursor and Copilot: run the implicit-trigger and near-miss prompts in their agent chat;
Copilot's cloud agent needs the skill committed to the repo.

## Prompt set (write 6–10 per skill)

- 3–5 **should trigger**: realistic, in each supported language, without naming the skill.
  Example for a date skill: "Напомни позвонить Олегу в следующий четверг после обеда."
- 2–3 **should not trigger**: near-misses. Example: "Plot this time series by month."
- 1 **edge case**: something the skill must ask about (an ambiguity).

## What to record

| Agent + version | Date | Listed | Explicit | Implicit hits | False triggers | Scripts ran | Notes |
|---|---|---|---|---|---|---|---|
| Claude Code x.y | 2026-12-01 | ✓ | ✓ | 4/4 | 0/3 | ✓ | |

If implicit hits are low, improve the description (more user phrasing, job first) before
changing the body. If scripts fail, check that paths in SKILL.md are relative to the skill
root and that the agent's sandbox allows running them.

## Automating

Most CLIs have a non-interactive mode (e.g. `claude -p "..."`, `codex exec "..."`,
`gemini -p "..."`; verify flags with `--help`). Run the prompt set in a loop and grep the
transcript or tool calls for evidence the skill loaded. Keep these runs out of CI unless
you control the API keys and costs.
