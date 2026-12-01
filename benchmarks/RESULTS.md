# Benchmark results

Reference numbers from `python3 benchmarks/run.py` (full mode). Re-run on your machine
before comparing: absolute numbers depend heavily on the CPU, the OS and the Python build.

## Machine

| | |
|---|---|
| Machine | MacBook Air (Apple M3) |
| OS | macOS 15.6.1 (arm64) |
| CPU | Apple M3, 8 cores (4 performance + 4 efficiency) |
| Memory | 8 GB |
| Python | CPython 3.9.6 (Apple Command Line Tools, the default `python3`); CPython 3.13.13 (uv) for comparison |
| Date | 2026-12-01, 13:43–13:44 UTC, normal desktop session (not a quiet machine) |

Three full runs with Python 3.9.6 and one with 3.13.13, back to back. Each cell is the
median of the three 3.9 runs; the range across runs follows in brackets where it moved.

## Speed

| Benchmark | n per run | p50 | p95 | Python 3.13 p50 / p95 |
|---|---|---|---|---|
| `resolve.py`, one expression in-process (74 examples × 200) | 14 800 | 0.015 ms | 0.034 ms | 0.010 / 0.022 ms |
| `resolve.py` CLI cold start, one expression (subprocess wall time) | 40 | 26.9 ms [26.5–27.2] | 28.1 ms [27.5–30.4] | 23.1 / 26.5 ms |
| reference: `python3 -c pass` | 40 | 11.2 ms [10.9–11.9] | 13.6 ms [12.2–19.8] | 9.9 / 12.7 ms |
| `check_weekdays.py`, 1 MB generated RU/EN text | 5 | 726 ms [725–742] → **1.37 MB/s** | 754 ms [732–812] | 764 / 806 ms → 1.31 MB/s |
| `check_weekdays.py`, typical answer (~120 bytes) | 2 400 | 0.056 ms | 0.093 ms | 0.061 / 0.114 ms |
| validate all 4 repo skills + wiring (in-process) | 50 | 9.4 ms | 9.5 ms [9.5–10.5] | 7.3 / 7.4 ms |
| validate 500 generated skills (in-process) | 3 | 537 ms [534–553] → 1.07 ms/skill | 593 ms [536–674] | 367 / 369 ms → 0.73 ms/skill |

Per expression kind (in-process, Python 3.9, p50 / p95 in ms): absolute 0.015 / 0.033,
relative 0.011 / 0.023, weekday 0.010 / 0.022, part_of_day 0.017 / 0.018,
duration 0.009 / 0.009, range 0.012 / 0.028, vague_deadline 0.015 / 0.016,
recurrence 0.034 / 0.109 (it scans day by day for the first occurrences).

What the numbers say:

- **Resolving is effectively free.** In-process calls take tens of microseconds; the
  agent-visible cost is the CLI start, ~27 ms, of which ~11 ms is the interpreter itself
  and most of the rest is importing `argparse`, `json`, `zoneinfo` and the script.
- **`check_weekdays.py` is fine for answers, slow for bulk text.** A typical answer
  takes well under 0.1 ms. 1 MB takes ~0.75 s because the checker runs eight regex
  passes (four date shapes × two orders) over the text. It found all 3184 inserted
  weekday/date pairs in the generated text (about 20% deliberately wrong) with no extras.
- **Validation scales linearly**, ~1 ms per skill; most of it is reading every text file
  and scanning it for secret-like strings.

### Variance

- In-process medians were identical across runs (±0.001 ms); the max per call
  (0.12–0.13 ms) is scheduler noise.
- Subprocess timings are the noisiest: p95 of `python3 -c pass` ranged 12–20 ms and the
  CLI max reached 84–96 ms in every run (one or two slow spawns out of 40). Use p50 for
  comparisons; treat p95 differences under ~5 ms as noise.
- Bulk throughput varied by ~2% between runs; the 500-skill p95 by ~25% (3 samples
  only, file-system cache effects).
- A sandboxed Linux VM (2 vCPU, gVisor-style kernel, Python 3.10, quick mode) was
  several times slower for process start: CLI p50 184 ms, `python -c pass` 41 ms,
  1 MB check 1.5 s. That is why the timing budgets below are loose and scalable.

## Context cost

Estimated tokens, `latin_chars / 4 + cyrillic_chars / 2.5`
(`estimate_tokens()` in the validator; pure English = chars/4, pure Russian = chars/2.5).
This is a heuristic, not a tokenizer: expect roughly ±30% against any given model.
Guidance from the [agentskills.io specification](https://agentskills.io/specification)
("Progressive disclosure"): metadata ~100 tokens, SKILL.md body < 5000 tokens.

| Skill | Metadata (name + description) | Body | Body lines | Largest reference | Tokens |
|---|---|---|---|---|---|
| cross-agent-skill-packaging | 188 | 1546 | 132 | references/agent-paths.md | 919 |
| goal-frameworks-coach | 173 | 1572 | 121 | references/reflection.md | 535 |
| temporal-extract-compute | 163 | 1341 | 88 | references/ru-patterns.md | 2330 |
| weekly-review-coach | 168 | 1599 | 114 | references/list-format.md | 825 |
| **All four at startup** | **692** | | | | |

- Every body is at about a third of the 5000-token guidance and under 500 lines.
- **Metadata is 1.6–1.9× the ~100-token guidance.** The descriptions (620–750 chars) are
  within the spec's 1024-character limit but long, mostly because of the trigger phrases
  in two languages. Installing all four costs ~690 tokens in every session of an agent
  that lists them. Shortening descriptions is a trade-off against trigger recall; it is
  tracked by the metadata budget (< 300) in `tests/test_perf.py`, not enforced at 100.
- `ru-patterns.md` is the largest on-demand file (15% Cyrillic), loaded only for
  colloquial Russian.

## Budgets

`tests/test_perf.py` turns this into checks:

| Check | Budget | Today (M3) | Runs |
|---|---|---|---|
| SKILL.md body | < 5000 tokens, < 500 lines | ≤ 1599 tokens | always |
| Metadata | < 300 tokens | ≤ 188 | always |
| Largest reference file | < 10 000 tokens | ≤ 2330 | always |
| `resolve.py` in-process p95 | < 2 ms | 0.034 ms | `LH_SKILLS_PERF=1` |
| `resolve.py` CLI p95 | < 300 ms | ~28 ms | `LH_SKILLS_PERF=1` |
| Validate all repo skills | < 1 s | ~10 ms | `LH_SKILLS_PERF=1` |
| Validate 500 skills | < 20 s | ~0.55 s | `LH_SKILLS_PERF=1` |
| `check_weekdays.py` 1 MB | > 0.1 MB/s | ~1.37 MB/s | `LH_SKILLS_PERF=1` |
| `check_weekdays.py` typical answer p95 | < 5 ms | ~0.09 ms | `LH_SKILLS_PERF=1` |

Timing budgets multiply by `LH_SKILLS_PERF_SCALE` (default 1) for slow machines.

## Reproduce

```bash
python3 benchmarks/run.py --json bench.json   # full, ~8 s here
python3 benchmarks/run.py --quick             # ~3.5 s here, used in CI
LH_SKILLS_PERF=1 python3 -m unittest tests.test_perf -v
```
