# Russian (and a few English) temporal patterns → TemporalExpr

How to map colloquial forms to `TemporalExpr` (see `temporal-expr-schema.json`).
Extract only what was said; never write a computed date into the JSON.

## Contents
1. Days
2. Clock times
3. Parts of the day
4. Weekdays and "следующий"
5. Weeks, weekends, months, quarters
6. Offsets, fractions and durations
7. Ranges
8. Recurrences
9. Deadlines
10. Time zones and DST
11. Things to ask about

## 1. Days

| Text | TemporalExpr |
|---|---|
| сегодня | `{"kind":"relative","offset":{"days":0}}` |
| завтра | `{"kind":"relative","offset":{"days":1}}` |
| послезавтра | `{"kind":"relative","offset":{"days":2}}` |
| вчера / позавчера | `offset.days` −1 / −2 |
| на днях (future) | vague — ask, or propose a date and confirm |
| 3 декабря / 3-го декабря | `{"kind":"absolute","date":{"month":12,"day":3}}` |
| 15-го (числа) | `{"kind":"absolute","date":{"day":15}}` |
| 29 февраля | `{"kind":"absolute","date":{"month":2,"day":29}}` → resolver finds the next leap year |
| 03.12, 3/12 | Russian order is **day.month**; `{"month":12,"day":3}` |

Do not add a year the user did not say. The resolver picks the nearest future date.

## 2. Clock times

Russian half-hours and quarters name the **next** hour:

| Text | `time` | Note |
|---|---|---|
| полдевятого, пол девятого, в половине девятого | `08:30` | "half of the ninth" = 8:30 |
| в полвторого | `01:30` (+`hour12`) | usually 13:30 by context → resolver decides |
| четверть пятого | `04:15` | |
| без четверти три | `02:45` | |
| без пяти шесть | `05:55` | |
| в восемь утра | `08:00` + `part_of_day: morning` | |
| в 8 вечера, в восемь вечера | `08:00` + `part_of_day: evening` | resolver adds 12 h |
| в 2 часа дня | `02:00` + `part_of_day: afternoon` | → 14:00 |
| в 11 ночи | `11:00` + `part_of_day: night` | → 23:00 |
| в 2 ночи | `02:00` + `part_of_day: night` | → 02:00; "сегодня в 2 ночи" usually means after midnight, i.e. tomorrow's date: ask or use `day_offset` |
| в полдень / в полночь | `12:00` / `00:00` (`24:00` = end of that day) | |
| в 8, в восемь (no утра/вечера) | `08:00` + `hour12: true` | resolver keeps the reading inside day hours (07–22) or asks |
| в 15:30, в 15.30 | `15:30` | 24-hour, no `hour12` |
| at 3, at 3 pm | `03:00` + `hour12` / `+ afternoon` | |

## 3. Parts of the day

| Text | `part_of_day` | Default (user can override) |
|---|---|---|
| утром, с утра | morning | 09:00 |
| в обед, днём (around noon) | noon | 12:00 |
| после обеда, днём | afternoon | 14:00 |
| вечером | evening | 19:00 |
| ночью, поздно вечером | night | 22:00 |

A bare "вечером" is `{"kind":"part_of_day","part_of_day":"evening"}`. If that time already
passed today, the resolver moves to tomorrow and notes `rolled_to_next_day`.
"Завтра утром" is `relative` with `offset.days: 1` and `part_of_day: morning`.

## 4. Weekdays and "следующий"

| Text | `which` |
|---|---|
| в пятницу | `nearest` (if today is Friday → ambiguous: today or in a week) |
| в эту пятницу, в пятницу на этой неделе | `this` |
| в следующую пятницу, next Friday | `next` |
| в прошлую пятницу, last Friday | `last` |
| через неделю в четверг, в четверг на следующей неделе | `week_offset: 1` |
| в пятницу через две недели | `week_offset: 2` |

**"Следующий четверг" is ambiguous** when said early in the week: it may mean the
nearest Thursday or the Thursday of next calendar week. Speakers differ. The
resolver asks unless the user has a stored rule (`next_weekday_rule`: `nearest` or
`next_week`). Ask once, save the answer as a user preference, and pass it every
time. When both readings give the same date (e.g. "следующий понедельник" said on a
Tuesday) there is no question.

## 5. Weeks, weekends, months, quarters

| Text | TemporalExpr |
|---|---|
| на этой неделе | `range`, `period: this_week` |
| на следующей неделе | `range`, `period: next_week` |
| в эти выходные, на выходных | `range`, `period: this_weekend` (Sat–Sun) |
| в следующие выходные | `range`, `period: next_weekend` (ambiguous on weekdays, like "следующий") |
| в этом месяце / в следующем месяце | `period: this_month` / `next_month` |
| в этом квартале | `period: this_quarter` |
| в начале месяца, в середине декабря | vague: propose a date window and confirm |

Week start is Monday by default (Russian usage); the user can set `week_start: sun`.

## 6. Offsets, fractions and durations

| Text | TemporalExpr |
|---|---|
| через 3 дня | `relative`, `offset.days: 3` |
| через неделю | `offset.weeks: 1` |
| через полторы недели | `offset.weeks: 1.5` → 10 days, flagged `approximate` |
| через пару дней | `offset.days: 2`, mention it is approximate |
| через полгода | `offset.months: 6` |
| через полтора месяца | `offset.months: 1.5` → 1 month + 15 days, `approximate` |
| через 2 часа, через полчаса | `offset.hours: 2` / `offset.minutes: 30` (exact elapsed time, DST-safe) |
| через час-полтора | ask or take the upper bound and say so |
| 3 дня назад, неделю назад | negative offset |
| полтора часа (length) | `duration`, `hours: 1.5` → `PT1H30M` |
| на 2 недели | `duration`, `weeks: 2` → `P14D` |

Month arithmetic clamps to month end: 31 Jan + 1 month = 28 Feb (29 in leap years).

## 7. Ranges

| Text | TemporalExpr |
|---|---|
| завтра с 10 до 12 | `range`, `start: {relative days 1, time 10:00}`, `end: {"time":"12:00"}` |
| в пятницу с 15:00 на 2 часа | `range`, `start: {weekday fri, time 15:00}`, `duration: {hours: 2}` |
| с 5 по 10 декабря | `range`, `start: {absolute 12-05}`, `end: {absolute 12-10}` (end inclusive) |

## 8. Recurrences

| Text | TemporalExpr | RRULE |
|---|---|---|
| каждый день в 7:30 | `freq daily, time 07:30` | `FREQ=DAILY;BYHOUR=7;BYMINUTE=30` |
| по будням в 9 утра | `freq weekly, byday mon..fri, time 09:00, morning` | `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;...` |
| каждый вторник | `freq weekly, byday [tue]` | `FREQ=WEEKLY;BYDAY=TU` |
| каждый второй вторник | `freq weekly, interval 2, byday [tue]` | `FREQ=WEEKLY;INTERVAL=2;BYDAY=TU` |
| каждый второй вторник **месяца** | `freq monthly, byday [tue], ordinal 2` | `FREQ=MONTHLY;BYDAY=2TU` |
| в последнюю пятницу месяца | `freq monthly, byday [fri], ordinal -1` | `FREQ=MONTHLY;BYDAY=-1FR` |
| каждое 15-е число | `freq monthly, bymonthday 15` | `FREQ=MONTHLY;BYMONTHDAY=15` |
| раз в две недели | `freq weekly, interval 2` (day = first occurrence; confirm) | |

"Каждый второй вторник" without "месяца" usually means every other week, but
confirm: the two readings diverge within a month. Recurring local times are
`floating`: 09:00 stays 09:00 across DST changes and travel.

## 9. Deadlines

| Text | TemporalExpr |
|---|---|
| до конца дня, к вечеру | `vague_deadline end_of_day` |
| к концу недели | `vague_deadline end_of_week` (Friday by default; user may prefer Sunday) |
| к концу следующей недели | `end_of_week`, `which: next` |
| к концу месяца | `end_of_month` |
| к концу квартала | `end_of_quarter` (31 Mar, 30 Jun, 30 Sep, 31 Dec) |
| до конца года | `end_of_year` |
| к понедельнику | `weekday mon, which nearest` — a deadline *before* Monday starts; confirm whether "by Monday morning" or "end of Monday" |
| ASAP, срочно | not a date: keep as priority, do not invent a deadline |

Clock time of a deadline is the user's `deadline_time` (default 18:00).
If the period already ended (e.g. "к концу недели" on Saturday), the resolver
rolls to the next period and adds the note `rolled_over_to_next_period`; mention it.

## 10. Time zones and DST

- "в 15:00 по Москве / по Берлину / по Нью-Йорку", "3 pm ET" → set `tz` on the
  expression (`Europe/Moscow`, `Europe/Berlin`, `America/New_York`). The result
  includes `user_value` in the user's own zone.
- Spring forward: a local time that does not exist (02:30 on 28 Mar 2027 in Berlin)
  moves forward by the gap (03:30) with note `dst_gap_shifted_forward`. Tell the user.
- Fall back: a repeated local time (02:30 on 31 Oct 2027 in Berlin) takes the first
  occurrence with note `dst_repeated_time_first_occurrence`.
- "Через 12 часов" is elapsed time: across a DST switch the wall clock moves 11 or 13 h.
  "Завтра в 9" is wall-clock time: always 09:00 local.

## 11. Things to ask about (one short question each)

- "следующий <день>" / "следующие выходные" without a stored rule.
- A bare weekday that is today ("в пятницу", said on Friday).
- A 12-hour time with both readings plausible ("в 8").
- "этот понедельник" when Monday has passed.
- Vague windows: "на днях", "в начале месяца", "как-нибудь на неделе".
Save the answer as a user preference when it is a general habit, not a one-off.
