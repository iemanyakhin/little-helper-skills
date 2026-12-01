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

## Testing & benchmarks

Everything uses the Python standard library (3.9–3.13); there is nothing to install.

```bash
python3 -m unittest discover          # ~230 tests, ~1.5 s; timing tests are skipped
python3 scripts/validate.py --strict  # every skill + .claude/skills symlinks + marketplace.json
python3 scripts/coverage.py           # optional: line-coverage summary (stdlib tracer)
```

| Test file | What it covers |
|---|---|
| `tests/test_resolve.py` | every case in `assets/examples.jsonl` |
| `tests/test_resolve_units.py` | each expression kind, DST in Berlin/New York, month ends, leap days, year boundary, "следующий" rules, part-of-day overrides, RRULEs, vague deadlines, ambiguity, errors, CLI exit codes |
| `tests/test_check_weekdays*.py` | RU/EN date formats, genitive months, abbreviations, several pairs per text, false-positive guards, CLI |
| `tests/test_validate*.py` | every validator rule on temp-dir fixture repos; the skill validator and `scripts/validate.py` must agree |
| `tests/test_install.py` | installer dry runs for each agent and scope in a temporary `HOME`; refusals; nothing written without `--apply` |
| `tests/test_content.py` | frontmatter, links, trademark notes, neutral names, `framework.yaml` (parsed with a tiny YAML-subset parser) |
| `tests/test_perf.py` | token budgets (always); timing budgets with `LH_SKILLS_PERF=1` |

Benchmarks (about 8 s full, 4 s with `--quick` on a MacBook Air M3):

```bash
python3 benchmarks/run.py [--quick] [--json out.json]
LH_SKILLS_PERF=1 python3 -m unittest tests.test_perf -v   # generous regression budgets
```

They measure `resolve.py` latency in-process and as a cold CLI start, `check_weekdays.py`
throughput on 1 MB of RU/EN text, validation of this repo's skills and of 500 generated
ones, and each skill's context cost in estimated tokens against the
[agentskills.io](https://agentskills.io/specification) guidance (metadata ~100 tokens,
body < 5000). Reference numbers from a MacBook Air M3: [benchmarks/RESULTS.md](benchmarks/RESULTS.md).

CI runs the tests and the validator on Ubuntu and macOS with Python 3.10 and 3.13, and a
separate job runs the quick benchmarks (uploaded as the `bench-<sha>` artifact) and the
timing budgets. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Trademarks

Getting Things Done® and GTD® are registered trademarks of the David Allen Company.
WOOP® is a trademark of Gabriele Oettingen. 12 Week Year® is a trademark of Brian P. Moran,
LLC. Claude, Codex, Cursor, GitHub Copilot and Gemini are trademarks of their respective
owners. These skills mention such names only descriptively; Little Helper is not affiliated
with, sponsored by, or endorsed by these owners.

## License

Dual-licensed under either of [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your
option, like Little Helper itself.
