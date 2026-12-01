"""Context and speed budgets.

TokenBudgetTest always runs: token estimates are deterministic.
PerfBudgetTest is opt-in, because timings depend on the machine and its load:

    LH_SKILLS_PERF=1 python3 -m unittest tests.test_perf -v

Thresholds are generous (roughly 10-50x the numbers in benchmarks/RESULTS.md) so they
catch real regressions - an accidental O(n^2), a slow import - not noise. On a slow or
sandboxed machine (process start alone can take 40+ ms), scale every timing budget with
LH_SKILLS_PERF_SCALE, e.g. LH_SKILLS_PERF_SCALE=3.
"""

import os
import unittest

from benchmarks import bench_check_weekdays, bench_resolve, bench_validate, context_cost
from benchmarks.common import REPO_VALIDATE, SKILL_VALIDATE, load
from tests.support import SKILL_NAMES

PERF = os.environ.get("LH_SKILLS_PERF") == "1"
SCALE = float(os.environ.get("LH_SKILLS_PERF_SCALE") or 1)

BODY_MAX_TOKENS = 5000        # agentskills.io: SKILL.md body < 5000 tokens recommended
METADATA_MAX_TOKENS = 300     # guidance is ~100; spec limits description to 1024 chars (~256 tokens)
RESOURCE_MAX_TOKENS = 10000   # one reference file loaded on demand
RESOLVE_P95_MS = 2.0 * SCALE
RESOLVE_CLI_P95_MS = 300.0 * SCALE
VALIDATE_ALL_S = 1.0 * SCALE
VALIDATE_500_S = 20.0 * SCALE
CHECK_MIN_MB_S = 0.1 / SCALE
CHECK_TYPICAL_P95_MS = 5.0 * SCALE


class TokenBudgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cost = context_cost.run()

    def test_every_skill_measured(self):
        self.assertEqual([s["skill"] for s in self.cost["skills"]], SKILL_NAMES)

    def test_body_under_5000_tokens(self):
        for s in self.cost["skills"]:
            with self.subTest(s["skill"]):
                self.assertLess(s["body_tokens"], BODY_MAX_TOKENS)
                self.assertLess(s["body_lines"], 500)

    def test_metadata_budget(self):
        for s in self.cost["skills"]:
            with self.subTest(s["skill"]):
                self.assertLess(s["metadata_tokens"], METADATA_MAX_TOKENS)

    def test_largest_resource_budget(self):
        for s in self.cost["skills"]:
            with self.subTest(s["skill"]):
                if s["largest_resource"]:
                    self.assertLess(s["largest_resource"]["tokens"], RESOURCE_MAX_TOKENS)


@unittest.skipUnless(PERF, "set LH_SKILLS_PERF=1 to run timing budgets")
class PerfBudgetTest(unittest.TestCase):
    def test_resolve_in_process_p95(self):
        res = bench_resolve.in_process(10)
        self.assertLess(res["p95_ms"], RESOLVE_P95_MS, res)

    def test_resolve_cli_p95(self):
        res = bench_resolve.cli(10)
        self.assertLess(res["p95_ms"], RESOLVE_CLI_P95_MS, res)

    def test_validate_all_skills(self):
        validator, repo = load(SKILL_VALIDATE), load(REPO_VALIDATE)
        bench_validate.all_skills(validator, repo)
        best = min(bench_validate.all_skills(validator, repo) for _ in range(3))
        self.assertLess(best, VALIDATE_ALL_S)

    def test_validate_500_generated_skills(self):
        res = bench_validate.generated(load(SKILL_VALIDATE), 500, 1)
        self.assertLess(res["p50_ms"] / 1000.0, VALIDATE_500_S, res)

    def test_check_weekdays_throughput(self):
        res = bench_check_weekdays.bulk(1)
        self.assertEqual(res["pairs_found"], res["pairs_inserted"])
        self.assertGreater(res["mb_per_s_best"], CHECK_MIN_MB_S, res)
        typical = bench_check_weekdays.typical(20)
        self.assertLess(typical["p95_ms"], CHECK_TYPICAL_P95_MS, typical)


if __name__ == "__main__":
    unittest.main()
