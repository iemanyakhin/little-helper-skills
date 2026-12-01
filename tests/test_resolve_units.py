"""Focused unit tests for temporal-extract-compute/scripts/resolve.py.

One test per expression kind and per edge case; assets/examples.jsonl is covered by
test_resolve.py. Calendar facts used below (checked with datetime, not by hand):
2026-12-01 is a Tuesday; Europe/Berlin springs forward on 2027-03-28 and falls back on
2027-10-31; America/New_York falls back on 2026-11-01 and springs forward on 2027-03-14.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime

from tests.support import RESOLVE, load, run_py

R = load(RESOLVE)

NOW = "2026-12-01T09:48:00+03:00"  # Tue, Europe/Moscow (no DST)
MSK = "Europe/Moscow"
BER = "Europe/Berlin"
NYC = "America/New_York"


class Base(unittest.TestCase):
    def r(self, expr, now=NOW, tz=MSK, prefs=None, lang="en"):
        return R.resolve(expr, now, tz, prefs, lang)

    def ok(self, expr, **kw):
        out = self.r(expr, **kw)
        self.assertNotIn("error", out, out)
        self.assertNotIn("ambiguous", out, out)
        return out

    def value(self, expr, **kw):
        return self.ok(expr, **kw)["value"]

    def amb(self, expr, **kw):
        out = self.r(expr, **kw)
        self.assertIn("ambiguous", out, out)
        self.assertIsInstance(out.get("question"), str)
        return [o.get("value") or o.get("start") or o.get("time") for o in out["ambiguous"]]

    def err(self, expr, fragment="", **kw):
        out = self.r(expr, **kw)
        self.assertIn("error", out, out)
        self.assertIn(fragment, out["error"])
        return out["error"]


class AbsoluteTest(Base):
    def test_full_date_string(self):
        out = self.ok({"kind": "absolute", "date": "2026-12-25"})
        self.assertEqual((out["value"], out["granularity"], out["weekday"]), ("2026-12-25", "date", "fri"))
        self.assertNotIn("past", out)

    def test_date_object_without_year_takes_next_occurrence(self):
        self.assertEqual(self.value({"kind": "absolute", "date": {"month": 3, "day": 8}}), "2027-03-08")
        self.assertEqual(self.value({"kind": "absolute", "date": {"month": 12, "day": 1}}), "2026-12-01")

    def test_day_of_month_only(self):
        self.assertEqual(self.value({"kind": "absolute", "date": {"day": 15}}), "2026-12-15")
        # 31st in February: skips to the next month that has it.
        self.assertEqual(self.value({"kind": "absolute", "date": {"day": 31}},
                                    now="2027-02-10T10:00:00+03:00"), "2027-03-31")

    def test_time_only_today_or_tomorrow(self):
        self.assertEqual(self.value({"kind": "absolute", "time": "15:30"}), "2026-12-01T15:30:00+03:00")
        self.assertEqual(self.value({"kind": "absolute", "time": "08:00"}), "2026-12-02T08:00:00+03:00")

    def test_date_with_time_and_past_flag(self):
        out = self.ok({"kind": "absolute", "date": "2026-11-30", "time": "10:00"})
        self.assertEqual(out["value"], "2026-11-30T10:00:00+03:00")
        self.assertTrue(out["past"])

    def test_display_languages(self):
        expr = {"kind": "absolute", "date": "2026-12-03", "time": "14:00"}
        self.assertEqual(self.ok(expr)["display"], "Thu, 3 Dec 2026, 14:00")
        self.assertEqual(self.ok(expr, lang="ru")["display"], "чт, 3 дек 2026, 14:00")

    def test_invalid_dates(self):
        self.err({"kind": "absolute", "date": "2027-02-29"}, "invalid date")
        self.err({"kind": "absolute", "date": "2027-04-31"}, "invalid date")
        self.err({"kind": "absolute", "date": "2026-13-01"}, "invalid date")
        self.err({"kind": "absolute", "date": "tomorrow"}, "expected YYYY-MM-DD")
        self.err({"kind": "absolute", "date": {"month": 3}}, "needs at least a day")
        self.err({"kind": "absolute"}, "needs a date or a time")

    def test_bad_times(self):
        self.err({"kind": "absolute", "time": "25:00"}, "out of range")
        self.err({"kind": "absolute", "time": "24:30"}, "out of range")
        self.err({"kind": "absolute", "time": "9am"}, "bad time")

    def test_24_00_is_next_midnight(self):
        self.assertEqual(self.value({"kind": "absolute", "date": "2026-12-31", "time": "24:00"}),
                         "2027-01-01T00:00:00+03:00")

    def test_other_time_zone_gives_user_value(self):
        out = self.ok({"kind": "absolute", "time": "15:00", "tz": BER})
        self.assertEqual(out["value"], "2026-12-01T15:00:00+01:00")
        self.assertEqual(out["user_value"], "2026-12-01T17:00:00+03:00")
        self.err({"kind": "absolute", "time": "15:00", "tz": "Mars/Olympus"}, "unknown time zone")


class LeapYearTest(Base):
    def test_feb_29_exists_only_in_leap_years(self):
        out = self.ok({"kind": "absolute", "date": "2028-02-29"})
        self.assertEqual(out["weekday"], "tue")
        for year in (2027, 2029, 2100):
            with self.subTest(year):
                self.err({"kind": "absolute", "date": "%d-02-29" % year}, "invalid date")
        self.assertEqual(self.value({"kind": "absolute", "date": "2000-02-29"}), "2000-02-29")

    def test_feb_29_without_year_finds_next_leap_year(self):
        self.assertEqual(self.value({"kind": "absolute", "date": {"month": 2, "day": 29}}), "2028-02-29")

    def test_month_and_year_offsets_clamp(self):
        cases = [
            ("2027-01-31T12:00:00+03:00", {"months": 1}, "2027-02-28"),
            ("2028-01-31T12:00:00+03:00", {"months": 1}, "2028-02-29"),
            ("2028-02-29T12:00:00+03:00", {"years": 1}, "2029-02-28"),
            ("2028-02-29T12:00:00+03:00", {"years": 4}, "2032-02-29"),
            ("2027-03-31T12:00:00+03:00", {"months": 1}, "2027-04-30"),
            ("2026-12-31T12:00:00+03:00", {"months": 2}, "2027-02-28"),
            ("2027-03-31T12:00:00+03:00", {"months": -1}, "2027-02-28"),
        ]
        for now, off, expected in cases:
            with self.subTest(now=now, off=off):
                self.assertEqual(self.value({"kind": "relative", "offset": off}, now=now), expected)

    def test_end_of_february_deadline(self):
        expr = {"kind": "vague_deadline", "deadline": "end_of_month"}
        self.assertEqual(self.value(expr, now="2027-02-10T10:00:00+03:00"), "2027-02-28T18:00:00+03:00")
        self.assertEqual(self.value(expr, now="2028-02-10T10:00:00+03:00"), "2028-02-29T18:00:00+03:00")


class YearBoundaryTest(Base):
    EVE = "2026-12-31T10:00:00+03:00"  # Thursday

    def test_tomorrow_on_new_years_eve(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"days": 1}}, now=self.EVE), "2027-01-01")

    def test_next_week_and_month_cross_year(self):
        out = self.ok({"kind": "range", "period": "next_week"}, now="2026-12-29T10:00:00+03:00")
        self.assertEqual((out["start"], out["end"]), ("2027-01-04", "2027-01-10"))
        out = self.ok({"kind": "range", "period": "next_month"})
        self.assertEqual((out["start"], out["end"]), ("2027-01-01", "2027-01-31"))
        out = self.ok({"kind": "range", "period": "next_quarter"})
        self.assertEqual((out["start"], out["end"]), ("2027-01-01", "2027-03-31"))
        out = self.ok({"kind": "range", "period": "next_year"})
        self.assertEqual((out["start"], out["end"]), ("2027-01-01", "2027-12-31"))

    def test_quarter_deadline_rolls_into_next_year(self):
        out = self.ok({"kind": "vague_deadline", "deadline": "end_of_quarter"}, now="2026-12-31T19:00:00+03:00")
        self.assertEqual(out["value"], "2027-03-31T18:00:00+03:00")
        self.assertIn("rolled_over_to_next_period", out["notes"])

    def test_last_week_of_year_weekday(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "mon", "which": "next"},
                                    now="2026-12-29T12:00:00+03:00"), "2027-01-04")


class RelativeTest(Base):
    def test_days_and_negative_days(self):
        out = self.ok({"kind": "relative", "offset": {"days": 1}})
        self.assertEqual((out["value"], out["granularity"]), ("2026-12-02", "date"))
        out = self.ok({"kind": "relative", "offset": {"days": -1}})
        self.assertEqual(out["value"], "2026-11-30")
        self.assertTrue(out["past"])

    def test_elapsed_hours_and_minutes(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"hours": 2}}), "2026-12-01T11:48:00+03:00")
        self.assertEqual(self.value({"kind": "relative", "offset": {"minutes": 90}}), "2026-12-01T11:18:00+03:00")

    def test_days_plus_hours_keeps_clock(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"days": 1, "hours": 2}}),
                         "2026-12-02T11:48:00+03:00")

    def test_fractional_offsets_are_approximate(self):
        out = self.ok({"kind": "relative", "offset": {"weeks": 1.5}})
        self.assertEqual(out["value"], "2026-12-11")
        self.assertEqual(out["notes"], ["approximate"])
        out = self.ok({"kind": "relative", "offset": {"months": 1.5}})
        self.assertEqual(out["value"], "2027-01-16")  # 1 month + round(0.5 * 30) days
        self.assertIn("approximate", out["notes"])

    def test_with_time(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"weeks": 2}, "time": "10:00"}),
                         "2026-12-15T10:00:00+03:00")

    def test_anchor(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"days": -1},
                                     "anchor": "2026-12-10T15:00:00+03:00"}), "2026-12-09")
        self.err({"kind": "relative", "offset": {"days": 1}, "anchor": "the party"}, "anchor")

    def test_unknown_offset_field(self):
        self.err({"kind": "relative", "offset": {"fortnights": 1}}, "unknown offset fields")

    def test_wrong_offset_type_is_reported_not_raised(self):
        self.err({"kind": "relative", "offset": {"days": "two"}}, "bad expression")


class WeekdayTest(Base):
    """Tue 2026-12-01: 'next Thursday' differs between 'nearest' (3 Dec) and 'next week' (10 Dec)."""

    def test_nearest(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "fri"}), "2026-12-04")
        self.assertEqual(self.amb({"kind": "weekday", "weekday": "tue"}), ["2026-12-01", "2026-12-08"])

    def test_full_weekday_names_accepted(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "Friday"}), "2026-12-04")
        self.err({"kind": "weekday", "weekday": "funday"}, "unknown weekday")

    def test_this(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "fri", "which": "this"}), "2026-12-04")
        self.assertEqual(self.amb({"kind": "weekday", "weekday": "mon", "which": "this"}),
                         ["2026-11-30", "2026-12-07"])

    def test_next_rule_ask_by_default(self):
        expr = {"kind": "weekday", "weekday": "thu", "which": "next"}
        self.assertEqual(self.amb(expr), ["2026-12-03", "2026-12-10"])

    def test_next_rule_nearest(self):
        expr = {"kind": "weekday", "weekday": "thu", "which": "next"}
        self.assertEqual(self.value(expr, prefs={"next_weekday_rule": "nearest"}), "2026-12-03")

    def test_next_rule_next_week(self):
        expr = {"kind": "weekday", "weekday": "thu", "which": "next"}
        self.assertEqual(self.value(expr, prefs={"next_weekday_rule": "next_week"}), "2026-12-10")

    def test_next_when_both_readings_agree(self):
        # Monday and Tuesday: the nearest one is already in next calendar week.
        self.assertEqual(self.value({"kind": "weekday", "weekday": "mon", "which": "next"}), "2026-12-07")
        self.assertEqual(self.value({"kind": "weekday", "weekday": "tue", "which": "next"}), "2026-12-08")

    def test_next_sunday_differs(self):
        self.assertEqual(self.amb({"kind": "weekday", "weekday": "sun", "which": "next"}),
                         ["2026-12-06", "2026-12-13"])

    def test_week_start_sunday_pref(self):
        prefs = {"week_start": "sun", "next_weekday_rule": "next_week"}
        self.assertEqual(self.value({"kind": "weekday", "weekday": "sun", "which": "next"}, prefs=prefs),
                         "2026-12-06")

    def test_last(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "fri", "which": "last"}), "2026-11-27")
        self.assertEqual(self.amb({"kind": "weekday", "weekday": "mon", "which": "last"}),
                         ["2026-11-30", "2026-11-23"])
        self.assertEqual(self.value({"kind": "weekday", "weekday": "mon", "which": "last"},
                                    prefs={"next_weekday_rule": "next_week"}), "2026-11-23")

    def test_week_offset_overrides_which(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "thu", "week_offset": 1, "which": "last"}),
                         "2026-12-10")
        self.assertEqual(self.value({"kind": "weekday", "weekday": "thu", "week_offset": -1}), "2026-11-26")

    def test_with_time(self):
        self.assertEqual(self.value({"kind": "weekday", "weekday": "fri", "time": "15:00"}),
                         "2026-12-04T15:00:00+03:00")

    def test_unknown_which(self):
        self.err({"kind": "weekday", "weekday": "fri", "which": "previous"}, "unknown which")


class PartOfDayTest(Base):
    def test_defaults(self):
        expected = {"noon": "12:00", "afternoon": "14:00", "evening": "19:00", "night": "22:00"}
        for pod, clock in expected.items():
            with self.subTest(pod):
                self.assertEqual(self.value({"kind": "part_of_day", "part_of_day": pod}),
                                 "2026-12-01T%s:00+03:00" % clock)

    def test_past_part_rolls_to_tomorrow(self):
        out = self.ok({"kind": "part_of_day", "part_of_day": "morning"})
        self.assertEqual(out["value"], "2026-12-02T09:00:00+03:00")
        self.assertEqual(out["notes"], ["rolled_to_next_day"])

    def test_day_offset(self):
        self.assertEqual(self.value({"kind": "part_of_day", "part_of_day": "evening", "day_offset": 1}),
                         "2026-12-02T19:00:00+03:00")
        self.assertEqual(self.value({"kind": "part_of_day", "part_of_day": "morning", "day_offset": 0}),
                         "2026-12-01T09:00:00+03:00")

    def test_user_override(self):
        prefs = {"part_of_day": {"evening": "20:30"}}
        self.assertEqual(self.value({"kind": "part_of_day", "part_of_day": "evening"}, prefs=prefs),
                         "2026-12-01T20:30:00+03:00")
        # Other parts keep their defaults when one is overridden.
        self.assertEqual(self.value({"kind": "part_of_day", "part_of_day": "night"}, prefs=prefs),
                         "2026-12-01T22:00:00+03:00")

    def test_part_of_day_fixes_am_pm(self):
        base = {"kind": "absolute", "date": "2026-12-05"}
        cases = [
            ("07:00", "evening", "19:00"), ("03:00", "afternoon", "15:00"), ("13:00", "afternoon", "13:00"),
            ("11:00", "night", "23:00"), ("02:00", "night", "02:00"), ("12:00", "night", "00:00"),
            ("12:00", "morning", "00:00"), ("08:30", "morning", "08:30"),
        ]
        for clock, pod, expected in cases:
            with self.subTest(clock=clock, pod=pod):
                expr = dict(base, time=clock, part_of_day=pod)
                self.assertEqual(self.value(expr), "2026-12-05T%s:00+03:00" % expected)

    def test_hour12_without_part_of_day(self):
        base = {"kind": "absolute", "date": "2026-12-05", "hour12": True}
        self.assertEqual(self.value(dict(base, time="03:00")), "2026-12-05T15:00:00+03:00")
        self.assertEqual(self.value(dict(base, time="11:00")), "2026-12-05T11:00:00+03:00")
        self.assertEqual(self.amb(dict(base, time="08:00")),
                         ["2026-12-05T08:00:00+03:00", "2026-12-05T20:00:00+03:00"])
        self.assertEqual(self.value(dict(base, time="08:00"), prefs={"day_hours": ["06:00", "20:00"]}),
                         "2026-12-05T08:00:00+03:00")

    def test_unknown_part_of_day(self):
        self.err({"kind": "part_of_day", "part_of_day": "brunch"}, "unknown part_of_day")
        self.err({"kind": "part_of_day"}, "needs part_of_day")


class DSTTest(Base):
    def test_berlin_spring_gap(self):
        out = self.ok({"kind": "absolute", "date": "2027-03-28", "time": "02:30"}, tz=BER)
        self.assertEqual(out["value"], "2027-03-28T03:30:00+02:00")
        self.assertEqual(out["notes"], ["dst_gap_shifted_forward"])

    def test_berlin_fall_fold(self):
        out = self.ok({"kind": "absolute", "date": "2027-10-31", "time": "02:30"}, tz=BER)
        self.assertEqual(out["value"], "2027-10-31T02:30:00+02:00")
        self.assertEqual(out["notes"], ["dst_repeated_time_first_occurrence"])

    def test_berlin_elapsed_vs_wall_clock(self):
        now = "2027-03-27T12:00:00+01:00"
        # 24 elapsed hours across the gap: the wall clock moves by 25 hours.
        self.assertEqual(self.value({"kind": "relative", "offset": {"hours": 24}}, now=now, tz=BER),
                         "2027-03-28T13:00:00+02:00")
        # "tomorrow at noon" keeps the wall clock.
        self.assertEqual(self.value({"kind": "relative", "offset": {"days": 1}, "time": "12:00"}, now=now, tz=BER),
                         "2027-03-28T12:00:00+02:00")

    def test_berlin_fall_back_elapsed(self):
        now = "2027-10-30T12:00:00+02:00"
        self.assertEqual(self.value({"kind": "relative", "offset": {"hours": 24}}, now=now, tz=BER),
                         "2027-10-31T11:00:00+01:00")

    def test_new_york_spring_gap(self):
        out = self.ok({"kind": "absolute", "date": "2027-03-14", "time": "02:30"}, tz=NYC)
        self.assertEqual(out["value"], "2027-03-14T03:30:00-04:00")
        self.assertIn("dst_gap_shifted_forward", out["notes"])

    def test_new_york_fall_fold(self):
        out = self.ok({"kind": "absolute", "date": "2026-11-01", "time": "01:30"}, tz=NYC,
                      now="2026-10-30T12:00:00-04:00")
        self.assertEqual(out["value"], "2026-11-01T01:30:00-04:00")
        self.assertIn("dst_repeated_time_first_occurrence", out["notes"])

    def test_new_york_elapsed_across_fall_back(self):
        self.assertEqual(self.value({"kind": "relative", "offset": {"hours": 12}}, tz=NYC,
                                    now="2026-10-31T20:00:00-04:00"), "2026-11-01T07:00:00-05:00")

    def test_daily_recurrence_keeps_local_time(self):
        out = self.ok({"kind": "recurrence", "freq": "daily", "time": "09:00"}, tz=BER,
                      now="2027-03-27T10:00:00+01:00")
        self.assertEqual(out["next"], ["2027-03-28T09:00:00+02:00", "2027-03-29T09:00:00+02:00",
                                       "2027-03-30T09:00:00+02:00"])
        self.assertTrue(out["floating"])
        self.assertEqual(out["tz"], BER)

    def test_range_duration_across_gap(self):
        out = self.ok({"kind": "range", "start": {"kind": "absolute", "date": "2027-03-27", "time": "20:00"},
                       "duration": {"hours": 12}}, tz=BER, now="2027-03-27T10:00:00+01:00")
        self.assertEqual((out["start"], out["end"]), ("2027-03-27T20:00:00+01:00", "2027-03-28T09:00:00+02:00"))


class DurationTest(Base):
    def test_iso_and_seconds(self):
        cases = [
            ({"hours": 1.5}, "PT1H30M", 5400),
            ({"minutes": 90}, "PT1H30M", 5400),
            ({"days": 1.5}, "P1DT12H", 129600),
            ({"weeks": 2}, "P14D", 1209600),
            ({"seconds": 45}, "PT45S", 45),
            ({}, "PT0S", 0),
        ]
        for dur, iso, secs in cases:
            with self.subTest(dur):
                out = self.ok({"kind": "duration", "duration": dur})
                self.assertEqual((out["iso"], out["seconds"]), (iso, secs))

    def test_calendar_duration_has_no_fixed_length(self):
        out = self.ok({"kind": "duration", "duration": {"months": 2}})
        self.assertEqual((out["iso"], out["seconds"]), ("P2M", None))
        self.assertIn("calendar_duration_length_depends_on_start", out["notes"])
        self.assertEqual(self.ok({"kind": "duration", "duration": {"years": 1}})["iso"], "P1Y")

    def test_unknown_field(self):
        self.err({"kind": "duration", "duration": {"moons": 1}}, "unknown duration fields")


class RangeTest(Base):
    def period(self, name, **kw):
        out = self.ok({"kind": "range", "period": name}, **kw)
        return out["start"], out["end"]

    def test_periods(self):
        self.assertEqual(self.period("this_week"), ("2026-11-30", "2026-12-06"))
        self.assertEqual(self.period("last_week"), ("2026-11-23", "2026-11-29"))
        self.assertEqual(self.period("this_month"), ("2026-12-01", "2026-12-31"))
        self.assertEqual(self.period("this_quarter"), ("2026-10-01", "2026-12-31"))
        self.assertEqual(self.period("this_year"), ("2026-01-01", "2026-12-31"))
        self.assertEqual(self.period("this_weekend"), ("2026-12-05", "2026-12-06"))

    def test_weekend_on_the_weekend(self):
        self.assertEqual(self.period("this_weekend", now="2026-12-06T10:00:00+03:00"), ("2026-12-05", "2026-12-06"))
        self.assertEqual(self.period("next_weekend", now="2026-12-05T10:00:00+03:00"), ("2026-12-12", "2026-12-13"))

    def test_next_weekend_follows_next_rule(self):
        self.assertEqual(self.amb({"kind": "range", "period": "next_weekend"}), ["2026-12-05", "2026-12-12"])
        self.assertEqual(self.period("next_weekend", prefs={"next_weekday_rule": "nearest"}),
                         ("2026-12-05", "2026-12-06"))
        self.assertEqual(self.period("next_weekend", prefs={"next_weekday_rule": "next_week"}),
                         ("2026-12-12", "2026-12-13"))

    def test_start_end_same_day(self):
        out = self.ok({"kind": "range", "start": {"kind": "relative", "offset": {"days": 1}, "time": "10:00"},
                       "end": {"time": "12:00"}})
        self.assertEqual((out["start"], out["end"]), ("2026-12-02T10:00:00+03:00", "2026-12-02T12:00:00+03:00"))
        self.assertEqual(out["granularity"], "datetime")

    def test_date_range_with_duration_is_inclusive(self):
        out = self.ok({"kind": "range", "start": {"kind": "absolute", "date": "2026-12-10"},
                       "duration": {"days": 3}})
        self.assertEqual((out["start"], out["end"]), ("2026-12-10", "2026-12-12"))

    def test_end_before_start(self):
        self.err({"kind": "range", "start": {"kind": "absolute", "date": "2026-12-10"},
                  "end": {"kind": "absolute", "date": "2026-12-05"}}, "before start")
        self.err({"kind": "range", "start": {"kind": "absolute", "date": "2026-12-10", "time": "12:00"},
                  "end": {"time": "10:00"}}, "not after start")

    def test_ambiguous_start_is_passed_through(self):
        out = self.r({"kind": "range", "start": {"kind": "weekday", "weekday": "thu", "which": "next"},
                      "duration": {"hours": 1}})
        self.assertIn("ambiguous", out)
        self.assertEqual(out["part"], "start")

    def test_incomplete_ranges(self):
        self.err({"kind": "range"}, "needs period or start")
        self.err({"kind": "range", "start": {"kind": "absolute", "date": "2026-12-10"}}, "needs end or duration")
        self.err({"kind": "range", "period": "this_fortnight"}, "unknown period")


class RecurrenceTest(Base):
    def rec(self, **fields):
        expr = dict(fields, kind="recurrence")
        return self.ok(expr)

    def test_daily(self):
        out = self.rec(freq="daily")
        self.assertEqual(out["rrule"], "FREQ=DAILY")
        self.assertEqual(out["next"], ["2026-12-01", "2026-12-02", "2026-12-03"])
        self.assertEqual(out["dtstart"], "2026-12-01")

    def test_daily_interval_and_weekdays(self):
        out = self.rec(freq="daily", interval=3)
        self.assertEqual(out["rrule"], "FREQ=DAILY;INTERVAL=3")
        self.assertEqual(out["next"], ["2026-12-01", "2026-12-04", "2026-12-07"])
        out = self.rec(freq="daily", byday=["mon", "tue", "wed", "thu", "fri"])
        self.assertEqual(out["rrule"], "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR")

    def test_weekly(self):
        out = self.rec(freq="weekly", byday=["fri", "mon", "wed"], time="09:00")
        self.assertEqual(out["rrule"], "FREQ=WEEKLY;BYDAY=MO,WE,FR;BYHOUR=9;BYMINUTE=0")
        self.assertEqual(out["next"], ["2026-12-02T09:00:00+03:00", "2026-12-04T09:00:00+03:00",
                                       "2026-12-07T09:00:00+03:00"])
        self.assertEqual(self.rec(freq="weekly")["rrule"], "FREQ=WEEKLY;BYDAY=TU")

    def test_biweekly(self):
        out = self.rec(freq="weekly", interval=2, byday=["tue"], time="18:00")
        self.assertEqual(out["rrule"], "FREQ=WEEKLY;INTERVAL=2;BYDAY=TU;BYHOUR=18;BYMINUTE=0")
        self.assertEqual(out["next"], ["2026-12-01T18:00:00+03:00", "2026-12-15T18:00:00+03:00",
                                       "2026-12-29T18:00:00+03:00"])

    def test_monthly_ordinal_weekday(self):
        out = self.rec(freq="monthly", byday=["tue"], ordinal=2)
        self.assertEqual(out["rrule"], "FREQ=MONTHLY;BYDAY=2TU")
        self.assertEqual(out["next"], ["2026-12-08", "2027-01-12", "2027-02-09"])
        out = self.rec(freq="monthly", byday=["fri"], ordinal=-1)
        self.assertEqual(out["rrule"], "FREQ=MONTHLY;BYDAY=-1FR")
        self.assertEqual(out["next"][0], "2026-12-25")

    def test_monthly_last_day(self):
        out = self.rec(freq="monthly", bymonthday=-1)
        self.assertEqual(out["rrule"], "FREQ=MONTHLY;BYMONTHDAY=-1")
        self.assertEqual(out["next"], ["2026-12-31", "2027-01-31", "2027-02-28"])

    def test_monthly_defaults_to_today(self):
        self.assertEqual(self.rec(freq="monthly")["rrule"], "FREQ=MONTHLY;BYMONTHDAY=1")

    def test_yearly(self):
        out = self.rec(freq="yearly")
        self.assertEqual(out["rrule"], "FREQ=YEARLY;BYMONTH=12;BYMONTHDAY=1")
        self.assertEqual(out["next"], ["2026-12-01", "2027-12-01", "2028-12-01"])
        out = self.rec(freq="yearly", bymonth=2, bymonthday=29)
        self.assertEqual(out["rrule"], "FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=29")
        self.assertEqual(out["next"][:2], ["2028-02-29", "2032-02-29"])

    def test_count_and_until(self):
        out = self.rec(freq="daily", count=2)
        self.assertEqual(out["rrule"], "FREQ=DAILY;COUNT=2")
        self.assertEqual(len(out["next"]), 2)
        out = self.rec(freq="daily", until="2026-12-02")
        self.assertEqual(out["rrule"], "FREQ=DAILY;UNTIL=20261202")
        self.assertEqual(out["next"], ["2026-12-01", "2026-12-02"])

    def test_ambiguous_time(self):
        self.assertEqual(self.amb({"kind": "recurrence", "freq": "daily", "time": "08:00", "hour12": True}),
                         ["08:00", "20:00"])

    def test_invalid(self):
        self.err({"kind": "recurrence", "freq": "hourly"}, "freq must be")
        self.err({"kind": "recurrence", "freq": "daily", "interval": 0}, "interval must be")
        self.err({"kind": "recurrence", "freq": "monthly", "byday": ["tue"]}, "needs ordinal")
        self.err({"kind": "recurrence", "freq": "monthly", "byday": ["tue", "wed"], "ordinal": 1}, "exactly one")
        self.err({"kind": "recurrence", "freq": "daily", "until": "2026-11-01"}, "no occurrences")


class VagueDeadlineTest(Base):
    def dl(self, deadline, **kw):
        expr = {"kind": "vague_deadline", "deadline": deadline}
        for key in ("which", "time"):
            if key in kw:
                expr[key] = kw.pop(key)
        return self.ok(expr, **kw)

    def test_end_of_week(self):
        out = self.dl("end_of_week")
        self.assertEqual((out["value"], out["weekday"], out["kind"]), ("2026-12-04T18:00:00+03:00", "fri", "vague_deadline"))
        self.assertEqual(self.dl("end_of_week", which="next")["value"], "2026-12-11T18:00:00+03:00")
        self.assertEqual(self.dl("end_of_week", prefs={"end_of_week_day": "sun"})["value"],
                         "2026-12-06T18:00:00+03:00")

    def test_end_of_week_after_friday_rolls_over(self):
        out = self.dl("end_of_week", now="2026-12-05T10:00:00+03:00")
        self.assertEqual(out["value"], "2026-12-11T18:00:00+03:00")
        self.assertIn("rolled_over_to_next_period", out["notes"])

    def test_end_of_month(self):
        self.assertEqual(self.dl("end_of_month")["value"], "2026-12-31T18:00:00+03:00")
        self.assertEqual(self.dl("end_of_month", which="next")["value"], "2027-01-31T18:00:00+03:00")

    def test_end_of_quarter_each_quarter(self):
        cases = [("2027-02-10", "2027-03-31"), ("2027-05-10", "2027-06-30"),
                 ("2027-08-10", "2027-09-30"), ("2026-12-01", "2026-12-31")]
        for today, end in cases:
            with self.subTest(today):
                self.assertEqual(self.dl("end_of_quarter", now=today + "T10:00:00+03:00")["value"],
                                 end + "T18:00:00+03:00")
        self.assertEqual(self.dl("end_of_quarter", which="next")["value"], "2027-03-31T18:00:00+03:00")

    def test_end_of_day_and_year(self):
        self.assertEqual(self.dl("end_of_day")["value"], "2026-12-01T18:00:00+03:00")
        out = self.dl("end_of_day", now="2026-12-01T19:00:00+03:00")
        self.assertEqual(out["value"], "2026-12-02T18:00:00+03:00")
        self.assertEqual(self.dl("end_of_year", which="next")["value"], "2027-12-31T18:00:00+03:00")

    def test_deadline_time(self):
        self.assertEqual(self.dl("end_of_month", prefs={"deadline_time": "17:00"})["value"],
                         "2026-12-31T17:00:00+03:00")
        self.assertEqual(self.dl("end_of_month", time="12:00")["value"], "2026-12-31T12:00:00+03:00")

    def test_invalid(self):
        self.err({"kind": "vague_deadline", "deadline": "end_of_decade"}, "unknown deadline")
        self.err({"kind": "vague_deadline", "deadline": "end_of_week", "which": "last"}, "this|next")


class AmbiguityShapeTest(Base):
    def test_options_are_complete_points(self):
        out = self.r({"kind": "weekday", "weekday": "thu", "which": "next", "part_of_day": "afternoon"}, lang="ru")
        self.assertEqual(len(out["ambiguous"]), 2)
        for option in out["ambiguous"]:
            self.assertEqual(set(option) >= {"value", "granularity", "weekday", "display"}, True, option)
            self.assertEqual(option["weekday"], "thu")
        self.assertEqual(out["ambiguous"][0]["display"], "чт, 3 дек 2026, 14:00")

    def test_raw_span_kept_on_errors_and_ambiguity(self):
        out = self.r({"kind": "absolute", "date": "2027-02-29", "raw_span": "29 февраля 2027"})
        self.assertEqual((out["raw_span"], "error" in out), ("29 февраля 2027", True))
        out = self.r({"kind": "weekday", "weekday": "tue", "raw_span": "во вторник"})
        self.assertEqual(out["raw_span"], "во вторник")


class InvalidInputTest(Base):
    def test_non_object_and_unknown_kind(self):
        self.err("tomorrow", "must be a JSON object")
        self.err(["kind", "relative"], "must be a JSON object")
        self.err({"kind": "someday"}, "unknown kind")
        self.err({}, "unknown kind")

    def test_unknown_user_zone(self):
        self.err({"kind": "relative", "offset": {"days": 1}}, "unknown time zone", tz="Mars/Base")

    def test_now_forms(self):
        expr = {"kind": "relative", "offset": {"hours": 1}}
        aware = R.resolve(expr, datetime.fromisoformat(NOW), MSK)
        naive = R.resolve(expr, "2026-12-01T09:48:00", MSK)
        utc = R.resolve(expr, "2026-12-01T06:48:00+00:00", MSK)
        self.assertEqual(aware["value"], "2026-12-01T10:48:00+03:00")
        self.assertEqual(naive["value"], aware["value"])
        self.assertEqual(utc["value"], aware["value"])


class CLITest(unittest.TestCase):
    BASE = ["--now", NOW, "--tz", MSK]

    def cli(self, payload, *extra):
        if not isinstance(payload, str):
            payload = json.dumps(payload, ensure_ascii=False)
        return run_py(RESOLVE, *(self.BASE + list(extra)), stdin=payload)

    def test_single_object(self):
        code, out, err = self.cli({"kind": "relative", "offset": {"days": 1}, "raw_span": "завтра"})
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["value"], "2026-12-02")
        self.assertIn("завтра", out)  # UTF-8, not \u escapes

    def test_array(self):
        code, out, _ = self.cli([{"kind": "relative", "offset": {"days": 1}}, {"kind": "duration", "duration": {"hours": 2}}])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual([data[0]["value"], data[1]["iso"]], ["2026-12-02", "PT2H"])

    def test_exprs_envelope_reports_now_in_user_zone(self):
        code, out, _ = run_py(RESOLVE, "--now", "2026-12-01T06:48:00+00:00", "--tz", MSK,
                              stdin=json.dumps({"exprs": [{"kind": "absolute", "time": "15:30"}]}))
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["now"], NOW)
        self.assertEqual(data["tz"], MSK)
        self.assertEqual(data["results"][0]["value"], "2026-12-01T15:30:00+03:00")

    def test_ambiguous_exits_zero(self):
        code, out, _ = self.cli({"kind": "weekday", "weekday": "thu", "which": "next"})
        self.assertEqual(code, 0)
        self.assertIn("ambiguous", json.loads(out))

    def test_next_rule_flag(self):
        code, out, _ = self.cli({"kind": "weekday", "weekday": "thu", "which": "next"}, "--next-rule", "nearest")
        self.assertEqual((code, json.loads(out)["value"]), (0, "2026-12-03"))

    def test_any_error_exits_one(self):
        code, out, _ = self.cli([{"kind": "relative", "offset": {"days": 1}}, {"kind": "absolute", "date": "2027-02-29"}])
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data[0]["value"], "2026-12-02")
        self.assertIn("invalid date", data[1]["error"])
        code, out, _ = self.cli({"exprs": [{"kind": "nope"}]})
        self.assertEqual(code, 1)

    def test_bad_json_exits_two(self):
        code, out, err = self.cli("{not json")
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)
        self.assertEqual(out, "")

    def test_bad_arguments_exit_two_with_message(self):
        payload = json.dumps({"kind": "relative", "offset": {"days": 1}})
        cases = [
            (["--now", NOW, "--tz", "Mars/Base"], "unknown time zone"),
            (["--now", "yesterday", "--tz", MSK], "--now"),
            (["--now", NOW, "--tz", MSK, "--prefs", "{broken"], "--prefs"),
            (["--now", NOW, "--tz", MSK, "--prefs", "/nonexistent/prefs.json"], "--prefs"),
            (["--now", NOW, "--tz", MSK, "--input", "/nonexistent/in.json"], "--input"),
            (["--now", NOW], "--tz"),
            (["--now", NOW, "--tz", MSK, "--next-rule", "sometimes"], "--next-rule"),
        ]
        for args, fragment in cases:
            with self.subTest(args):
                code, out, err = run_py(RESOLVE, *args, stdin=payload)
                self.assertEqual(code, 2, out + err)
                self.assertIn(fragment, err)
                self.assertNotIn("Traceback", err)

    def test_naive_now_uses_tz(self):
        code, out, _ = run_py(RESOLVE, "--now", "2026-12-01T09:48:00", "--tz", MSK,
                              stdin='{"kind": "relative", "offset": {"hours": 1}}')
        self.assertEqual((code, json.loads(out)["value"]), (0, "2026-12-01T10:48:00+03:00"))

    def test_default_now_is_system_clock(self):
        code, out, _ = run_py(RESOLVE, "--tz", "UTC", stdin='{"kind": "relative", "offset": {"days": 0}}')
        self.assertEqual(code, 0)
        self.assertRegex(json.loads(out)["value"], r"^\d{4}-\d{2}-\d{2}$")

    def test_prefs_inline_and_file_and_lang(self):
        expr = {"kind": "part_of_day", "part_of_day": "evening"}
        code, out, _ = self.cli(expr, "--prefs", '{"part_of_day": {"evening": "20:00"}}', "--lang", "ru")
        data = json.loads(out)
        self.assertEqual((code, data["value"], data["display"]), (0, "2026-12-01T20:00:00+03:00", "вт, 1 дек 2026, 20:00"))
        tmp = tempfile.mkdtemp()
        try:
            prefs = os.path.join(tmp, "prefs.json")
            inp = os.path.join(tmp, "in.json")
            with open(prefs, "w", encoding="utf-8") as fh:
                json.dump({"part_of_day": {"evening": "21:00"}}, fh)
            with open(inp, "w", encoding="utf-8") as fh:
                json.dump(expr, fh)
            code, out, _ = run_py(RESOLVE, *(self.BASE + ["--prefs", prefs, "--input", inp]))
            self.assertEqual((code, json.loads(out)["value"]), (0, "2026-12-01T21:00:00+03:00"))
        finally:
            shutil.rmtree(tmp)

    def test_help(self):
        code, out, _ = run_py(RESOLVE, "--help")
        self.assertEqual(code, 0)
        self.assertIn("--next-rule", out)

    def test_main_in_process(self):
        # Same exit-code contract when called as a function (used by the benchmarks).
        import io
        from contextlib import redirect_stdout
        old_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO('{"kind": "relative", "offset": {"days": 1}}')
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = R.main(self.BASE)
        finally:
            sys.stdin = old_stdin
        self.assertEqual((code, json.loads(buf.getvalue())["value"]), (0, "2026-12-02"))


if __name__ == "__main__":
    unittest.main()
