"""Tests for temporal-extract-compute/scripts/check_weekdays.py."""

import importlib.util
import os
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, ".agents", "skills", "temporal-extract-compute", "scripts", "check_weekdays.py")
spec = importlib.util.spec_from_file_location("lhs_check_weekdays", SCRIPT)
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)

REF = date(2026, 12, 1)


def pairs(text):
    return [(f["date"], f["stated_weekday"], f["ok"]) for f in cw.check(text, REF)]


class CheckWeekdaysTest(unittest.TestCase):
    def test_russian_mismatch(self):
        self.assertEqual(pairs("Встреча в пятницу, 3 декабря, в 15:00."),
                         [("2026-12-03", "fri", False)])

    def test_russian_ok_forms(self):
        text = "Во вторник 1 декабря; 3 декабря (чт); пт 04.12.2026; 3 декабря, четверг; сб, 5 дек."
        found = pairs(text)
        self.assertEqual(len(found), 5)
        self.assertTrue(all(ok for _, _, ok in found), found)

    def test_english_forms(self):
        text = "Friday, December 3, 2026. Thu 2026-12-03. Dec 10 (Wed). Fri, 4 Dec 2026."
        self.assertEqual(pairs(text), [
            ("2026-12-03", "fri", False),
            ("2026-12-03", "thu", True),
            ("2026-12-10", "wed", False),
            ("2026-12-04", "fri", True),
        ])

    def test_year_inferred_closest_to_now(self):
        found = cw.check("пятница, 1 января", REF)
        self.assertEqual(found[0]["date"], "2027-01-01")
        self.assertTrue(found[0]["ok"])
        self.assertTrue(found[0]["year_inferred"])

    def test_leap_day(self):
        self.assertEqual(pairs("вторник, 29 февраля 2028"), [("2028-02-29", "tue", True)])
        self.assertIn("error", cw.check("вторник, 29 февраля 2027", REF)[0])

    def test_no_false_positive_without_weekday(self):
        self.assertEqual(pairs("Сдать отчёт 3 декабря в 15:00, версия 3.12."), [])

    def test_cli_exit_codes(self):
        self.assertEqual(cw.main(["--now", "2026-12-01", os.devnull]), 0)


if __name__ == "__main__":
    unittest.main()
