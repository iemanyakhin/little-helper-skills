# Where agents look for skills

Checked on 2026-12-01 against the pages linked below. "Verified" = stated in the vendor's
own docs on that date. "Unverified" = not found in the docs, from third-party summaries,
or inferred. Re-check before relying on a detail; these products change monthly.

| Agent | Project folders | Personal folders | Symlinked skill folders | Source |
|---|---|---|---|---|
| Claude Code | `.claude/skills/<name>/` (also nested `<subdir>/.claude/skills/`, `--add-dir`) | `~/.claude/skills/<name>/` | **Verified**: followed; loads once if several locations point to the same target | [code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills) |
| Codex | `.agents/skills` in CWD, each parent up to the repo root | `~/.agents/skills` (also `/etc/codex/skills` for admins) | **Verified**: "supports symlinked skill folders" | [developers.openai.com/codex/skills](https://developers.openai.com/codex/skills) (redirected to learn.chatgpt.com/docs/build-skills) |
| GitHub Copilot (cloud agent, CLI, VS Code) | `.github/skills`, `.claude/skills`, `.agents/skills` | `~/.copilot/skills`, `~/.agents/skills` | Unverified | [docs.github.com — Agent skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |
| Gemini CLI | `.gemini/skills/`, `.agents/skills/` (alias wins within a tier) | `~/.gemini/skills/`, `~/.agents/skills/` | Unverified | [geminicli.com/docs/cli/skills](https://geminicli.com/docs/cli/skills/) |
| Cursor | `.agents/skills/`, `.cursor/skills/`; also reads `.claude/skills/`, `.codex/skills/` for compatibility; nested folders in monorepos | `~/.agents/skills/`, `~/.cursor/skills/` (+ `~/.claude/skills/`, `~/.codex/skills/`) | Unverified | [cursor.com/docs/context/skills](https://cursor.com/docs/context/skills) — on 2026-12-01 this URL redirected to docs.grok.com "Agents Window" docs; the table there was used |

Notes:

- **Copilot and Cursor read both `.agents/skills` and `.claude/skills`.** With the symlink
  layout they may see each skill twice. How they deduplicate is unverified; if duplicates
  appear, drop the `.claude/skills` links for that repo and install for Claude Code
  personally instead.
- Claude Code does **not** list `.agents/skills` among its locations (verified by absence in
  the docs above) — hence the symlinks.
- Claude Code reserves the skill folder name `synced` (verified).
- Gemini CLI: `gemini skills install <git-url> [--path subdir] [--scope user|workspace]`,
  `gemini skills list`, `/skills link <path>` (verified in the docs above).
- Codex: built-in `$skill-installer`; optional `agents/openai.yaml` inside a skill for UI
  metadata and invocation policy (verified; Codex-specific, other agents ignore it —
  unverified that all ignore it silently).
- `npx skills add` (vercel-labs/skills) supports GitHub shorthand `owner/repo`, full URLs,
  `--skill`, `-a <agent>` and `-g` (global). Its own path table puts Cursor's personal skills
  in `~/.cursor/skills/` and Copilot's in `~/.copilot/skills/` (verified in its
  docs/agents.md on 2026-12-01).

## Frontmatter differences (selected)

| Agent | Extra fields it understands (do not rely on them elsewhere) |
|---|---|
| Claude Code | `when_to_use`, `disable-model-invocation`, `user-invocable`, `argument-hint`, `model`, `context`, `paths`, hooks and more; listing truncates description + `when_to_use` at 1,536 chars; angle brackets escaped (verified) |
| Cursor | `paths`, `disable-model-invocation`, `icon`, `color` (verified) |
| Codex | `agents/openai.yaml` file rather than frontmatter (verified) |
| claude.ai uploads / Skills API | **only** the six spec fields; others are a hard error (verified) |
