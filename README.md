[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/dengzy1998/undervisited-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/dengzy1998/undervisited-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — Rank the Next Roblox Breakout

Entry for the [make.fun bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) (u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4, $151 / 15 paid seats). `main.py` is the entrypoint (Python 3.13, stdlib only, no network, deterministic).

## The task

Given one snapshot of Roblox games — each with total visits, favorites, average session length, days since release, and 14 daily visit counts — name at most 10 eligible games (under 25,000 total visits) expected to pass 100,000 visits within the 30 days after the snapshot, likeliest first. The hidden snapshots are simulated by make.fun, not recorded from Roblox; the score rewards correct picks placed high and penalises wrong picks, so both precision and ordering matter — and on a week where nothing breaks out, only an empty list scores.

## Method: growth extrapolation

For each eligible game, extrapolate its 14-day daily series 30 days forward and rank by the adjusted projected total:

1. **Spike truncation.** A single day > 3× the trailing 5-day median (and > 3× the previous day) is a spike, not growth — spikes in this simulation fade within days. The series is cut just before the spike so it cannot inflate the level or the slope.
2. **Robust log-linear fit.** OLS on log daily visits with one round of outlier rejection (residual > 0.7 in log space dropped, refit). Gives the current daily level (fit at the last kept day) and the daily log-growth slope.
3. **Damped projection.** Level compounds at the fitted slope (capped at 0.25/day; short histories capped harder — 0.05 with < 4 nonzero days, 0.12 with 4–6) for 21 days, then stays flat for the remaining 9. Projected total = `visits` + projected 30-day visits.
4. **Launch discount.** Games with < 7 nonzero days get their projection × 0.6 — a 3-day launch's slope is mostly noise. Exception: a game that appeared on a single day with strong engagement on *both* signals (favorites share ≥ 0.05 and session ≥ 15 min) is a debut, not a noisy slope — it keeps a 0.10/day growth floor and no discount (single-day debuts with elite engagement are the biggest breakouts in the practice set).
5. **Staying-power nudge.** Favorites share and session length combine into a clipped geometric factor (`clip((fav/0.05)^0.5 × (sess/13)^0.5, 0.6, 1.6)^0.5`) that multiplies the projection; it can only nudge, never dominate — except when both signals sit far below the breakout profile (raw factor < 0.6), where the discount is the raw factor itself: those steady growers plateau instead of breaking out, so they are cut down hard.
6. **Threshold + week-sized list.** Keep games with adjusted projection ≥ 120,000. Cap the list by the week's platform drift (median robust slope of established games): viral > +0.015 → 10 picks, normal > −0.005 → 6, quiet > −0.018 → 3, weaker → empty list (a no-breakout week is passed only by `[]`).

## Practice results (kit checker, bar 0.4)

| snapshot | week kind | score | pass ≥ 0.4 |
|----------|-----------|-------|------------|
| p01 | quiet (2 BO) | 0.613 | Y |
| p02 | quiet (2 BO) | 0.613 | Y |
| p03 | quiet (3 BO) | 0.765 | Y |
| p04 | normal (5 BO) | 0.684 | Y |
| p05 | normal (4 BO) | 0.832 | Y |
| p06 | normal (7 BO) | 0.673 | Y |
| p07 | viral (15 BO) | 0.719 | Y |
| p08 | viral (14 BO) | 0.801 | Y |
| p09 | viral (16 BO) | 0.826 | Y |
| p10 | no-breakout | 1.000 | Y |
| p11 | no-breakout | 1.000 | Y |
| p12 | no-breakout | 1.000 | Y |
| ex1 | example | 1.000 | Y |

Mean over the 12 practice snapshots: **0.794**, 12/12 pass at 0.4. Runtime per case well inside the 2 s cap (p07, the slowest reference, ~0.9 s wall on this VM).

## What it deliberately misses

- Games flat at the snapshot that start rising only afterwards (the rules say nothing in the snapshot shows them) — unpredictable by design; not chased.
- A few 2–4-day launches with mixed engagement are coin flips; only single-day debuts with strong engagement on *both* signals are picked (the debut rule), and multi-day short launches keep the 0.6 discount.

## Sensitivity (round 2, practice mean)

The plateau guard alone lifts the practice mean 0.763 → 0.778; the selective single-day debut rule on top lifts it to 0.794 (p05 0.494 → 0.832). A broad debut boost (any short history, either signal) regresses to 0.678 — selectivity is the whole point. Jump factor 2.5–5.0 and threshold 120k–140k are identical (plateau); grow 21 days beats 14 (0.713) and 30 (0.744); launch discount 0.6 beats 1.0 (0.752, p01 drops to 0.387) and 0.4 (0.754); quality exponent 0.5 beats 0 (0.729) and 1.0 (0.755).

<sub>Entered on [make.fun](https://make.fun/?ref=01wh7qnm&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
