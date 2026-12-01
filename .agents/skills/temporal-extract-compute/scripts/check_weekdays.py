#!/usr/bin/env python3
"""Find "weekday + date" pairs in Russian or English text and report mismatches.

Catches the classic model error: "пятница, 3 декабря" when 3 December 2026 is a Thursday.
Standard library only.

Usage:
  python3 check_weekdays.py --now 2026-12-01 < answer.txt
  python3 check_weekdays.py --now 2026-12-01 --json answer.txt

Recognised shapes (case-insensitive, optional commas/parentheses):
  пятница, 3 декабря [2026]      в пятницу 3.12          пт 03.12.2026
  3 декабря (чт)                 3 декабря, четверг      Fri, 3 Dec 2026
  Friday, December 3[, 2026]     Dec 3 (Thu)             Thu 2026-12-03
A date without a year takes the year that puts it closest to --now.
Exit code: 0 = no mismatches, 1 = mismatches found, 2 = bad input.
"""

import argparse
import json
import re
import sys
from datetime import date

WD_FORMS = [
    # Russian: nominative, accusative, genitive, abbreviations; English: full and short.
    ("mon", ["понедельник", "понедельника", "пн", "monday", "mon"]),
    ("tue", ["вторник", "вторника", "вт", "tuesday", "tues", "tue"]),
    ("wed", ["среда", "среду", "среды", "ср", "wednesday", "wed"]),
    ("thu", ["четверг", "четверга", "чт", "thursday", "thurs", "thur", "thu"]),
    ("fri", ["пятница", "пятницу", "пятницы", "пт", "friday", "fri"]),
    ("sat", ["суббота", "субботу", "субботы", "сб", "saturday", "sat"]),
    ("sun", ["воскресенье", "воскресенья", "вс", "sunday", "sun"]),
]
WEEKDAYS = [w for w, _ in WD_FORMS]
WD_LOOKUP = {form: wd for wd, forms in WD_FORMS for form in forms}

MONTH_FORMS = [
    ["января", "январь", "янв", "january", "jan"],
    ["февраля", "февраль", "фев", "февр", "february", "feb"],
    ["марта", "март", "мар", "march", "mar"],
    ["апреля", "апрель", "апр", "april", "apr"],
    ["мая", "май", "may"],
    ["июня", "июнь", "июн", "june", "jun"],
    ["июля", "июль", "июл", "july", "jul"],
    ["августа", "август", "авг", "august", "aug"],
    ["сентября", "сентябрь", "сен", "сент", "september", "sept", "sep"],
    ["октября", "октябрь", "окт", "october", "oct"],
    ["ноября", "ноябрь", "ноя", "нояб", "november", "nov"],
    ["декабря", "декабрь", "дек", "december", "dec"],
]
MONTH_LOOKUP = {form: i + 1 for i, forms in enumerate(MONTH_FORMS) for form in forms}


def alternation(words):
    return "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))


# Letters on both sides must not continue a word ("пт" inside "пткрыть" etc.).
L = r"(?<![A-Za-zА-Яа-яЁё])"
R = r"(?![A-Za-zА-Яа-яЁё])"
WD = L + r"(?P<wd>" + alternation(WD_LOOKUP) + r")\.?" + R
MON = L + r"(?P<mon>" + alternation(MONTH_LOOKUP) + r")\.?" + R
DAY = r"(?P<day>[0-3]?\d)(?:-?(?:го|е|st|nd|rd|th))?"
YEAR = r"(?P<year>(?:19|20)\d\d)"

DATE_SHAPES = [
    # 3 декабря 2026 / 3 Dec 2026
    DAY + r"\s+" + MON + r"(?:,?\s+" + YEAR + r")?(?:\s*(?:г\.|года))?",
    # December 3, 2026
    MON + r"\s+" + DAY + r"(?:,?\s+" + YEAR + r")?",
    # 2026-12-03
    r"(?P<iy>(?:19|20)\d\d)-(?P<im>[01]\d)-(?P<id>[0-3]\d)",
    # 03.12.2026 / 3.12 / 3/12/2026 (day first)
    r"(?<![\d.])(?P<nd>[0-3]?\d)[./](?P<nm>[01]?\d)(?:[./](?P<ny>(?:19|20)?\d\d))?(?![\d])",
]


def named(pattern, suffix):
    return re.sub(r"\(\?P<(\w+)>", lambda m: "(?P<%s_%s>" % (m.group(1), suffix), pattern)


def build_patterns():
    pats = []
    for i, shape in enumerate(DATE_SHAPES):
        # weekday first: "пятница, 3 декабря", "в пятницу 3.12", "Fri, Dec 3"
        pats.append(re.compile(named(WD, "a") + r"\s*,?\s*(?:the\s+)?" + named(shape, "a%d" % i),
                               re.IGNORECASE))
        # date first: "3 декабря (чт)", "3 декабря, четверг", "Dec 3 (Thu)"
        pats.append(re.compile(named(shape, "b%d" % i) + r"\s*(?:,\s*|\(\s*)" + named(WD, "b") + r"\s*\)?",
                               re.IGNORECASE))
    return pats


PATTERNS = build_patterns()


def pick(groups, base):
    for key, val in groups.items():
        if val is not None and (key == base or key.startswith(base + "_")):
            return val
    return None


def closest_year(month, day, ref):
    best = None
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if best is None or abs((d - ref).days) < abs((best - ref).days):
            best = d
    return best


def parse_match(m, ref):
    g = m.groupdict()
    wd = WD_LOOKUP[pick(g, "wd").lower()]
    if pick(g, "iy"):
        y, mo, d = int(pick(g, "iy")), int(pick(g, "im")), int(pick(g, "id"))
    elif pick(g, "nd"):
        d, mo = int(pick(g, "nd")), int(pick(g, "nm"))
        ny = pick(g, "ny")
        y = None if ny is None else (int(ny) + 2000 if len(ny) == 2 else int(ny))
    else:
        d, mo = int(pick(g, "day")), MONTH_LOOKUP[pick(g, "mon").lower()]
        y = int(pick(g, "year")) if pick(g, "year") else None
    if not (1 <= mo <= 12):
        return None
    if y is None:
        when = closest_year(mo, d, ref)
        if when is None:
            return {"text": m.group(0), "error": "no such date"}
        inferred = True
    else:
        try:
            when = date(y, mo, d)
        except ValueError:
            return {"text": m.group(0), "error": "no such date"}
        inferred = False
    actual = WEEKDAYS[when.weekday()]
    return {
        "text": m.group(0).strip(),
        "start": m.start(),
        "date": when.isoformat(),
        "year_inferred": inferred,
        "stated_weekday": wd,
        "actual_weekday": actual,
        "ok": wd == actual,
    }


def check(text, ref):
    found = []
    taken = []
    for pat in PATTERNS:
        for m in pat.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            res = parse_match(m, ref)
            if res is None:
                continue
            taken.append((m.start(), m.end()))
            found.append(res)
    found.sort(key=lambda r: r.get("start", 0))
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check weekday/date pairs in text.")
    ap.add_argument("file", nargs="?", help="text file (default: stdin)")
    ap.add_argument("--now", help="reference date YYYY-MM-DD for dates without a year (default: today)")
    ap.add_argument("--json", action="store_true", help="print all findings as JSON")
    args = ap.parse_args(argv)
    try:
        ref = date.fromisoformat(args.now[:10]) if args.now else date.today()
    except ValueError:
        sys.stderr.write("--now must start with YYYY-MM-DD\n")
        return 2
    if args.file:
        try:
            with open(args.file, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            sys.stderr.write("cannot read %s: %s\n" % (args.file, exc))
            return 2
    else:
        text = sys.stdin.read()
    found = check(text, ref)
    bad = [f for f in found if not f.get("ok")]
    if args.json:
        json.dump({"checked": len(found), "mismatches": len(bad), "findings": found},
                  sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        for f in bad:
            if "error" in f:
                print("MISMATCH %r: %s" % (f["text"], f["error"]))
            else:
                print("MISMATCH %r: %s is a %s, not %s%s" % (
                    f["text"], f["date"], f["actual_weekday"], f["stated_weekday"],
                    " (year inferred)" if f["year_inferred"] else ""))
        print("checked %d weekday/date pair(s), %d mismatch(es)" % (len(found), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
