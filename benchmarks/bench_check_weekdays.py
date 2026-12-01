"""check_weekdays.py throughput on a generated 1 MB RU/EN text and on typical answers."""

import random
from datetime import date, timedelta

from benchmarks.common import CHECK_WEEKDAYS, load, now_ns, summarize

REF = date(2026, 12, 1)
RU_WD = ["понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"]
RU_MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
          "октября", "ноября", "декабря"]
EN_WD = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EN_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FILLER_RU = [
    "Обсудили план релиза и договорились о сроках.", "Нужно проверить отчёт и отправить его команде.",
    "Версия 3.12 вышла вчера, обновление займёт минут 15.", "Встреча перенесена, детали в календаре.",
    "Купить молоко, хлеб и 2 кг яблок.", "Счёт на 1250 рублей оплачен 14.11.",
]
FILLER_EN = [
    "We reviewed the roadmap and agreed on next steps.", "Please send the draft by the end of the day.",
    "Version 2.4 fixes 12 bugs and adds 3 features.", "The call moved; see the calendar for details.",
    "Groceries: milk, bread, 2 lb of apples.", "Invoice #4471 paid on 11/14.",
]

TYPICAL_ANSWERS = [
    "Готово: встреча с Анной в четверг, 3 декабря, в 14:00. Напомню за час.",
    "Next review is on Friday, December 4, 2026 at 10:00. I added it to your calendar.",
    "План на неделю:\n- пн, 7 декабря — созвон с командой\n- ср, 9 декабря — сдать отчёт\n"
    "- пт 11.12 — ретро\nОстальное без дат.",
    "Your flights: Thu 2026-12-10 08:15 → Sat 2026-12-12 19:40. Hotel check-in Thu, Dec 10.",
    "Напоминаю: оплатить счёт до 15 декабря. Следующий платёж — 15 января.",
    "Sure! I can't find any weekday/date pairs to check in a message like this, which is the common case.",
    "Дедлайн по проекту — 31 декабря (чт). Промежуточная проверка в пятницу, 18 декабря.",
    "Schedule: Mon Dec 14 – kickoff; Tue Dec 15 – design review; Wed Dec 16 – demo; Thu Dec 17 – retro.",
]


def pair(rng):
    d = REF + timedelta(days=rng.randrange(-200, 400))
    wd = d.weekday() if rng.random() < 0.8 else (d.weekday() + 1) % 7  # ~20% mismatches
    shape = rng.randrange(5)
    if shape == 0:
        return "в %s, %d %s" % (RU_WD[wd], d.day, RU_MON[d.month - 1])
    if shape == 1:
        return "%s, %d %s %d" % (EN_WD[wd], d.day, EN_MON[d.month - 1], d.year)
    if shape == 2:
        return "%s %02d.%02d.%d" % (["пн", "вт", "ср", "чт", "пт", "сб", "вс"][wd], d.day, d.month, d.year)
    if shape == 3:
        return "%s %d (%s)" % (EN_MON[d.month - 1], d.day, EN_WD[wd][:3])
    return "%s (%s)" % (d.isoformat(), ["пн", "вт", "ср", "чт", "пт", "сб", "вс"][wd])


def generate_text(size_bytes=1_000_000, seed=42):
    """Deterministic mixed RU/EN text of about `size_bytes` UTF-8 bytes, ~1 pair per 6 sentences.
    Returns (text, number of weekday/date pairs inserted)."""
    rng = random.Random(seed)
    parts, size = [], 0
    pairs = 0
    while size < size_bytes:
        if rng.random() < 0.17:
            pairs += 1
            s = "Итак, %s." % pair(rng) if rng.random() < 0.5 else "Note: %s." % pair(rng)
        else:
            s = rng.choice(FILLER_RU if rng.random() < 0.5 else FILLER_EN)
        s += "\n" if rng.random() < 0.15 else " "
        parts.append(s)
        size += len(s.encode("utf-8"))
    return "".join(parts), pairs


def bulk(repeats):
    check = load(CHECK_WEEKDAYS).check
    text, inserted = generate_text()
    nbytes = len(text.encode("utf-8"))
    check(text[:10000], REF)  # warm-up
    samples, found = [], 0
    for _ in range(repeats):
        t0 = now_ns()
        found = len(check(text, REF))
        samples.append((now_ns() - t0) / 1e9)
    out = summarize(samples)
    out["bytes"] = nbytes
    out["pairs_inserted"] = inserted
    out["pairs_found"] = found
    out["mb_per_s_median"] = round(nbytes / 1e6 / (out["p50_ms"] / 1000.0), 3)
    out["mb_per_s_best"] = round(nbytes / 1e6 / (out["min_ms"] / 1000.0), 3)
    return out


def typical(repeats):
    check = load(CHECK_WEEKDAYS).check
    for a in TYPICAL_ANSWERS:
        check(a, REF)
    samples = []
    for _ in range(repeats):
        for a in TYPICAL_ANSWERS:
            t0 = now_ns()
            check(a, REF)
            samples.append((now_ns() - t0) / 1e9)
    out = summarize(samples)
    out["answers"] = len(TYPICAL_ANSWERS)
    out["avg_answer_bytes"] = int(sum(len(a.encode("utf-8")) for a in TYPICAL_ANSWERS) / len(TYPICAL_ANSWERS))
    return out


def run(quick=False):
    return {"bulk_1mb": bulk(2 if quick else 5), "typical_answers": typical(50 if quick else 300)}
