#!/usr/bin/env python3
"""Resolve TemporalExpr JSON into exact ISO 8601 values.

The model extracts structure; this script does every bit of date arithmetic.
Standard library only (zoneinfo needs Python 3.9+ and the system tz database,
or the `tzdata` package on Windows).

Usage:
  echo '{"kind":"weekday","weekday":"thu","which":"next","part_of_day":"afternoon"}' \
    | python3 resolve.py --now 2026-12-01T09:48:00+03:00 --tz Europe/Moscow

Input on stdin: one TemporalExpr object, a JSON array of them, or
{"exprs": [...]}. Schema: references/temporal-expr-schema.json.

Output: one result per expression. A result is one of
  {"value": "2026-12-03T14:00:00+03:00", "granularity": "datetime", ...}
  {"value": "2026-12-03", "granularity": "date", ...}
  {"ambiguous": [{"value": ...}, ...], "question": "..."}
  {"error": "..."}
plus kind-specific fields (start/end, iso duration, rrule, notes).
Exit code: 0 when every expression resolved (ambiguous counts as resolved),
1 when any expression has an error, 2 on bad command-line input.
"""

import argparse
import calendar
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    sys.stderr.write("resolve.py needs Python 3.9+ (zoneinfo)\n")
    sys.exit(2)

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
RRULE_DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
EN_WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
EN_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
RU_WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
RU_MON = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]

DEFAULT_PREFS = {
    # Default clock time for each part of the day. Users override these.
    "part_of_day": {
        "morning": "09:00",
        "noon": "12:00",
        "afternoon": "14:00",
        "evening": "19:00",
        "night": "22:00",
    },
    "week_start": "mon",
    # How to read Russian "следующий <weekday>" / English "next <weekday>"
    # when the nearest occurrence and next calendar week differ:
    # null -> ask; "nearest" -> nearest future occurrence; "next_week" -> next calendar week.
    "next_weekday_rule": None,
    # Clock time used for vague deadlines ("к концу недели").
    "deadline_time": "18:00",
    # Which day ends the week for deadlines: "fri" (work week) or "sun".
    "end_of_week_day": "fri",
    # A bare 12-hour time ("в 8", "at 3") picks the reading inside these hours;
    # when both readings fall inside, the result is ambiguous.
    "day_hours": ["07:00", "22:00"],
}

PART_OF_DAY = ("morning", "noon", "afternoon", "evening", "night")


class ResolveError(Exception):
    pass


# --------------------------------------------------------------------------- helpers


def merge_prefs(base, extra):
    out = json.loads(json.dumps(base))
    for key, val in (extra or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key].update(val)
        else:
            out[key] = val
    return out


def parse_hhmm(text):
    try:
        hh, mm = str(text).strip().split(":")[:2]
        h, m = int(hh), int(mm)
    except (ValueError, AttributeError):
        raise ResolveError("bad time %r, expected HH:MM" % (text,))
    if not (0 <= h <= 24 and 0 <= m <= 59) or (h == 24 and m != 0):
        raise ResolveError("time out of range: %r" % (text,))
    return h, m


def weekday_index(name):
    key = str(name).strip().lower()[:3]
    if key not in WEEKDAYS:
        raise ResolveError("unknown weekday %r (use mon..sun)" % (name,))
    return WEEKDAYS.index(key)


def add_months(d, months):
    """Calendar month arithmetic; clamps to the last day (Jan 31 + 1 month = Feb 28/29)."""
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def last_day_of_month(year, month):
    return date(year, month, calendar.monthrange(year, month)[1])


def localize(day, hour, minute, tz):
    """Wall-clock date+time in tz -> aware datetime, handling DST gaps and folds."""
    notes = []
    extra_day = 0
    if hour == 24:
        hour, extra_day = 0, 1
    naive = datetime(day.year, day.month, day.day, hour, minute) + timedelta(days=extra_day)
    first = naive.replace(tzinfo=tz, fold=0)
    second = naive.replace(tzinfo=tz, fold=1)
    roundtrip = first.astimezone(timezone.utc).astimezone(tz)
    if roundtrip.replace(tzinfo=None) != naive:
        # Nonexistent local time (spring forward): move forward by the gap.
        notes.append("dst_gap_shifted_forward")
        return roundtrip, notes
    if first.utcoffset() != second.utcoffset():
        # Repeated local time (fall back): take the first occurrence.
        notes.append("dst_repeated_time_first_occurrence")
    return first.astimezone(tz), notes


def iso(dt):
    return dt.isoformat(timespec="seconds")


def display(value, lang):
    if isinstance(value, datetime):
        d = value.date()
        clock = value.strftime("%H:%M")
    else:
        d, clock = value, None
    if lang == "ru":
        text = "%s, %d %s %d" % (RU_WD[d.weekday()], d.day, RU_MON[d.month - 1], d.year)
    else:
        text = "%s, %d %s %d" % (EN_WD[d.weekday()], d.day, EN_MON[d.month - 1], d.year)
    return text + (", " + clock if clock else "")


# --------------------------------------------------------------------------- context


class Ctx(object):
    def __init__(self, now, tz, prefs, lang="en"):
        self.tz = tz
        self.now = now.astimezone(tz)
        self.today = self.now.date()
        self.prefs = prefs
        self.lang = lang
        self.week_start = weekday_index(prefs.get("week_start", "mon"))

    def with_tz(self, tz):
        return Ctx(self.now, tz, self.prefs, self.lang)

    def start_of_week(self, d):
        return d - timedelta(days=(d.weekday() - self.week_start) % 7)

    def point(self, value, notes=None):
        """Wrap a date or aware datetime as one resolved candidate."""
        out = {}
        if isinstance(value, datetime):
            out["value"] = iso(value)
            out["granularity"] = "datetime"
            if value < self.now:
                out["past"] = True
        else:
            out["value"] = value.isoformat()
            out["granularity"] = "date"
            if value < self.today:
                out["past"] = True
        out["weekday"] = WEEKDAYS[(value.date() if isinstance(value, datetime) else value).weekday()]
        out["display"] = display(value, self.lang)
        if notes:
            out["notes"] = sorted(set(notes))
        return out


# --------------------------------------------------------------------------- time of day


def time_candidates(expr, ctx):
    """Return a list of (hour, minute) readings, or None when no time is given."""
    pod = expr.get("part_of_day")
    if pod is not None and pod not in PART_OF_DAY:
        raise ResolveError("unknown part_of_day %r" % (pod,))
    if expr.get("time") is not None:
        h, m = parse_hhmm(expr["time"])
        if pod in ("afternoon", "evening") and 1 <= h < 12:
            return [(h + 12, m)]
        if pod == "night":
            if 6 <= h < 12:
                return [(h + 12, m)]
            if h == 12:
                return [(0, m)]
            return [(h, m)]
        if pod == "morning" and h == 12:
            return [(0, m)]
        if pod is None and expr.get("hour12") and 1 <= h <= 12:
            low = (h % 12, m)
            high = (h % 12 + 12, m)
            lo_lim = parse_hhmm(ctx.prefs["day_hours"][0])
            hi_lim = parse_hhmm(ctx.prefs["day_hours"][1])
            inside = [c for c in (low, high) if lo_lim <= c < hi_lim]
            return inside if len(inside) == 1 else [low, high]
        return [(h, m)]
    if pod is not None:
        return [parse_hhmm(ctx.prefs["part_of_day"][pod])]
    return None


def combine(days, times, ctx, base_notes=None, question=None):
    """Cartesian product of candidate days and times -> result dict."""
    points = []
    for d in days:
        if times is None:
            points.append(ctx.point(d, base_notes))
        else:
            for h, m in times:
                dt, notes = localize(d, h, m, ctx.tz)
                points.append(ctx.point(dt, (base_notes or []) + notes))
    if len(points) == 1:
        return points[0]
    return {"ambiguous": points, "question": question or "Which one did you mean?"}


# --------------------------------------------------------------------------- kinds


def resolve_absolute(expr, ctx):
    raw = expr.get("date")
    times = time_candidates(expr, ctx)
    if raw is None:
        if times is None:
            raise ResolveError("absolute needs a date or a time")
        # Time only: next occurrence of each reading.
        days_times = []
        for h, m in times:
            dt, _ = localize(ctx.today, h, m, ctx.tz)
            day = ctx.today if dt > ctx.now else ctx.today + timedelta(days=1)
            days_times.append((day, (h, m)))
        points = []
        for day, (h, m) in sorted(days_times, key=lambda p: localize(p[0], p[1][0], p[1][1], ctx.tz)[0]):
            dt, notes = localize(day, h, m, ctx.tz)
            points.append(ctx.point(dt, notes))
        if len(points) == 1:
            return points[0]
        return {"ambiguous": points, "question": "Morning or evening?"}
    if isinstance(raw, str):
        try:
            parts = [int(p) for p in raw.split("-")]
            raw = {"year": parts[0], "month": parts[1], "day": parts[2]}
        except (ValueError, IndexError):
            raise ResolveError("bad date %r, expected YYYY-MM-DD" % (raw,))
    year, month, day = raw.get("year"), raw.get("month"), raw.get("day")
    if day is None:
        raise ResolveError("absolute date needs at least a day")
    if year is not None and month is not None:
        try:
            d = date(int(year), int(month), int(day))
        except ValueError as exc:
            raise ResolveError("invalid date %s-%s-%s: %s" % (year, month, day, exc))
        return combine([d], times, ctx)
    if month is not None:
        # Month and day without a year: the nearest occurrence from today on.
        for y in range(ctx.today.year, ctx.today.year + 9):
            try:
                d = date(y, int(month), int(day))
            except ValueError:
                continue
            if d >= ctx.today:
                return combine([d], times, ctx)
        raise ResolveError("no valid date for month=%s day=%s" % (month, day))
    # Day of month only ("15-го"): this month if not past, else the next month that has it.
    y, m = ctx.today.year, ctx.today.month
    for _ in range(14):
        try:
            d = date(y, m, int(day))
            if d >= ctx.today:
                return combine([d], times, ctx)
        except ValueError:
            pass
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    raise ResolveError("no valid date for day=%s" % (day,))


def resolve_relative(expr, ctx):
    off = expr.get("offset") or {}
    unknown = set(off) - {"years", "months", "weeks", "days", "hours", "minutes"}
    if unknown:
        raise ResolveError("unknown offset fields: %s" % ", ".join(sorted(unknown)))
    anchor = expr.get("anchor", "now")
    if anchor != "now":
        try:
            base_now = datetime.fromisoformat(anchor).astimezone(ctx.tz)
        except ValueError:
            raise ResolveError("anchor must be 'now' or an ISO 8601 datetime")
        ctx = Ctx(base_now, ctx.tz, ctx.prefs, ctx.lang)
    notes = []
    years = off.get("years", 0)
    months = off.get("months", 0)
    days_f = off.get("weeks", 0) * 7 + off.get("days", 0)
    hours = off.get("hours", 0)
    minutes = off.get("minutes", 0)
    total_months = years * 12 + months
    if total_months != int(total_months):
        whole = int(total_months)
        days_f += round((total_months - whole) * 30)
        total_months = whole
        notes.append("approximate")
    if days_f != int(days_f):
        notes.append("approximate")
        days_f = math.floor(days_f) if days_f > 0 else math.ceil(days_f)
    total_months, days_i = int(total_months), int(days_f)
    times = time_candidates(expr, ctx)
    calendar_part = total_months != 0 or days_i != 0
    clock_part = hours != 0 or minutes != 0
    if not calendar_part and clock_part and times is None:
        # Pure elapsed time ("через 2 часа"): exact instant, DST-safe.
        dt = (ctx.now.astimezone(timezone.utc) + timedelta(hours=hours, minutes=minutes)).astimezone(ctx.tz)
        return ctx.point(dt, notes)
    target = add_months(ctx.today, total_months) + timedelta(days=days_i)
    if times is not None:
        return combine([target], times, ctx, notes)
    if clock_part:
        wall = ctx.now.replace(tzinfo=None)
        dt, more = localize(target, wall.hour, wall.minute, ctx.tz)
        dt = (dt.astimezone(timezone.utc) + timedelta(hours=hours, minutes=minutes)).astimezone(ctx.tz)
        return ctx.point(dt, notes + more)
    return ctx.point(target, notes)


def _pick_rule(a, b, ctx, question):
    if a == b:
        return [a], None
    rule = ctx.prefs.get("next_weekday_rule")
    if rule == "nearest":
        return [a], None
    if rule == "next_week":
        return [b], None
    return [a, b], question


def resolve_weekday(expr, ctx):
    wd = weekday_index(expr.get("weekday"))
    which = expr.get("which", "nearest")
    times = time_candidates(expr, ctx)
    today = ctx.today
    sow = ctx.start_of_week(today)
    in_week = (wd - ctx.week_start) % 7
    if expr.get("week_offset") is not None:
        d = sow + timedelta(days=7 * int(expr["week_offset"]) + in_week)
        return combine([d], times, ctx)
    if which == "nearest":
        delta = (wd - today.weekday()) % 7
        if delta == 0:
            return combine([today, today + timedelta(days=7)], times, ctx,
                           question="Today or a week from today?")
        return combine([today + timedelta(days=delta)], times, ctx)
    if which == "this":
        d = sow + timedelta(days=in_week)
        if d < today:
            return combine([d, d + timedelta(days=7)], times, ctx,
                           question="The day that already passed this week, or the coming one?")
        return combine([d], times, ctx)
    if which == "next":
        a = today + timedelta(days=(wd - today.weekday()) % 7 or 7)
        b = sow + timedelta(days=7 + in_week)
        days, q = _pick_rule(a, b, ctx, "This coming one or the one in next calendar week?")
        return combine(days, times, ctx, question=q)
    if which == "last":
        a = today - timedelta(days=(today.weekday() - wd) % 7 or 7)
        b = sow - timedelta(days=7) + timedelta(days=in_week)
        days, q = _pick_rule(a, b, ctx, "The most recent one or the one in last calendar week?")
        return combine(days, times, ctx, question=q)
    raise ResolveError("unknown which %r (this|next|nearest|last)" % (which,))


def resolve_part_of_day(expr, ctx):
    if expr.get("part_of_day") is None:
        raise ResolveError("part_of_day kind needs part_of_day")
    times = time_candidates(expr, ctx)
    if expr.get("day_offset") is not None:
        return combine([ctx.today + timedelta(days=int(expr["day_offset"]))], times, ctx)
    h, m = times[0]
    dt, _ = localize(ctx.today, h, m, ctx.tz)
    if dt > ctx.now:
        return combine([ctx.today], times, ctx)
    return combine([ctx.today + timedelta(days=1)], times, ctx, ["rolled_to_next_day"])


def duration_fields(dur):
    unknown = set(dur) - {"years", "months", "weeks", "days", "hours", "minutes", "seconds"}
    if unknown:
        raise ResolveError("unknown duration fields: %s" % ", ".join(sorted(unknown)))
    return dur


def resolve_duration(expr, ctx):
    dur = duration_fields(expr.get("duration") or {})
    years, months = dur.get("years", 0), dur.get("months", 0)
    days_f = dur.get("weeks", 0) * 7 + dur.get("days", 0)
    whole_days = int(math.floor(days_f))
    secs = (days_f - whole_days) * 86400 + dur.get("hours", 0) * 3600 + dur.get("minutes", 0) * 60 + dur.get("seconds", 0)
    secs = int(round(secs))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    text = "P"
    if years:
        text += "%gY" % years
    if months:
        text += "%gM" % months
    if whole_days:
        text += "%dD" % whole_days
    if h or m or s:
        text += "T" + ("%dH" % h if h else "") + ("%dM" % m if m else "") + ("%dS" % s if s else "")
    if text == "P":
        text = "PT0S"
    out = {"kind": "duration", "iso": text}
    if not years and not months:
        out["seconds"] = whole_days * 86400 + secs
    else:
        out["seconds"] = None
        out["notes"] = ["calendar_duration_length_depends_on_start"]
    return out


def _period_range(period, ctx):
    today = ctx.today
    sow = ctx.start_of_week(today)
    if period in ("this_week", "next_week", "last_week"):
        shift = {"this_week": 0, "next_week": 7, "last_week": -7}[period]
        s = sow + timedelta(days=shift)
        return [(s, s + timedelta(days=6))], None
    if period in ("this_weekend", "next_weekend"):
        if today.weekday() == 6:
            sat = today - timedelta(days=1)
        else:
            sat = today + timedelta(days=(5 - today.weekday()) % 7)
        if period == "this_weekend":
            return [(sat, sat + timedelta(days=1))], None
        if today.weekday() >= 5:
            nxt = sat + timedelta(days=7)
            return [(nxt, nxt + timedelta(days=1))], None
        options, q = _pick_rule(sat, sat + timedelta(days=7), ctx,
                                "This coming weekend or the one after?")
        return [(o, o + timedelta(days=1)) for o in options], q
    if period in ("this_month", "next_month"):
        first = date(today.year, today.month, 1)
        if period == "next_month":
            first = add_months(first, 1)
        return [(first, last_day_of_month(first.year, first.month))], None
    if period in ("this_quarter", "next_quarter"):
        qm = (today.month - 1) // 3 * 3 + 1
        first = date(today.year, qm, 1)
        if period == "next_quarter":
            first = add_months(first, 3)
        end = add_months(first, 2)
        return [(first, last_day_of_month(end.year, end.month))], None
    if period in ("this_year", "next_year"):
        y = today.year + (1 if period == "next_year" else 0)
        return [(date(y, 1, 1), date(y, 12, 31))], None
    raise ResolveError("unknown period %r" % (period,))


def resolve_range(expr, ctx):
    if expr.get("period"):
        options, q = _period_range(expr["period"], ctx)
        results = []
        for s, e in options:
            results.append({"kind": "range", "start": s.isoformat(), "end": e.isoformat(),
                            "granularity": "date",
                            "display": display(s, ctx.lang) + " – " + display(e, ctx.lang)})
        if len(results) == 1:
            return results[0]
        return {"ambiguous": results, "question": q}
    if not expr.get("start"):
        raise ResolveError("range needs period or start")
    start = resolve_one(expr["start"], ctx)
    if "value" not in start:
        start["part"] = "start"
        return start
    if expr.get("end"):
        end_expr = dict(expr["end"])
        if "kind" not in end_expr:
            # Bare {"time": ...}: same day as start.
            end_expr = {"kind": "absolute", "date": start["value"][:10],
                        "time": end_expr.get("time"), "part_of_day": end_expr.get("part_of_day"),
                        "hour12": end_expr.get("hour12")}
        end = resolve_one(end_expr, ctx)
        if "value" not in end:
            end["part"] = "end"
            return end
    elif expr.get("duration"):
        dur = duration_fields(expr["duration"])
        if start["granularity"] == "date":
            s = date.fromisoformat(start["value"])
            e = add_months(s, int(dur.get("years", 0) * 12 + dur.get("months", 0)))
            e += timedelta(days=int(dur.get("weeks", 0) * 7 + dur.get("days", 0)) - 1)
            end = ctx.point(e)
        else:
            s = datetime.fromisoformat(start["value"])
            local = s.replace(tzinfo=None)
            e_day = add_months(local.date(), int(dur.get("years", 0) * 12 + dur.get("months", 0)))
            e_day += timedelta(days=int(dur.get("weeks", 0) * 7 + dur.get("days", 0)))
            e, _ = localize(e_day, local.hour, local.minute, ctx.tz)
            e = (e.astimezone(timezone.utc) + timedelta(hours=dur.get("hours", 0),
                 minutes=dur.get("minutes", 0))).astimezone(ctx.tz)
            end = ctx.point(e)
    else:
        raise ResolveError("range needs end or duration")
    if end["value"] < start["value"] and start["granularity"] == end["granularity"] == "date":
        raise ResolveError("range end is before start")
    if start["granularity"] == end["granularity"] == "datetime":
        if datetime.fromisoformat(end["value"]) <= datetime.fromisoformat(start["value"]):
            raise ResolveError("range end is not after start")
    return {"kind": "range", "start": start["value"], "end": end["value"],
            "granularity": start["granularity"],
            "display": start["display"] + " – " + end["display"]}


def _match_recurrence(d, rule):
    freq = rule["freq"]
    if rule.get("bymonth") and d.month not in rule["bymonth"]:
        return False
    if freq in ("daily", "weekly"):
        return d.weekday() in rule["byday_idx"]
    if rule.get("bymonthday") is not None:
        md = rule["bymonthday"]
        last = calendar.monthrange(d.year, d.month)[1]
        target = md if md > 0 else last + md + 1
        return d.day == target
    if rule.get("ordinal") is not None:
        if d.weekday() not in rule["byday_idx"]:
            return False
        n = rule["ordinal"]
        if n > 0:
            return (d.day - 1) // 7 + 1 == n
        last = calendar.monthrange(d.year, d.month)[1]
        return (last - d.day) // 7 + 1 == -n
    return False


def resolve_recurrence(expr, ctx):
    freq = expr.get("freq")
    if freq not in ("daily", "weekly", "monthly", "yearly"):
        raise ResolveError("freq must be daily|weekly|monthly|yearly")
    interval = int(expr.get("interval", 1))
    if interval < 1:
        raise ResolveError("interval must be >= 1")
    byday = [weekday_index(x) for x in (expr.get("byday") or [])]
    ordinal = expr.get("ordinal")
    bymonthday = expr.get("bymonthday")
    bymonth = expr.get("bymonth")
    if isinstance(bymonth, int):
        bymonth = [bymonth]
    if freq == "daily":
        byday_idx = byday or list(range(7))
    elif freq == "weekly":
        byday_idx = byday or [ctx.today.weekday()]
    else:
        byday_idx = byday
    if freq in ("monthly", "yearly") and bymonthday is None and ordinal is None:
        if byday:
            raise ResolveError("monthly/yearly byday needs ordinal (e.g. 2 for the second, -1 for the last)")
        bymonthday = ctx.today.day
    if freq == "yearly" and not bymonth:
        bymonth = [ctx.today.month]
    if ordinal is not None and len(byday) != 1:
        raise ResolveError("ordinal needs exactly one byday")
    rule = {"freq": freq, "byday_idx": byday_idx, "ordinal": ordinal,
            "bymonthday": bymonthday, "bymonth": bymonth}
    times = time_candidates(expr, ctx)
    if times is not None and len(times) > 1:
        return {"ambiguous": [{"time": "%02d:%02d" % t} for t in times],
                "question": "Morning or evening?"}

    parts = ["FREQ=" + freq.upper()]
    if interval != 1:
        parts.append("INTERVAL=%d" % interval)
    if expr.get("count"):
        parts.append("COUNT=%d" % int(expr["count"]))
    if expr.get("until"):
        parts.append("UNTIL=" + str(expr["until"]).replace("-", ""))
    if bymonth and (freq == "yearly" or expr.get("bymonth")):
        parts.append("BYMONTH=" + ",".join(str(m) for m in bymonth))
    if freq in ("monthly", "yearly") and bymonthday is not None:
        parts.append("BYMONTHDAY=%d" % bymonthday)
    if ordinal is not None:
        parts.append("BYDAY=%d%s" % (ordinal, RRULE_DAYS[byday[0]]))
    elif byday or freq == "weekly":
        parts.append("BYDAY=" + ",".join(RRULE_DAYS[i] for i in sorted(byday_idx)))
    if times is not None:
        parts.append("BYHOUR=%d" % times[0][0])
        parts.append("BYMINUTE=%d" % times[0][1])
    rrule = ";".join(parts)

    # Expand the first occurrences (from now on). DTSTART = the first one.
    occurrences = []
    anchor = None
    until = date.fromisoformat(expr["until"]) if expr.get("until") else None
    limit = int(expr["count"]) if expr.get("count") else 3
    d = ctx.today
    for _ in range(366 * 9):
        if until and d > until:
            break
        if _match_recurrence(d, rule):
            if times is None:
                ok_time = True
                point = d
            else:
                point, _n = localize(d, times[0][0], times[0][1], ctx.tz)
                ok_time = point >= ctx.now
            if ok_time:
                aligned = True
                if anchor is not None and interval > 1:
                    if freq == "daily":
                        aligned = (d - anchor).days % interval == 0
                    elif freq == "weekly":
                        aligned = ((ctx.start_of_week(d) - ctx.start_of_week(anchor)).days // 7) % interval == 0
                    elif freq == "monthly":
                        aligned = ((d.year - anchor.year) * 12 + d.month - anchor.month) % interval == 0
                    else:
                        aligned = (d.year - anchor.year) % interval == 0
                if aligned:
                    if anchor is None:
                        anchor = d
                    occurrences.append(point)
                    if len(occurrences) >= min(limit, 3):
                        break
        d += timedelta(days=1)
    if not occurrences:
        raise ResolveError("recurrence has no occurrences")
    first = occurrences[0]
    out = ctx.point(first)
    out.update({
        "kind": "recurrence",
        "rrule": rrule,
        "dtstart": out["value"],
        "next": [iso(o) if isinstance(o, datetime) else o.isoformat() for o in occurrences],
        "floating": True,
        "tz": ctx.tz.key,
    })
    return out


def resolve_vague_deadline(expr, ctx):
    kind = expr.get("deadline")
    which = expr.get("which", "this")
    if which not in ("this", "next"):
        raise ResolveError("vague_deadline which must be this|next")
    step = 1 if which == "next" else 0
    today = ctx.today

    def end_for(shift):
        if kind == "end_of_day":
            return today + timedelta(days=shift)
        if kind == "end_of_week":
            eow = weekday_index(ctx.prefs.get("end_of_week_day", "fri"))
            return ctx.start_of_week(today) + timedelta(days=7 * shift + (eow - ctx.week_start) % 7)
        if kind == "end_of_month":
            first = add_months(date(today.year, today.month, 1), shift)
            return last_day_of_month(first.year, first.month)
        if kind == "end_of_quarter":
            qm = (today.month - 1) // 3 * 3 + 3
            last = add_months(date(today.year, qm, 1), 3 * shift)
            return last_day_of_month(last.year, last.month)
        if kind == "end_of_year":
            return date(today.year + shift, 12, 31)
        raise ResolveError("unknown deadline %r" % (kind,))

    t = expr.get("time") or ctx.prefs.get("deadline_time", "18:00")
    h, m = parse_hhmm(t)
    d = end_for(step)
    dt, notes = localize(d, h, m, ctx.tz)
    if dt < ctx.now and which == "this":
        d = end_for(1)
        dt, notes = localize(d, h, m, ctx.tz)
        notes = notes + ["rolled_over_to_next_period"]
    out = ctx.point(dt, notes)
    out["kind"] = "vague_deadline"
    return out


RESOLVERS = {
    "absolute": resolve_absolute,
    "relative": resolve_relative,
    "weekday": resolve_weekday,
    "part_of_day": resolve_part_of_day,
    "duration": resolve_duration,
    "range": resolve_range,
    "recurrence": resolve_recurrence,
    "vague_deadline": resolve_vague_deadline,
}


def resolve_one(expr, ctx):
    if not isinstance(expr, dict):
        raise ResolveError("each expression must be a JSON object")
    kind = expr.get("kind")
    if kind not in RESOLVERS:
        raise ResolveError("unknown kind %r" % (kind,))
    local_ctx = ctx
    if expr.get("tz"):
        try:
            local_ctx = ctx.with_tz(ZoneInfo(expr["tz"]))
        except (ZoneInfoNotFoundError, ValueError):
            raise ResolveError("unknown time zone %r" % (expr["tz"],))
    result = RESOLVERS[kind](expr, local_ctx)
    if local_ctx is not ctx and result.get("granularity") == "datetime" and "value" in result:
        result["user_value"] = iso(datetime.fromisoformat(result["value"]).astimezone(ctx.tz))
    return result


def resolve(expr, now, tz_name, prefs=None, lang="en"):
    """Library entry point: resolve one expression; returns a result dict."""
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return {"error": "unknown time zone %r" % (tz_name,)}
    if isinstance(now, str):
        now = datetime.fromisoformat(now)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    ctx = Ctx(now, tz, merge_prefs(DEFAULT_PREFS, prefs), lang)
    try:
        out = resolve_one(expr, ctx)
    except ResolveError as exc:
        out = {"error": str(exc)}
    except (TypeError, ValueError, KeyError) as exc:
        out = {"error": "bad expression: %s" % exc}
    if isinstance(expr, dict) and expr.get("raw_span"):
        out["raw_span"] = expr["raw_span"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Resolve TemporalExpr JSON (stdin) to ISO 8601.")
    ap.add_argument("--now", help="current moment, ISO 8601 with offset (default: system clock)")
    ap.add_argument("--tz", required=True, help="user's IANA time zone, e.g. Europe/Moscow")
    ap.add_argument("--prefs", help="JSON object or path to a JSON file with preference overrides")
    ap.add_argument("--next-rule", choices=["nearest", "next_week"],
                    help="how to read 'next <weekday>' / 'следующий <день>' (default: ask)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en", help="language of display strings")
    ap.add_argument("--input", help="read JSON from this file instead of stdin")
    args = ap.parse_args(argv)

    def fail(message):
        sys.stderr.write(message + "\n")
        return 2

    prefs = {}
    if args.prefs:
        text = args.prefs
        try:
            if not text.lstrip().startswith("{"):
                with open(text, encoding="utf-8") as fh:
                    text = fh.read()
            prefs = json.loads(text)
        except (OSError, ValueError) as exc:
            return fail("--prefs must be a JSON object or a JSON file: %s" % exc)
        if not isinstance(prefs, dict):
            return fail("--prefs must be a JSON object")
    if args.next_rule:
        prefs["next_weekday_rule"] = args.next_rule
    try:
        tz = ZoneInfo(args.tz)
    except (ZoneInfoNotFoundError, ValueError):
        return fail("unknown time zone: %s" % args.tz)
    try:
        now = datetime.fromisoformat(args.now) if args.now else datetime.now(tz)
    except ValueError:
        return fail("--now must be ISO 8601, e.g. 2026-12-01T09:48:00+03:00: %r" % args.now)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)

    if args.input:
        try:
            with open(args.input, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            return fail("--input: %s" % exc)
    else:
        raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return fail("input is not valid JSON: %s" % exc)

    def run(items):
        return [resolve(e, now, args.tz, prefs, args.lang) for e in items]

    if isinstance(data, list):
        out = run(data)
        errors = any("error" in r for r in out)
    elif isinstance(data, dict) and "exprs" in data:
        results = run(data["exprs"])
        out = {"now": iso(now.astimezone(tz)), "tz": args.tz, "results": results}
        errors = any("error" in r for r in results)
    else:
        out = resolve(data, now, args.tz, prefs, args.lang)
        errors = "error" in out
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
