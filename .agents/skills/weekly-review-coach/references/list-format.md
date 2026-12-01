# Plain Markdown lists

For users without a task app. One folder (for example `~/notes/lists/` or a folder in
their notes app) with one file per list. Plain text, easy to read on a phone, easy to
diff in git. Use the user's language for headings; both variants are shown here.

```
lists/
├── inbox.md            # Входящие
├── next-actions.md     # Следующие действия
├── projects.md         # Проекты
├── waiting-for.md      # Ожидаю
├── someday.md          # Когда-нибудь / может быть
├── goals.md            # Цели
└── reviews/
    └── 2026-12-04.md   # weekly summaries
```

Calendar items stay in the user's calendar. If there is none, keep `calendar.md` with
dated lines only (`- 2026-12-10 14:00 Dentist`).

## Line format

One item per line, a Markdown checkbox, then the text, then optional tags:

```markdown
- [ ] Call the bank about the card limit @phone ~10m !2026-12-04
- [x] Send the invoice to Anna @computer done:2026-12-02
```

| Marker | Meaning | Example |
|---|---|---|
| `@context` | where or with what it can be done | `@computer`, `@phone`, `@errands`, `@home`, `@talk:Oleg` |
| `~time` | estimate | `~5m`, `~1h` |
| `!date` | hard due date (ISO) | `!2026-12-15` |
| `^date` | do not show before | `^2026-12-10` |
| `+project` | project slug | `+site-redesign` |
| `#goal` | goal slug | `#run-10k` |
| `done:date` | completion date | `done:2026-12-02` |

Dates are always ISO (`YYYY-MM-DD`), computed by a tool, never by hand.

## Files

**inbox.md** — anything captured, unprocessed. Should be empty after a review.

```markdown
# Inbox
- [ ] idea: podcast about local-first apps
- [ ] Oleg mentioned the contract renewal
```

**next-actions.md** — grouped by context.

```markdown
# Next actions
## @computer
- [ ] Draft three questions about the site mockup for Oleg ~15m +site-redesign
## @phone
- [ ] Call the bank about the card limit ~10m
## @errands
- [ ] Buy batteries for the smoke detector
```

**projects.md** — one heading per project, the outcome in one sentence, the next
action linked by text. A project with no open next action is "stuck".

```markdown
# Projects
## site-redesign
Outcome: the new site is live with the pricing page and blog.
Goal: #more-clients
Next: Draft three questions about the site mockup for Oleg
## tax-return-2026
Outcome: return filed and paid.
Next: (none) ← stuck
```

**waiting-for.md** — who, what, since when, when to follow up.

```markdown
# Waiting for
- [ ] Anna: signed contract — since 2026-11-24, follow up ^2026-12-01
- [ ] Bank: new card — since 2026-11-28, follow up ^2026-12-08
```

**someday.md** — ideas without commitment. Review monthly or in phase 3.

**goals.md** — goal slug, statement, why, measure, deadline, framework (see the
`goal-frameworks-coach` skill for a full plan file).

```markdown
# Goals
## run-10k
Run 10 km without stopping by 2027-05-01. Why: energy and health.
Measure: longest continuous run (km). Framework: mental-contrasting.
```

## Rules for the agent

- Edit files in place; keep the user's ordering and wording unless asked.
- Move items between files instead of copying, so each item lives in one place.
- When marking done, keep the line with `done:` for a week, then archive it to
  `reviews/` in the summary. Ask before deleting anything.
