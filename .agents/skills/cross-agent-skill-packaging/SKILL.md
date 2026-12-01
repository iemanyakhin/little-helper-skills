---
name: cross-agent-skill-packaging
description: Builds, validates, installs and publishes one Agent Skill (SKILL.md folder, agentskills.io format) that works in Claude Code, Codex, Cursor, GitHub Copilot and Gemini CLI. Covers folder layout, .agents/skills with .claude/skills symlinks, frontmatter rules, progressive disclosure, offline validation, an install script for each agent's personal or project folder, a Claude Code plugin marketplace.json, testing in three agents, and publishing to GitHub and skill registries. Use when the user wants to create or package a skill, make a skill work across several coding agents, fix a skill that does not load or trigger, validate SKILL.md frontmatter, install a skill from a repo, or publish or list skills.
license: MIT OR Apache-2.0
compatibility: Scripts need Python 3.9+ and bash. Network only for optional checks against vendor docs.
metadata:
  author: little-helper
  version: "0.1.0"
  source: https://github.com/iemanyakhin/little-helper
---

# Cross-agent skill packaging

One folder, many agents. Write the skill once in the open Agent Skills format
(https://agentskills.io/specification), keep it in `.agents/skills/`, add `.claude/skills/`
symlinks for Claude Code, and validate before you publish.

Agent paths and behaviour change often. The table in
[references/agent-paths.md](references/agent-paths.md) was checked against vendor docs
on 2026-12-01; re-check the linked docs before relying on a detail, and say so when you
could not.

## 1. Layout

```
my-repo/
├── .agents/skills/
│   └── my-skill/
│       ├── SKILL.md          # required: frontmatter + instructions
│       ├── scripts/          # optional: code the agent runs
│       ├── references/       # optional: docs loaded on demand
│       └── assets/           # optional: templates, schemas, data
├── .claude/skills/
│   └── my-skill -> ../../.agents/skills/my-skill   # symlink for Claude Code
├── .claude-plugin/marketplace.json                  # optional: Claude Code plugin catalog
└── README.md
```

Why this layout: Codex, Cursor, GitHub Copilot and Gemini CLI read `.agents/skills/`;
Claude Code reads `.claude/skills/` and follows symlinked skill folders. Create the links:

```bash
mkdir -p .claude/skills
for d in .agents/skills/*/; do n=$(basename "$d"); ln -sfn "../../.agents/skills/$n" ".claude/skills/$n"; done
```

On Windows, git needs `core.symlinks=true` (and developer mode) to check out symlinks;
otherwise copy the folders instead (`scripts/install.sh --mode copy`).

## 2. Frontmatter

Use only the six spec fields so the skill loads everywhere (strict uploaders reject others):

```yaml
---
name: my-skill                 # 1-64 chars, a-z 0-9 and single hyphens, = folder name
description: What it does and when to use it. Use when ...   # 1-1024 chars
license: MIT                   # optional
compatibility: Needs Python 3.9+, no network   # optional, <= 500 chars
metadata:                      # optional, string -> string
  version: "1.0"
allowed-tools: Read Grep       # optional, experimental, support varies
---
```

The description decides whether the skill triggers: put the main use case first, name the
words users actually say (in every language you support), end with "Use when ...".
Details and agent-specific extensions: [references/frontmatter-rules.md](references/frontmatter-rules.md).

## 3. Progressive disclosure

- Startup: agents load only `name` + `description` (~100 tokens per skill).
- Activation: the whole `SKILL.md` body loads. Keep it under 500 lines and ~5000 tokens.
- On demand: files in `references/`, `scripts/`, `assets/` load only when the body points
  to them. Link them with relative paths, one level deep, and say *when* to read each.
- Prefer scripts for deterministic work (parsing, dates, validation): the agent runs them
  without loading their source into context.

## 4. Validate

```bash
python3 scripts/validate.py --root .agents/skills          # offline, stdlib only
python3 scripts/validate.py --root .agents/skills --strict # warnings fail too (CI)
skills-ref validate .agents/skills/my-skill                # reference validator, if installed
```

`skills-ref` is the reference library from the agentskills repo (marked "demonstration
purposes only"); install it from github.com/agentskills/agentskills (`skills-ref/`). Our
`validate.py` checks the same name/description rules plus body size, broken file references,
non-spec keys, missing "use when" triggers and secret-looking strings.

## 5. Install

`scripts/install.sh` links or copies skill folders into the agents you choose. It is a
**dry run by default**:

```bash
scripts/install.sh --from .agents/skills --agent claude --agent codex           # show plan
scripts/install.sh --from .agents/skills --agent all --scope personal --apply   # do it
scripts/install.sh path/to/my-skill --scope project --project ~/code/app --mode copy --apply
```

Alternatives users may already have (verify the current flags with `--help`):
`npx skills add owner/repo` (vercel-labs/skills; installs into many agents, GitHub
shorthand supported), `gemini skills install <git-url>`, Codex's built-in `$skill-installer`,
and Claude Code plugins: `/plugin marketplace add owner/repo`, then `/plugin install`.

## 6. Claude Code plugin marketplace

A `.claude-plugin/marketplace.json` at the repo root turns the repo into a plugin catalog.
Example with one plugin per skill: [assets/marketplace.json](assets/marketplace.json).
Required: top-level `name`, `owner.name`, `plugins[]` with `name` and `source`. Relative
`source` paths start with `./`; a plugin's `skills` lists directories to scan, and `"."`
means the plugin root itself. Validate with `claude plugin validate .` when Claude Code is
installed. Don't use reserved marketplace names (e.g. `agent-skills`, `claude-plugins-official`).
The vercel-labs `skills` CLI also discovers skills declared in this file.

## 7. Test in three agents

Follow [references/testing-in-agents.md](references/testing-in-agents.md): for each agent,
confirm the skill is listed, that a natural prompt triggers it *without* naming it, that a
near-miss prompt does not trigger it, and that its scripts run from the installed path.
Record agent versions and dates in the README.

## 8. Publish

GitHub repo first; registries index public repos. Licences, README contents, registry
options and marketplace terms (some forbid external links or custom refund terms in
listings): [references/publishing.md](references/publishing.md).

## Checklist

- [ ] `name` = folder name; description ≤ 1024 chars with "Use when ..."
- [ ] Only spec frontmatter keys (or a note on which agents need extras)
- [ ] Body < 500 lines; details in `references/`; scripts have `--help` and clear errors
- [ ] `validate.py --strict` clean; tests for scripts pass
- [ ] `.claude/skills` symlinks resolve; `marketplace.json` validates
- [ ] Triggered correctly in at least 3 agents (versions noted)
- [ ] No secrets, personal data, or third-party trademarks in names
- [ ] Licence file and attribution for any bundled third-party code

Part of the open skills from [Little Helper](https://github.com/iemanyakhin/little-helper).
