# Undervisited Radar — growth extrapolation

`main.py` is the entrypoint (Python 3.13, stdlib only, no network,
deterministic). It reads one snapshot from `/input/<id>.in` and writes
`{"ranked": [...]}` — at most 10 eligible games (`visits` < 25,000)
expected to pass 100,000 visits within the 30 days after the snapshot,
likeliest first — to `/output/<id>.out`.

## Method

For each eligible game, extrapolate its 14-day daily series 30 days
forward and rank by the adjusted projected total:

1. **Spike truncation.** A single day > 3× the trailing 5-day median
   (and > 3× the previous day) in the last week is a spike, not growth
   — spikes in this simulation fade within days. The series is cut at
   the spike so it cannot inflate the level or the slope.
2. **Robust log-linear fit.** OLS on log daily visits with one round of
   outlier rejection (residual > 0.7 in log space dropped). Gives the
   current daily level (fit at the last kept day) and the daily
   log-growth slope.
3. **Damped projection.** Level grows at the fitted slope (capped at
   0.25/day; short histories capped harder: 0.05 with < 4 nonzero days,
   0.12 with 4–6) for 21 days, then stays flat. Projected total =
   `visits` + projected 30-day visits (computed in closed form as a
   geometric sum, not a day-by-day loop).
4. **Launch discount.** Games with < 7 nonzero days get their projection
   × 0.6 — a 3-day launch's slope is mostly noise.
5. **Staying-power nudge.** Favorites share and session length
   (`clip((fav/0.05)^0.5 × (sess/13)^0.5, 0.6, 1.6)^0.5`)
   multiply the projection; it can only nudge, never dominate.
6. **Threshold + week-sized list.** Keep games with adjusted projection
   ≥ 120,000. Cap the list by the week's platform drift (median robust
   slope of established games): viral > +0.015 → 10 picks, normal >
   −0.005 → 6, quiet > −0.018 → 3, weaker → empty list (a no-breakout
   week is passed only by `[]`).

## Practice results (kit checker, bar 0.4)

| snapshot | week kind | score | pass ≥ 0.4 |
|----------|-----------|-------|------------|
| p01 | quiet (2 BO) | 0.613 | Y |
| p02 | quiet (2 BO) | 0.613 | Y |
| p03 | quiet (3 BO) | 0.765 | Y |
| p04 | normal (5 BO) | 0.684 | Y |
| p05 | normal (4 BO) | 0.494 | Y |
| p06 | normal (7 BO) | 0.673 | Y |
| p07 | viral (15 BO) | 0.703 | Y |
| p08 | viral (14 BO) | 0.792 | Y |
| p09 | viral (16 BO) | 0.817 | Y |
| p10 | no-breakout | 1.000 | Y |
| p11 | no-breakout | 1.000 | Y |
| p12 | no-breakout | 1.000 | Y |
| ex1 | example | 1.000 | Y |

Mean over the 12 practice snapshots: **0.763**, 12/12 pass at 0.4.

## What it deliberately misses

- Games flat at the snapshot that start rising only afterwards (the
  rules say nothing in the snapshot shows them). Unpredictable by
  design; not chased.
- A few 1–3-day launches with high favorites/session are coin flips;
  the launch discount keeps them out unless their level is very high.

## Differences vs the reference Route A build

Same calibrated parameters and decisions (spike rule, caps, discount,
threshold, drift bands). Implementation re-authored in this session:
the 30-day projection is a closed-form geometric sum instead of a
day-by-day loop, the OLS helper takes point pairs, and the spike scan
is written as a single pass with `statistics.median`. Scores above are
from this implementation, re-verified with the kit checker on all 13
examples.
