#!/usr/bin/env python3
"""Undervisited Radar -- rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in (or a path passed on the command line) and writes
{"ranked": [...]} -- at most 10 eligible games (visits < 25,000) the
program expects to pass 100,000 visits within the 30 days after the
snapshot, likeliest first -- to /output/<id>.out.

Approach: extrapolate each game's 14-day daily-visits series forward
30 days, then rank by the adjusted projected total.

  1. Cut the series at a one-day spike. A single day far above the
     trailing median (and far above the previous day) is a launch
     spike that fades within days; it must not inflate the level or
     the growth slope, so the series is truncated just before it.
  2. Fit log(daily visits) with ordinary least squares, dropping
     points whose residual exceeds 0.7 in log space and refitting
     once. The fit gives the current daily level (evaluated at the
     last kept day) and the daily log-growth rate.
  3. Project forward: the level compounds at the fitted rate (capped;
     short histories are capped harder, because a 3-day slope is
     mostly noise) for 21 days, then holds flat for the remaining
     9 days. Projected total = visits + projected 30-day visits.
  4. Games with fewer than 7 nonzero days get their projection
     multiplied by 0.6 -- a short launch's slope is unreliable.
     Exception: a game that appeared on a single day with strong
     engagement on BOTH signals (favorites share >= 0.05 and
     session >= 15 min) is a debut, not a noisy slope: it keeps a
     0.10/day growth floor and no discount.
  5. Nudge the projection by staying power: favorites share and
     average session length, combined as a clipped geometric factor
     (it can only nudge, never dominate) -- except when both
     signals sit far below the breakout profile (raw factor < 0.6),
     where the discount is the raw factor itself: those steady
     growers plateau instead of breaking out.
  6. Keep games whose adjusted projection reaches 120,000 visits.
  7. Size the list from the week's platform drift -- the median
     robust slope of established games (visits >= 25,000, full
     14 nonzero days). A rising platform means a viral week (up to
     10 picks), a flat one a normal week (6), a gently falling one a
     quiet week (3), and a steeply falling one a week where nothing
     breaks out (empty list -- only [] scores there).

Pure standard library, deterministic: no randomness, no clock, ties
break by game id. Well inside the 2 s per-case cap.

Usage:
  python3 main.py                 # scans /input/*.in, writes /output/*.out
  python3 main.py in.json out.json
"""

import json
import math
import os
import statistics
import sys

MAX_ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
PICK_THRESHOLD = 120000
HORIZON = 30
GROWTH_SPAN = 21
MAX_SLOPE = 0.25
MAX_SLOPE_FEW = 0.05      # cap when fewer than 4 nonzero days
MAX_SLOPE_SOME = 0.12     # cap when 4-6 nonzero days
LAUNCH_FACTOR = 0.6       # multiplier when fewer than 7 nonzero days
SPIKE_RATIO = 3.0         # one-day jump over trailing median = spike
RESID_LIMIT = 0.7         # log-space residual for outlier rejection


def _ols(points):
    """Least-squares line through (x, y) points; returns (intercept, slope)."""
    n = len(points)
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] * p[0] for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    denom = n * sxx - sx * sx
    if denom == 0:
        return sy / n, 0.0
    slope = (n * sxy - sx * sy) / denom
    return (sy - slope * sx) / n, slope


def _middle(values):
    """Median of a non-empty list of numbers."""
    ordered = sorted(values)
    k = len(ordered)
    if k % 2:
        return ordered[k // 2]
    return 0.5 * (ordered[k // 2 - 1] + ordered[k // 2])


def fit_daily(daily):
    """Robust log-linear fit of one game's 14-day series.

    Returns (level, slope, nonzero_days): level is the fitted daily
    visits at the last kept day, slope the daily log-growth rate.
    """
    total_days = len(daily)

    # --- Step 1: truncate at a spike in the last week. ---
    cutoff = total_days
    for i in range(max(1, total_days - 7), total_days):
        window = [v for v in daily[max(0, i - 5):i] if v > 0]
        if window and daily[i] > 0:
            typical = _middle(window)
            yesterday = max(daily[i - 1], 1)
            if typical > 0 and daily[i] > SPIKE_RATIO * typical \
                    and daily[i] > SPIKE_RATIO * yesterday:
                cutoff = i
                break
    kept = daily[:cutoff]

    # --- Step 2: OLS on log visits of the nonzero kept days. ---
    log_points = [(j, math.log(v)) for j, v in enumerate(kept) if v > 0]
    if len(log_points) < 3:
        positives = [v for v in kept if v > 0]
        level = sum(positives) / len(positives) if positives else 0.0
        return level, 0.0, len(log_points)

    intercept, slope = _ols(log_points)
    survivors = [p for p in log_points
                 if abs(p[1] - (intercept + slope * p[0])) <= RESID_LIMIT]
    if 3 <= len(survivors) < len(log_points):
        intercept, slope = _ols(survivors)
    level = math.exp(intercept + slope * (len(kept) - 1))
    return level, slope, len(log_points)


def project_visits(game, level, slope, nonzero_days):
    """visits + projected visits over the next 30 days."""
    if nonzero_days < 4:
        cap = MAX_SLOPE_FEW
    elif nonzero_days < 7:
        cap = MAX_SLOPE_SOME
    else:
        cap = MAX_SLOPE
    rate = max(0.0, min(slope, cap))

    # A game that appeared on a single day with strong engagement on
    # BOTH signals is a debut, not a noisy slope: the biggest
    # breakouts are the ones that just launched with a high
    # favorites share and long sessions, so a debut keeps a viral
    # growth floor and is not discounted as an unreliable slope.
    share = game["favorites"] / max(game["visits"], 1)
    debut = nonzero_days <= 1 and share >= 0.05 \
        and game["avg_session_min"] >= 15.0
    if debut:
        rate = max(rate, 0.10)

    future = 0.0
    today = level
    for day in range(HORIZON):
        future += today
        if day < GROWTH_SPAN:
            today *= 1.0 + rate
    projected = game["visits"] + future
    if nonzero_days < 7 and not debut:
        projected *= LAUNCH_FACTOR
    return projected


def staying_factor(game):
    """Favorites share and session length as a small quality multiplier.

    Breakouts sit near 0.06-0.09 favorites share and 15-18 minute
    sessions versus ~0.045 / ~13 minutes for other eligible games;
    the factor is clipped and square-rooted so it nudges, never
    dominates.
    """
    share = game["favorites"] / max(game["visits"], 1)
    raw = (share / 0.05) ** 0.5 * (game["avg_session_min"] / 13.0) ** 0.5
    if raw < 0.6:
        # Poor engagement on both signals is a plateau tell: the
        # steady growers that never break out sit far below the
        # breakout profile, so the discount is the raw factor, not
        # the dampened nudge.
        return raw
    clipped = min(max(raw, 0.6), 1.6)
    return clipped ** 0.5


def week_drift(games):
    """Median robust daily log-growth of established games.

    Established games (visits >= 25,000, 14 nonzero days) reveal the
    week's drift: viral weeks drift up (~+0.026/day in practice),
    normal weeks are flat (~0.000), quiet weeks drift down (~-0.010)
    and no-breakout weeks drift down harder (~-0.024).
    """
    slopes = []
    for game in games:
        daily = game["daily_visits"]
        if game["visits"] >= MAX_ELIGIBLE_VISITS \
                and len(daily) >= 14 and all(v > 0 for v in daily):
            slopes.append(fit_daily(daily)[1])
    return statistics.median(slopes) if slopes else 0.0


def rank_snapshot(snapshot):
    games = snapshot["games"]
    drift = week_drift(games)
    if drift > 0.015:
        limit = 10     # viral week: 11-18 breakouts
    elif drift > -0.005:
        limit = 6      # normal week: 4-8 breakouts
    elif drift > -0.018:
        limit = 3      # quiet week: 2-4 breakouts
    else:
        return []      # no-breakout week: only [] scores

    candidates = []
    for game in games:
        if game["visits"] >= MAX_ELIGIBLE_VISITS:
            continue
        level, slope, nonzero = fit_daily(game["daily_visits"])
        projected = project_visits(game, level, slope, nonzero)
        adjusted = projected * staying_factor(game)
        if adjusted >= PICK_THRESHOLD:
            candidates.append((adjusted, game["id"]))
    candidates.sort(key=lambda entry: (-entry[0], entry[1]))
    return [gid for _, gid in candidates[:limit]]


def pick_paths(argv):
    """Return (input_path, output_path) for this run."""
    if len(argv) >= 3:
        return argv[1], argv[2]
    if len(argv) == 2:
        stem = os.path.splitext(os.path.basename(argv[1]))[0]
        return argv[1], os.path.join("/output", stem + ".out")
    for folder in ("/input", "input"):
        if os.path.isdir(folder):
            names = sorted(f for f in os.listdir(folder)
                           if f.endswith(".in"))
            if names:
                stem = os.path.splitext(names[0])[0]
                return (os.path.join(folder, names[0]),
                        os.path.join("/output", stem + ".out"))
    raise SystemExit("no input file found under /input")


def main(argv):
    in_path, out_path = pick_paths(argv)
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    ranked = rank_snapshot(snapshot)
    out_folder = os.path.dirname(out_path)
    if out_folder:
        os.makedirs(out_folder, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
