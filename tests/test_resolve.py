"""Checks scripts/resolve.py against every case in assets/examples.jsonl."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, ".agents", "skills", "temporal-extract-compute")
SCRIPT = os.path.join(SKILL, "scripts", "resolve.py")
EXAMPLES = os.path.join(SKILL, "assets", "examples.jsonl")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


resolve = load_module(SCRIPT, "lhs_resolve")


def load_cases():
    with open(EXAMPLES, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


class ExamplesTest(unittest.TestCase):
    def test_enough_examples(self):
        cases = load_cases()
        self.assertGreaterEqual(len(cases), 40)
        self.assertEqual(len({c["id"] for c in cases}), len(cases), "duplicate ids")
        langs = {c["lang"] for c in cases}
        self.assertEqual(langs, {"ru", "en"})
        zones = {c["tz"] for c in cases}
        self.assertTrue({"Europe/Moscow", "Europe/Berlin", "America/New_York"} <= zones)

    def test_examples(self):
        for case in load_cases():
            with self.subTest(case["id"]):
                got = resolve.resolve(case["expr"], case["now"], case["tz"], case.get("prefs"))
                exp = case["expect"]
                if exp.get("error"):
                    self.assertIn("error", got, got)
                    continue
                self.assertNotIn("error", got, got)
                if "ambiguous" in exp:
                    self.assertIn("ambiguous", got, got)
                    values = [o.get("value") or o.get("start") for o in got["ambiguous"]]
                    self.assertEqual(values, exp["ambiguous"])
                    continue
                self.assertNotIn("ambiguous", got, got)
                for key, val in exp.items():
                    self.assertEqual(got.get(key), val, "%s: %s" % (key, got))


class BehaviourTest(unittest.TestCase):
    NOW = "2026-12-01T09:48:00+03:00"

    def r(self, expr, **kw):
        return resolve.resolve(expr, kw.get("now", self.NOW), kw.get("tz", "Europe/Moscow"), kw.get("prefs"))

    def test_raw_span_echoed(self):
        out = self.r({"kind": "relative", "offset": {"days": 1}, "raw_span": "завтра"})
        self.assertEqual(out["raw_span"], "завтра")

    def test_approximate_flag(self):
        out = self.r({"kind": "relative", "offset": {"weeks": 1.5}})
        self.assertIn("approximate", out["notes"])

    def test_dst_notes(self):
        out = self.r({"kind": "absolute", "date": "2027-03-28", "time": "02:30"}, tz="Europe/Berlin")
        self.assertIn("dst_gap_shifted_forward", out["notes"])
        out = self.r({"kind": "absolute", "date": "2027-10-31", "time": "02:30"}, tz="Europe/Berlin")
        self.assertIn("dst_repeated_time_first_occurrence", out["notes"])

    def test_unknown_kind_and_zone(self):
        self.assertIn("error", self.r({"kind": "soonish"}))
        self.assertIn("error", self.r({"kind": "relative", "offset": {"days": 1}}, tz="Mars/Base"))

    def test_bad_time(self):
        self.assertIn("error", self.r({"kind": "absolute", "time": "25:00"}))

    def test_recurrence_next_occurrences(self):
        out = self.r({"kind": "recurrence", "freq": "weekly", "interval": 2, "byday": ["tue"], "time": "18:00"})
        self.assertEqual(out["next"], ["2026-12-01T18:00:00+03:00", "2026-12-15T18:00:00+03:00",
                                       "2026-12-29T18:00:00+03:00"])

    def test_cli_round_trip(self):
        payload = json.dumps([{"kind": "relative", "offset": {"days": 2}, "time": "08:30",
                               "part_of_day": "morning"}])
        proc = subprocess.run([sys.executable, SCRIPT, "--now", self.NOW, "--tz", "Europe/Moscow",
                               "--lang", "ru"], input=payload.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(out[0]["value"], "2026-12-03T08:30:00+03:00")
        self.assertEqual(out[0]["display"], "чт, 3 дек 2026, 08:30")

    def test_cli_next_rule_flag(self):
        payload = json.dumps({"kind": "weekday", "weekday": "thu", "which": "next"})
        proc = subprocess.run([sys.executable, SCRIPT, "--now", self.NOW, "--tz", "Europe/Moscow",
                               "--next-rule", "next_week"], input=payload.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(json.loads(proc.stdout.decode("utf-8"))["value"], "2026-12-10")

    def test_cli_error_exit_code(self):
        proc = subprocess.run([sys.executable, SCRIPT, "--now", self.NOW, "--tz", "Europe/Moscow"],
                              input=b'{"kind": "absolute", "date": "2027-02-29"}',
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
