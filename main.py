#!/usr/bin/env python3
"""Undervisited Radar: rank the games expected to pass 100,000 visits
within 30 days, among games under 25,000 visits now.

Method (route A, refined from the practice cases):
- Platform gate: the week's kind shows in the whole platform's drift.
  If the platform's log-linear daily-visits slope is under 0.01/day the
  week is a no-breakout week, so the answer is an empty list.
- Per game: truncate multi-day spikes at 3x the median of its nonzero
  daily counts (a single-day cap misses multi-day spikes, which inflate
  the trend and flood the ranking with flash-in-the-pan games).
- Fit a log-linear OLS (log daily visits vs day) for the growth slope
  and the current level (fitted value at the last day).
- Cap the slope at 0.25/day, shrink a positive slope by the fraction of
  days with visits (short histories are unreliable), damp it by 0.7.
- Debut rule: a game with at most 1 nonzero day, favorites share >= 0.05
  and session >= 15 min keeps a 0.10/day growth floor and no launch
  discount.
- Project 30 days forward as a geometric sum at the damped slope.
- Staying-power nudge: engagement factor = geometric mean of favorites
  share and session length relative to the breakout profile (0.05, 15
  min). Below 0.6 the staying factor is the raw value (plateau guard);
  otherwise it is clip(factor, 0.6, 1.6) ** 0.5.
- Launch discount: games with fewer than 7 nonzero days (and not a
  debut) have their projection multiplied by 0.6.
- Rank games whose projected total (visits + 30-day projection) is at
  least 100,000, top 10 by projected total.

Usage: main.py <input.in> <output>
"""
import json
import math
import statistics
import sys

ELIGIBLE_VISITS = 25000
THRESHOLD = 100000
DAMP = 0.7
SLOPE_CAP = 0.25
DEBUT_FLOOR = 0.10
LAUNCH_DISCOUNT = 0.6
PLATFORM_GATE = 0.01
MAX_RANKED = 10
BREAKOUT_FAV_SHARE = 0.05
BREAKOUT_SESSION_MIN = 15.0
SPIKE_CAP_FACTOR = 3.0


def ols_slope(xs, ys):
    """Ordinary least squares slope of y on x."""
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


def platform_slope(games, ndays):
    """Log-linear slope of the platform's total daily visits."""
    totals = [0.0] * ndays
    for game in games:
        daily = game.get("daily_visits") or []
        for i, value in enumerate(daily[:ndays]):
            totals[i] += value
    xs = []
    ys = []
    for i, total in enumerate(totals):
        if total > 0:
            xs.append(float(i))
            ys.append(math.log(total))
    return ols_slope(xs, ys)


def project_game(game):
    """Projected total visits (now + next 30 days), or None if the game
    has no usable history."""
    daily = game.get("daily_visits") or []
    ndays = len(daily)
    if ndays == 0:
        return None
    visits = game.get("visits", 0)
    favorites = game.get("favorites", 0)
    session = game.get("avg_session_min", 0.0) or 0.0
    nonzero = [v for v in daily if v > 0]
    n_nonzero = len(nonzero)
    if n_nonzero == 0:
        return None

    # Spike truncation against the game's own typical day, so a
    # multi-day spike cannot inflate the trend.
    median_day = statistics.median(nonzero)
    spike_cap = SPIKE_CAP_FACTOR * median_day if median_day > 0 else float("inf")
    truncated = [v if v <= spike_cap else spike_cap for v in daily]

    xs = []
    ys = []
    for i, value in enumerate(truncated):
        if value > 0:
            xs.append(float(i))
            ys.append(math.log(value))
    if len(xs) >= 2:
        slope = ols_slope(xs, ys)
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        intercept = my - slope * mx
        level = math.exp(intercept + slope * (ndays - 1))
    else:
        slope = 0.0
        level = float(max(truncated))

    fav_share = (favorites / visits) if visits > 0 else 0.0
    is_debut = (n_nonzero <= 1 and fav_share >= BREAKOUT_FAV_SHARE
                and session >= BREAKOUT_SESSION_MIN)

    # Cap, shrink by history length, then damp. Short histories get a
    # smaller effective slope because a slope fit on few points is
    # mostly noise.
    eff_slope = slope
    if eff_slope > SLOPE_CAP:
        eff_slope = SLOPE_CAP
    if eff_slope > 0:
        eff_slope = eff_slope * (n_nonzero / ndays)
        eff_slope = eff_slope * DAMP
    if is_debut and eff_slope < DEBUT_FLOOR:
        eff_slope = DEBUT_FLOOR

    # 30-day geometric-sum projection from the current level.
    if abs(eff_slope) < 1e-12:
        future = level * 30.0
    else:
        growth = math.exp(eff_slope)
        future = (level * growth * (math.exp(eff_slope * 30.0) - 1.0)
                  / (growth - 1.0))

    # Staying-power nudge from engagement relative to the breakout
    # profile, with the plateau guard for weak engagement.
    raw_factor = math.sqrt(max(fav_share / BREAKOUT_FAV_SHARE, 0.0)
                           * max(session / BREAKOUT_SESSION_MIN, 0.0))
    if raw_factor < 0.6:
        staying = raw_factor
    else:
        staying = math.sqrt(min(max(raw_factor, 0.6), 1.6))
    future *= staying

    if n_nonzero < 7 and not is_debut:
        future *= LAUNCH_DISCOUNT

    return visits + future


def main(argv):
    if len(argv) < 3:
        raise SystemExit("usage: main.py <input.in> <output>")
    with open(argv[1], "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    games = snapshot.get("games", [])
    ndays = 0
    for game in games:
        ndays = max(ndays, len(game.get("daily_visits") or []))

    # No-breakout week: the platform is flat, so nothing is ranked.
    if ndays > 0 and platform_slope(games, ndays) < PLATFORM_GATE:
        ranked = []
    else:
        scored = []
        for game in games:
            if game.get("visits", 0) >= ELIGIBLE_VISITS:
                continue
            total = project_game(game)
            if total is not None and total >= THRESHOLD:
                scored.append((total, game["id"]))
        scored.sort(key=lambda item: (-item[0], item[1]))
        ranked = [game_id for _, game_id in scored[:MAX_RANKED]]

    with open(argv[2], "w", encoding="utf-8") as handle:
        json.dump({"ranked": ranked}, handle)


if __name__ == "__main__":
    main(sys.argv)
