# Little Helper skills

Open [Agent Skills](https://agentskills.io) from
[Little Helper](https://github.com/iemanyakhin/little-helper), a local-first personal AI
agent. Each skill is a folder with a `SKILL.md` that works in Claude Code, Codex, Cursor,
GitHub Copilot, Gemini CLI and other agents that support the format.

| Skill | What it does |
|---|---|
| [`temporal-extract-compute`](.agents/skills/temporal-extract-compute/SKILL.md) | The model extracts dates and times from Russian or English text as JSON; a stdlib Python script computes exact ISO 8601 values, ranges and RRULEs with correct time zones and DST, and checks "weekday, date" pairs in answers. |
| [`weekly-review-coach`](.agents/skills/weekly-review-coach/SKILL.md) | Guides a calm weekly review of inboxes, lists, calendar, waiting-for items, projects and goals, with a short summary and next-week focus. Works with plain Markdown lists; tone is configurable. |
| [`goal-frameworks-coach`](.agents/skills/goal-frameworks-coach/SKILL.md) | Takes a goal from intake to analysis, next action, execution help and evidence-based reflection, using project planning, SMART, OKR, mental contrasting with if-then plans, or 12-week cycles. |
| [`cross-agent-skill-packaging`](.agents/skills/cross-agent-skill-packaging/SKILL.md) | How to build, validate, install and publish one skill for several coding agents, with an offline validator and an install script. |

## Install

**Any supported agent, with the `skills` CLI** ([vercel-labs/skills](https://github.com/vercel-labs/skills),
Node.js 22.20+; it accepts GitHub `owner/repo` sources and asks which agents to install for):

```bash
npx skills add iemanyakhin/little-helper-skills                       # choose skills and agents
npx skills add iemanyakhin/little-helper-skills --skill temporal-extract-compute -a claude-code
npx skills add iemanyakhin/little-helper-skills -g                    # personal (all projects)
```

**Claude Code plugin marketplace:**

```
/plugin marketplace add iemanyakhin/little-helper-skills
/plugin install temporal-extract-compute@little-helper-skills
```

**Gemini CLI:**

```bash
gemini skills install https://github.com/iemanyakhin/little-helper-skills.git --path .agents/skills/weekly-review-coach
```

**Manual (copy or symlink)** — clone the repo, then use the bundled installer (dry run by
default; add `--apply` to make changes):

```bash
git clone https://github.com/iemanyakhin/little-helper-skills.git
cd little-helper-skills
.agents/skills/cross-agent-skill-packaging/scripts/install.sh --from .agents/skills --agent all            # preview
.agents/skills/cross-agent-skill-packaging/scripts/install.sh --from .agents/skills --agent claude --apply # do it
```

Or copy a skill folder by hand:

| Agent | Personal folder | Project folder |
|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Codex | `~/.agents/skills/` | `.agents/skills/` |
| Cursor | `~/.cursor/skills/` or `~/.agents/skills/` | `.agents/skills/` or `.cursor/skills/` |
| GitHub Copilot | `~/.copilot/skills/` or `~/.agents/skills/` | `.agents/skills/`, `.github/skills/` or `.claude/skills/` |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/` | `.agents/skills/` or `.gemini/skills/` |

Paths were checked against each vendor's docs on 2026-12-01; details and sources are in
[agent-paths.md](.agents/skills/cross-agent-skill-packaging/references/agent-paths.md).
Working inside this repository, agents that read `.agents/skills/` see the skills
directly, and Claude Code sees them through the symlinks in `.claude/skills/`.

## Requirements

`temporal-extract-compute` and the packaging scripts need Python 3.9+ (standard library
only; on Windows also `pip install tzdata`). The installer needs bash. No network access,
no API keys.

## Development

```bash
python3 -m unittest discover        # resolver examples, weekday checker, validator, installer
python3 scripts/validate.py --strict
```

CI runs both on every push. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Trademarks

Getting Things Done® and GTD® are registered trademarks of the David Allen Company.
WOOP® is a trademark of Gabriele Oettingen. 12 Week Year® is a trademark of Brian P. Moran,
LLC. Claude, Codex, Cursor, GitHub Copilot and Gemini are trademarks of their respective
owners. These skills mention such names only descriptively; Little Helper is not affiliated
with, sponsored by, or endorsed by these owners.

## License

Dual-licensed under either of [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your
option, like Little Helper itself.
