---
name: temporal-extract-compute
description: Turns dates and times in user text (Russian or English) into exact timestamps without letting the model do date arithmetic. The model extracts a small JSON (TemporalExpr); a stdlib Python script computes ISO 8601 dates, durations, ranges and RRULE recurrences with correct time zones and DST, or reports an ambiguity to ask about. Use when a task mentions deadlines, reminders, meetings, "next Thursday", "завтра в полдевятого", "через полторы недели", "к концу квартала", time zones or recurring events, or before sending any answer that states a weekday together with a date.
license: MIT OR Apache-2.0
compatibility: Needs Python 3.9+ with the system time zone database (or the tzdata package on Windows). No network.
metadata:
  author: little-helper
  version: "0.1.0"
  source: https://github.com/iemanyakhin/little-helper
---

# Dates: extract, then compute

**Rule: never compute a date, weekday, offset or duration in your head.**
Language models get "next Thursday", month ends, leap days and DST wrong often
enough to miss a meeting. Your job is to *extract* what the user said; the script
*computes*.

## Steps

1. **Get "now" and the zone.** Run `date +%Y-%m-%dT%H:%M:%S%z` (or use the time your
   environment provides) and find the user's IANA zone (e.g. `Europe/Moscow`). If the
   zone is unknown and it matters, ask once and remember it.
2. **Extract** every temporal span into a `TemporalExpr` object following
   [references/temporal-expr-schema.json](references/temporal-expr-schema.json):
   `kind` is one of `absolute | relative | weekday | part_of_day | duration | range |
   recurrence | vague_deadline`. Keep `raw_span` with the user's exact words.
   For colloquial Russian ("полдевятого", "в эти выходные", "каждый второй вторник")
   read [references/ru-patterns.md](references/ru-patterns.md).
3. **Resolve** with the script (stdin: one object, an array, or `{"exprs": [...]}`):
   ```bash
   echo '{"kind":"weekday","weekday":"thu","which":"next","part_of_day":"afternoon"}' \
     | python3 scripts/resolve.py --now 2026-12-01T09:48:00+03:00 --tz Europe/Moscow --lang ru
   ```
   Pass the user's stored preferences with `--prefs '{"part_of_day":{"evening":"20:00"}}'`
   and their rule for "следующий" with `--next-rule nearest|next_week`.
4. **Ambiguous?** If the result has `"ambiguous": [...]`, ask **one** short question with
   the options in human form ("this Thursday, 3 Dec, or next week's, 10 Dec?"). If the
   answer is a general habit (how they use "следующий", what "evening" means), save it as
   a preference so you never ask again.
5. **Echo before saving.** Show the `display` value ("Thu, 10 Dec 2026, 14:00") and let the
   user confirm before creating a reminder or calendar event. Mention any `notes`
   (`approximate`, `dst_gap_shifted_forward`, `rolled_over_to_next_period`, `past`).
6. **Check your own answer.** Before sending text that pairs a weekday with a date, run
   ```bash
   python3 scripts/check_weekdays.py --now 2026-12-01 < draft.txt
   ```
   Exit code 1 means a mismatch such as "пятница, 3 декабря" (3 Dec 2026 is a Thursday).
   Fix the text using the script output, never by guessing.

## Extraction examples

| User text (now: Tue 2026-12-01 09:48, Europe/Moscow) | TemporalExpr | Result |
|---|---|---|
| завтра | `{"kind":"relative","offset":{"days":1}}` | `2026-12-02` |
| послезавтра в полдевятого утра | `{"kind":"relative","offset":{"days":2},"time":"08:30","part_of_day":"morning"}` | `2026-12-03T08:30:00+03:00` |
| в следующий четверг после обеда | `{"kind":"weekday","weekday":"thu","which":"next","part_of_day":"afternoon"}` | ambiguous: 3 Dec or 10 Dec, 14:00 |
| через полторы недели | `{"kind":"relative","offset":{"weeks":1.5}}` | `2026-12-11`, approximate |
| в эти выходные | `{"kind":"range","period":"this_weekend"}` | `2026-12-05` – `2026-12-06` |
| к концу квартала | `{"kind":"vague_deadline","deadline":"end_of_quarter"}` | `2026-12-31T18:00:00+03:00` |
| every last Friday of the month | `{"kind":"recurrence","freq":"monthly","byday":["fri"],"ordinal":-1}` | `FREQ=MONTHLY;BYDAY=-1FR`, first 2026-12-25 |
| in 3 hours (New York, 00:30 on 14 Mar 2027) | `{"kind":"relative","offset":{"hours":3}}` | `2027-03-14T04:30:00-04:00` (DST) |

More than 70 checked cases with expected results: [assets/examples.jsonl](assets/examples.jsonl).

## What to extract, what not to

- Extract only what was said. "3 декабря" has no year: leave `year` out.
- Put relative words into `offset`/`which`, never a date you worked out.
- 12-hour times without утра/вечера/am/pm get `"hour12": true`.
- "Каждый второй вторник" (every other week) differs from "каждый второй вторник месяца"
  (`ordinal: 2`). Confirm if unsure.
- "ASAP", "срочно", "когда будет время" are priorities, not dates. Do not invent a deadline.

## Output fields

- `value`: ISO 8601 date (`granularity: date`) or datetime with offset (`datetime`).
- `display`: human form in `--lang en|ru`; `weekday`: `mon..sun`, computed.
- `ambiguous` + `question`: candidates to offer the user.
- `start`/`end` for ranges; `iso`/`seconds` for durations;
  `rrule`, `dtstart`, `next` (first occurrences), `floating: true` for recurrences.
- `user_value`: the same moment in the user's zone when the expression named another zone.
- `error`: the expression is invalid (e.g. 29 Feb 2027). Ask the user, do not patch it.

## Storing results

Store the UTC instant **and** the IANA zone, the original text, and the granularity.
Recurring local times ("every day at 9") are floating: keep the RRULE plus zone, not a
list of UTC instants, so the time does not drift across DST or travel.

## Edge cases

See [references/ru-patterns.md](references/ru-patterns.md): Russian half-hours
("полдевятого" = 8:30), "следующий" and weekends, quarter ends, DST gaps and repeated
hours (Europe/Berlin, America/New_York), leap days.

Part of the open skills from [Little Helper](https://github.com/iemanyakhin/little-helper),
a local-first personal agent. Same principle, Rust implementation: concept §5.14.
