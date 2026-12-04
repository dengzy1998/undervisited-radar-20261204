[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/dengzy1998/undervisited-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/dengzy1998/undervisited-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — round 6

Fresh Python standard-library implementation for the [make.fun bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) ($151 / 15 paid seats). The snapshots and future outcomes are simulated. No names, creators, dates, reference outcomes, or game-specific parameters enter the forecaster.

## Running

`python3 main.py INPUT_JSON OUTPUT_JSON` writes a compact `{"ranked":[...]}` answer. With only an input path it prints the answer, except that `/input/CASE.in` writes `/output/CASE.out`. With no arguments it scans `/input/*.in`, falling back to the kit's example inputs; local example answers go into `output/`. The deployed program needs only this repository and the mounted snapshot.

## Forecast

1. Retain positive daily observations and cap each count at three times the median positive count. Fit log visits against day with ordinary least squares. Reject observations whose absolute log residual exceeds 0.7 and refit if at least three remain. Evaluate the level at the final retained day.
2. Cap slope at 0.25/day. Shrink positive slopes by positive-day count divided by the full history length, then damp by 0.7. Integrate the resulting exponential growth across all 30 future days.
3. A single positive day with favorite share at least 0.05 and session length at least 15 minutes receives a slope floor of 0.10/day before damping. Other histories shorter than seven positive days receive a 0.6 launch multiplier.
4. Combine favorites and sessions as `sqrt((favorite_share / 0.05) * (session_minutes / 13))`. Below 0.6, use this raw value as staying power. Otherwise use the square root of the value clipped to [0.6, 1.6]. Multiply the projected total, including existing visits, by staying power and the launch multiplier.
5. Refinement: if the last daily count is below half the maximum count anywhere in the observed history, cap the growth slope at zero. Median truncation alone can leave a fading spike with an upward fit. This guard uses the observed peak and endpoint; the fitted daily level still contributes to the projection.
6. Fit platform log growth to daily totals across all games. Drift below 0.01/day returns an empty list. Otherwise retain eligible games with adjusted projected totals at least 100,000, sort descending with game id as the tie breaker, and take at most 4 picks; drift above 0.025 allows 6 and above 0.035 allows 10. Eligibility always requires current visits below 25,000.

## Measured verification

The kit's reference checker accepted all 13 cases on both complete runs. Practice mean over p01–p12 is **0.7921343706**, exceeding the required 0.7750. ex1 passes its stricter bar of 1; each practice case passes bar 0.4. Both runs produced byte-identical files (`diff -r` clean). Reversing game order and JSON key order also preserved every ranking.

Wall times below include a fresh Python process and file I/O, measured locally; each is below the 2-second cap. They are observations on this host, not sandbox timing guarantees.

| Case | Score | Run 1 seconds | Run 2 seconds |
|---|---:|---:|---:|
| ex1 | 1.0000 | 0.2762 | 0.4964 |
| p01 | 0.6131 | 0.3834 | 0.6650 |
| p02 | 0.6131 | 0.3635 | 0.4702 |
| p03 | 0.7654 | 0.2030 | 0.2965 |
| p04 | 0.7227 | 0.2976 | 0.6639 |
| p05 | 0.8319 | 0.3215 | 0.3931 |
| p06 | 0.5307 | 0.3670 | 0.5912 |
| p07 | 0.7242 | 0.2436 | 0.4997 |
| p08 | 0.8630 | 0.1954 | 0.3735 |
| p09 | 0.8415 | 0.3653 | 0.5836 |
| p10 | 1.0000 | 0.3995 | 0.6993 |
| p11 | 1.0000 | 0.2943 | 0.4947 |
| p12 | 1.0000 | 0.6026 | 0.5684 |

## Refinement and sensitivity

The first complete write passed 13/13 but measured only 0.7435 mean. Its quiet-week list cap was three. A second write tested a 0.10/day debut floor after damping and a 0.045 threshold for ten picks, while increasing the quiet cap to four. That combination regressed to 0.7367 and failed p07 (0.3972), so the floor timing and viral cutoff were reverted.

The retained pass adds the peak-decline guard and keeps four quiet-week slots. p06 improves from 0.4123 to 0.5307 through the extra slot; the guard raises p07 from 0.4634 to 0.7242 and p05 from 0.6448 to 0.8319. Testing peak-retention cutoffs 0.25, 0.40, 0.50 and 0.60 gave the same 0.792134 mean and all cases passed. Scaling the level by retention instead of capping slope was slightly weaker (0.791650). The final uses the central cutoff 0.50 and slope capping. No rejected variant listed in the builder brief was retried.

## Remaining misses

Short launches remain uncertain: p01 misses g91975 after three declining observed days; p02 misses the four-day g245. In p06, four true breakouts remain unpicked: the one-day g29550, short histories g13643 and g75302, and the flat g22940. Its false pick g50733 has convincing observed growth but does not cross the target in the simulated future.

p07 selects seven true breakouts and three false picks. Several missed breakouts have only one to four observed days or nearly flat histories. g55002 exceeds the projection threshold but falls below the ten available slots. Flat games that accelerate only after the snapshot cannot reliably be inferred from this input. Growth extrapolation also misses future plateaus and future changes in engagement; the public practice mean is not a hidden-test guarantee.

<sub>Entered on [make.fun](https://make.fun/?ref=01wh7qnm&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
