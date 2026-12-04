#!/usr/bin/env python3
"""Undervisited Radar -- growth-extrapolation forecaster.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in (or a path given on the command line) and writes
{"ranked": [...]} -- at most 10 eligible games (visits < 25,000) expected
to pass 100,000 visits within the 30 days after the snapshot, likeliest
first -- to /output/<id>.out.

Method (see README.md):
  * Cut each game's 14-day series at a one-day spike jump (>3x the
    trailing median and >3x the previous day); spikes fade within days
    and must not look like growth.
  * Robust log-linear fit (OLS on log daily visits, one round of
    outlier rejection) -> today's daily level and daily growth slope.
  * Project 30 days: the level compounds at the fitted slope (capped,
    harder caps for short histories) for 21 days, then stays flat.
    Projected total = visits + projected 30-day visits.
  * Games with fewer than 7 nonzero days are discounted x0.6.
  * A small clipped quality factor from favorites share and session
    length nudges the projection.
  * Keep games whose adjusted projection reaches ~120,000 visits.
  * Cap the list by the week's platform drift (median robust slope of
    established games): viral weeks up to 10 picks, normal 6, quiet 3,
    and a hard down-drift means an empty list (a no-breakout week is
    passed only by []).

Pure stdlib, deterministic (no randomness, no clock; ties break by game
id), well inside the 2 s per-case cap.

Usage:
  python3 main.py                 # scans /input/*.in, writes /output/*.out
  python3 main.py in.json out.json
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_BELOW = 25000
PICK_BAR = 120000          # adjusted projection needed to be picked
HORIZON = 30               # days projected forward
GROWTH_SPAN = 21           # days the fitted growth is assumed to last
MAX_SLOPE = 0.25           # cap on daily log-growth used
MAX_SLOPE_TINY = 0.05      # slope cap with < 4 nonzero days
MAX_SLOPE_SHORT = 0.12     # slope cap with 4-6 nonzero days
LAUNCH_FACTOR = 0.6        # projection multiplier, < 7 nonzero days
SPIKE_FACTOR = 3.0         # one-day jump over trailing median = spike
REJECT_RESID = 0.7         # log-space residual for outlier rejection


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


def _spike_cut(daily):
    """Index at which a one-day spike jump truncates the series.

    Only the last week is scanned: a spike near the end is what would
    inflate the current level and slope. A spike day must clear both
    3x the median of the positive trailing 5 days and 3x the day before.
    Returns len(daily) when there is no spike.
    """
    n = len(daily)
    for i in range(max(1, n - 7), n):
        if daily[i] <= 0:
            continue
        trail = [v for v in daily[max(0, i - 5):i] if v > 0]
        if not trail:
            continue
        base = statistics.median(trail)
        if base > 0 and daily[i] > SPIKE_FACTOR * base \
                and daily[i] > SPIKE_FACTOR * max(daily[i - 1], 1):
            return i
    return n


def fit_daily(daily):
    """Robust log-linear fit of one game's daily-visits series.

    Returns (level, slope, n_nonzero): level is the fitted daily visits
    at the last kept day, slope the daily log-growth, n_nonzero the count
    of positive days used.
    """
    kept = daily[:_spike_cut(daily)]
    points = [(j, math.log(v)) for j, v in enumerate(kept) if v > 0]
    n_nonzero = len(points)
    if n_nonzero < 3:
        vals = [v for v in kept if v > 0]
        level = sum(vals) / len(vals) if vals else 0.0
        return level, 0.0, n_nonzero

    # OLS on log values, then drop points whose residual is far out and
    # refit once; a spike anywhere in the window would otherwise drag
    # the slope.
    a, b = _ols(points)
    clean = [p for p in points if abs(p[1] - (a + b * p[0])) <= REJECT_RESID]
    if 3 <= len(clean) < len(points):
        a, b = _ols(clean)
    level = math.exp(a + b * (len(kept) - 1))
    return level, b, n_nonzero


def forecast(game, level, slope, n_nonzero):
    """visits + projected visits over the next 30 days.

    Closed form of the day-by-day projection: the level compounds at
    rate (1 + growth) for GROWTH_SPAN days, then stays flat for the
    remaining HORIZON - GROWTH_SPAN days.
    """
    if n_nonzero < 4:
        cap = MAX_SLOPE_TINY
    elif n_nonzero < 7:
        cap = MAX_SLOPE_SHORT
    else:
        cap = MAX_SLOPE
    growth = max(0.0, min(slope, cap))
    rate = 1.0 + growth
    if rate > 1.0:
        grow_sum = (rate ** GROWTH_SPAN - 1.0) / growth
        flat_level = rate ** GROWTH_SPAN
    else:
        grow_sum = float(GROWTH_SPAN)
        flat_level = 1.0
    future = level * (grow_sum + (HORIZON - GROWTH_SPAN) * flat_level)
    total = game["visits"] + future
    if n_nonzero < 7:
        total *= LAUNCH_FACTOR
    return total


def quality_factor(game):
    """Staying-power nudge from favorites share and session length.

    Breakouts in practice sit at higher favorites share and longer
    sessions than other eligible games; the factor is clipped and
    square-rooted so it can only nudge, never dominate.
    """
    fav_share = game.get("favorites", 0) / max(game["visits"], 1)
    sess = game.get("avg_session_min", 13.0)
    raw = (fav_share / 0.05) ** 0.5 * (sess / 13.0) ** 0.5
    return min(max(raw, 0.6), 1.6) ** 0.5


def week_drift(games):
    """Median robust daily log-growth of established games.

    Established games (visits >= 25,000, 14 nonzero days) reveal the
    week's drift: viral weeks drift up, normal weeks are flat, quiet
    weeks drift down, and no-breakout weeks drift down harder.
    """
    slopes = []
    for game in games:
        daily = game["daily_visits"]
        if game["visits"] >= ELIGIBLE_BELOW and len(daily) >= 14 \
                and all(v > 0 for v in daily):
            slopes.append(fit_daily(daily)[1])
    return statistics.median(slopes) if slopes else 0.0


def rank_snapshot(snapshot):
    """Ranked list of at most 10 game ids expected to break out."""
    games = snapshot["games"]
    drift = week_drift(games)
    if drift > 0.015:
        max_picks = 10      # viral week: 11-18 breakouts
    elif drift > -0.005:
        max_picks = 6       # normal week: 4-8 breakouts
    elif drift > -0.018:
        max_picks = 3       # quiet week: 2-4 breakouts
    else:
        return []           # no-breakout week: only [] scores

    scored = []
    for game in games:
        if game["visits"] >= ELIGIBLE_BELOW:
            continue
        level, slope, n_nonzero = fit_daily(game["daily_visits"])
        adjusted = forecast(game, level, slope, n_nonzero) \
            * quality_factor(game)
        if adjusted >= PICK_BAR:
            scored.append((adjusted, game["id"]))
    # Highest adjusted projection first; id breaks ties deterministically.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:max_picks]]


def _paths(argv):
    """Return (input_path, output_path) for this run."""
    if len(argv) >= 3:
        return argv[1], argv[2]
    if len(argv) == 2:
        stem = os.path.splitext(os.path.basename(argv[1]))[0]
        return argv[1], os.path.join("/output", stem + ".out")
    for in_dir in ("/input", "input"):
        if os.path.isdir(in_dir):
            names = sorted(f for f in os.listdir(in_dir)
                           if f.endswith(".in"))
            if names:
                stem = os.path.splitext(names[0])[0]
                return (os.path.join(in_dir, names[0]),
                        os.path.join("/output", stem + ".out"))
    raise SystemExit("no input file found under /input")


def main(argv):
    in_path, out_path = _paths(argv)
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = rank_snapshot(snapshot)
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
