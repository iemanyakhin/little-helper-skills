# Publishing skills

## 1. GitHub repository (primary channel)

- Public repo with `.agents/skills/<name>/`, `.claude/skills` symlinks, `README.md`,
  licence file(s), optional `.claude-plugin/marketplace.json`.
- README: what each skill does (one line), install commands per agent, tested agent
  versions, licence, trademark notes if any.
- CI: run your validator (`validate.py --strict`) and script tests on every push.
- Tag releases (`v0.1.0`); some installers can pin a ref (`npx skills add owner/repo@v0.1.0`,
  per vercel-labs/skills docs, 2026-12-01).

## 2. Registries and catalogs

| Channel | How a skill gets there | Notes |
|---|---|---|
| skills.sh (Vercel) | Listed from anonymous install telemetry of `npx skills add owner/repo` | No submission step (per its FAQ; unverified how fast listing happens) |
| Claude Code plugin marketplaces | Your own `marketplace.json`; users run `/plugin marketplace add owner/repo` | The official Anthropic directory has its own submission and review process (requirements unverified here) |
| Gemini CLI | Users install from any git URL: `gemini skills install <url>` | — |
| Codex | Users ask `$skill-installer` to fetch from a repo | — |
| Other community catalogs (e.g. agentskill.sh, Hermes marketplace) | Usually index public GitHub repos or take a submission | Terms differ; read them |
| Paid marketplaces | Upload a zip with SKILL.md + files, set price, wait for review | See terms below |

## 3. Marketplace terms to check before listing

Read the seller terms of each marketplace; common restrictions:

- **No external links** in the listing or skill (to your site, repo, donation page).
  If the skill text links to your GitHub, you may need a separate listing build.
- **No own refund or support terms** that override the marketplace's.
- **Authorship:** you must own the work or have rights; re-listing someone else's
  open-source skill as your own is usually forbidden even when the licence allows
  redistribution.
- **Exclusivity / price parity** clauses.
- **Secret scanning and review time** (often 1–2 days).
- **Telemetry**: what the marketplace collects about installs and users.

Record the date you read the terms; they change.

## 4. Licences

- Pick a licence and include the file(s) at the repo root; `license:` in frontmatter can
  name it (`MIT OR Apache-2.0`).
- Bundled third-party code: keep its licence and attribution (MIT requires the notice;
  Apache-2.0 requires the licence text and any NOTICE file).

## 5. Before every release

- [ ] `validate.py --strict` clean, tests green
- [ ] Tried in ≥ 3 agents, versions recorded
- [ ] No secrets, tokens, personal data, private examples
- [ ] Trademarks only descriptive, with ownership notes
- [ ] Changelog / release notes
