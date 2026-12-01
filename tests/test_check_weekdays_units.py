"""Focused tests for temporal-extract-compute/scripts/check_weekdays.py.

Expected weekdays come from datetime, never from mental arithmetic.
"""

import json
import os
import shutil
import tempfile
import unittest
from datetime import date

from tests.support import CHECK_WEEKDAYS, load, run_py

CW = load(CHECK_WEEKDAYS)
REF = date(2026, 12, 1)

RU_WD = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
RU_WD_ACC = ["понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"]
RU_WD_SHORT = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
RU_MON_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
              "сентября", "октября", "ноября", "декабря"]
EN_WD = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EN_MON = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def found(text, ref=REF):
    return [(f.get("date"), f.get("stated_weekday"), f.get("ok")) for f in CW.check(text, ref)]


class RussianFormatsTest(unittest.TestCase):
    def test_every_genitive_month(self):
        for month in range(1, 13):
            d = date(2027, month, 14)
            wd = d.weekday()
            with self.subTest(month=month):
                text = "%s, %d %s %d" % (RU_WD[wd], d.day, RU_MON_GEN[month - 1], d.year)
                self.assertEqual(found(text), [(d.isoformat(), CODES[wd], True)])
                wrong = "%s, %d %s %d" % (RU_WD[(wd + 1) % 7], d.day, RU_MON_GEN[month - 1], d.year)
                self.assertEqual(found(wrong), [(d.isoformat(), CODES[(wd + 1) % 7], False)])

    def test_accusative_after_preposition(self):
        for wd in range(7):
            d = date(2026, 12, 7 + wd)  # Mon 7 Dec .. Sun 13 Dec
            with self.subTest(wd=wd):
                self.assertEqual(d.weekday(), wd)
                self.assertEqual(found("в %s %d декабря" % (RU_WD_ACC[wd], d.day)),
                                 [(d.isoformat(), CODES[wd], True)])

    def test_short_weekdays_and_numeric_dates(self):
        cases = ["пт 04.12.2026", "пт 4.12", "пт 04.12.26", "пт, 04/12/2026", "Пт. 4.12"]
        for text in cases:
            with self.subTest(text):
                self.assertEqual(found(text), [("2026-12-04", "fri", True)])
        for wd in range(7):
            d = date(2026, 12, 7 + wd)
            with self.subTest(short=RU_WD_SHORT[wd]):
                self.assertEqual(found("%s %02d.12" % (RU_WD_SHORT[wd], d.day)), [(d.isoformat(), CODES[wd], True)])

    def test_date_first_forms(self):
        for text in ["3 декабря (чт)", "3 декабря, четверг", "3 дек. (чт)", "3-го декабря, четверг",
                     "03.12.2026 (чт)", "2026-12-03, четверг"]:
            with self.subTest(text):
                self.assertEqual(found(text), [("2026-12-03", "thu", True)])

    def test_month_abbreviations(self):
        cases = [("сб, 5 дек.", "2026-12-05", "sat"), ("пн, 7 сент. 2026", "2026-09-07", "mon"),
                 ("ср, 4 нояб. 2026", "2026-11-04", "wed"), ("вс, 1 фев 2026", "2026-02-01", "sun"),
                 ("чт, 1 янв 2026", "2026-01-01", "thu")]
        for text, iso, wd in cases:
            with self.subTest(text):
                self.assertEqual(date.fromisoformat(iso).weekday(), CODES.index(wd))
                self.assertEqual(found(text), [(iso, wd, True)])

    def test_year_suffix_and_case(self):
        self.assertEqual(found("четверг, 3 декабря 2026 г."), [("2026-12-03", "thu", True)])
        self.assertEqual(found("ПЯТНИЦА, 3 ДЕКАБРЯ 2026 ГОДА"), [("2026-12-03", "fri", False)])

    def test_classic_mismatch(self):
        res = CW.check("Встреча в пятницу, 3 декабря, в 15:00.", REF)
        self.assertEqual(len(res), 1)
        self.assertEqual((res[0]["stated_weekday"], res[0]["actual_weekday"], res[0]["ok"]), ("fri", "thu", False))
        self.assertTrue(res[0]["year_inferred"])


class EnglishFormatsTest(unittest.TestCase):
    def test_full_names_every_month(self):
        for month in range(1, 13):
            d = date(2027, month, 3)
            wd = d.weekday()
            with self.subTest(month=month):
                self.assertEqual(found("%s, %s %d, %d" % (EN_WD[wd], EN_MON[month - 1], d.day, d.year)),
                                 [(d.isoformat(), CODES[wd], True)])
                self.assertEqual(found("%s, %d %s %d" % (EN_WD[wd], d.day, EN_MON[month - 1], d.year)),
                                 [(d.isoformat(), CODES[wd], True)])

    def test_short_and_ordinal_forms(self):
        cases = ["Thu 2026-12-03", "Thu, Dec 3", "Thurs. Dec 3rd", "Dec 3 (Thu)", "December 3rd, Thursday",
                 "Thursday the 3rd December", "thu 3 dec 2026", "Thur, 3/12/2026"]
        for text in cases:
            with self.subTest(text):
                self.assertEqual(found(text), [("2026-12-03", "thu", True)])

    def test_abbreviations(self):
        long_abbr = ["Mon.", "Tues", "Wed.", "Thurs", "Fri.", "Sat.", "Sun."]
        for day in range(6, 13):  # one full week of September 2027
            d = date(2027, 9, day)
            wd = d.weekday()
            with self.subTest(day=day):
                self.assertEqual(found("%s, Sept %d, 2027" % (long_abbr[wd], day)), [(d.isoformat(), CODES[wd], True)])
                self.assertEqual(found("%s %d Sep 2027" % (CODES[wd], day)), [(d.isoformat(), CODES[wd], True)])

    def test_mismatches(self):
        self.assertEqual(found("Friday, December 3, 2026"), [("2026-12-03", "fri", False)])
        self.assertEqual(found("Dec 10 (Wed)"), [("2026-12-10", "wed", False)])


class MultiplePairsTest(unittest.TestCase):
    def test_order_and_mix(self):
        text = ("План: пн, 7 декабря — созвон; Fri, 4 Dec 2026 — review;\n"
                "в пятницу 3.12 — дедлайн; Sunday, December 13 — rest. Also Dec 10 (Thu).")
        self.assertEqual(found(text), [
            ("2026-12-07", "mon", True),
            ("2026-12-04", "fri", True),
            ("2026-12-03", "fri", False),
            ("2026-12-13", "sun", True),
            ("2026-12-10", "thu", True),
        ])

    def test_pairs_do_not_overlap(self):
        res = CW.check("пятница, 4 декабря, суббота, 5 декабря", REF)
        self.assertEqual([(r["date"], r["stated_weekday"]) for r in res],
                         [("2026-12-04", "fri"), ("2026-12-05", "sat")])
        self.assertTrue(all(r["ok"] for r in res))

    def test_findings_carry_positions(self):
        text = "x пт 4.12 y сб 5.12"
        starts = [r["start"] for r in CW.check(text, REF)]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(text[starts[0]:starts[0] + 2], "пт")


class YearInferenceTest(unittest.TestCase):
    def test_closest_year(self):
        res = CW.check("пятница, 1 января", REF)[0]
        self.assertEqual((res["date"], res["ok"], res["year_inferred"]), ("2027-01-01", True, True))
        res = CW.check("Mon, Nov 30", REF)[0]
        self.assertEqual((res["date"], res["ok"]), ("2026-11-30", True))

    def test_explicit_year_not_inferred(self):
        res = CW.check("вторник, 1 декабря 2026", REF)[0]
        self.assertFalse(res["year_inferred"])

    def test_impossible_dates(self):
        self.assertIn("error", CW.check("вторник, 29 февраля 2027", REF)[0])
        self.assertIn("error", CW.check("пт 31.11", REF)[0])
        self.assertEqual(found("вторник, 29 февраля 2028"), [("2028-02-29", "tue", True)])


class FalsePositiveTest(unittest.TestCase):
    def test_no_weekday_no_finding(self):
        for text in ["Сдать отчёт 3 декабря в 15:00, версия 3.12.", "Deadline: December 3, 2026.",
                     "март 2027", "May 5", "2026-12-03"]:
            with self.subTest(text):
                self.assertEqual(found(text), [])

    def test_weekday_letters_inside_words(self):
        for text in ["опт 3.12", "аптека 04.12", "scrambled 3 Dec", "Sunday's 3.12 notes", "Monday-ish 4.12"]:
            with self.subTest(text):
                self.assertEqual(found(text), [])

    def test_times_and_non_dates(self):
        for text in ["пятница 15.30", "сб 10:30", "Fri 25.13.2026", "Sat 0.0", "вт 3:12", "Wed 12.2026"]:
            with self.subTest(text):
                self.assertEqual(found(text), [])

    def test_weekday_far_from_date(self):
        self.assertEqual(found("В пятницу обсудим, что сдать 3 декабря."), [])
        self.assertEqual(found("Friday we talk; due December 3."), [])


class CLITest(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", stdin="четверг, 3 декабря")[0], 0)
        code, out, _ = run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", stdin="пятница, 3 декабря")
        self.assertEqual(code, 1)
        self.assertIn("MISMATCH", out)
        self.assertIn("2026-12-03 is a thu, not fri (year inferred)", out)
        self.assertIn("checked 1 weekday/date pair(s), 1 mismatch(es)", out)

    def test_impossible_date_is_a_mismatch(self):
        code, out, _ = run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", stdin="вторник, 29 февраля 2027")
        self.assertEqual(code, 1)
        self.assertIn("no such date", out)

    def test_empty_input(self):
        code, out, _ = run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", stdin="")
        self.assertEqual(code, 0)
        self.assertIn("checked 0", out)

    def test_json_output(self):
        code, out, _ = run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", "--json",
                              stdin="пятница, 3 декабря; пт, 4 декабря")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual((data["checked"], data["mismatches"]), (2, 1))
        self.assertEqual(data["findings"][0]["text"], "пятница, 3 декабря")

    def test_file_argument(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "answer.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("Thu, 3 Dec 2026")
            self.assertEqual(run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", path)[0], 0)
        finally:
            shutil.rmtree(tmp)

    def test_bad_input_exits_two(self):
        code, _, err = run_py(CHECK_WEEKDAYS, "--now", "tomorrow", stdin="")
        self.assertEqual(code, 2)
        self.assertIn("--now", err)
        code, _, err = run_py(CHECK_WEEKDAYS, "--now", "2026-12-01", "/nonexistent/answer.txt")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_now_accepts_datetime(self):
        self.assertEqual(run_py(CHECK_WEEKDAYS, "--now", "2026-12-01T09:48:00+03:00",
                                stdin="пятница, 1 января")[0], 0)


if __name__ == "__main__":
    unittest.main()
