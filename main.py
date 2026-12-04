"""Forecast small-game breakouts from daily growth and engagement alone."""

import json
import math
from pathlib import Path
from statistics import median
import sys


def least_squares(points):
    """Return an intercept and slope, including the one-observation case."""
    count = len(points)
    if not count:
        return 0.0, 0.0
    center_x = sum(x for x, _ in points) / count
    center_y = sum(y for _, y in points) / count
    variance = sum((x - center_x) ** 2 for x, _ in points)
    slope = (sum((x - center_x) * (y - center_y) for x, y in points)
             / variance) if variance else 0.0
    return center_y - slope * center_x, slope


def daily_fit(daily):
    nonzero = [value for value in daily if value > 0]
    if not nonzero:
        return 0.0, 0.0, 0
    ceiling = 3.0 * median(nonzero)
    points = [(day, math.log(min(value, ceiling)))
              for day, value in enumerate(daily) if value > 0]
    intercept, slope = least_squares(points)
    kept = [(x, y) for x, y in points
            if abs(y - intercept - slope * x) <= 0.7]
    if len(kept) >= 3:
        points = kept
        intercept, slope = least_squares(points)
    level = math.exp(intercept + slope * points[-1][0])
    return level, slope, len(nonzero)


def platform_drift(games):
    days = max((len(game['daily_visits']) for game in games), default=0)
    totals = [0] * days
    for game in sorted(games, key=lambda item: item['id']):
        history = game['daily_visits']
        for day, value in enumerate(history, start=days - len(history)):
            totals[day] += value
    return least_squares([(day, math.log(max(1, value)))
                          for day, value in enumerate(totals)])[1]


def projected_total(game):
    history = game['daily_visits']
    level, slope, active = daily_fit(history)
    if not active:
        return 0.0
    favorite_share = game['favorites'] / max(1, game['visits'])
    session = game['avg_session_min']
    debut = active <= 1 and favorite_share >= 0.05 and session >= 15
    slope = min(0.25, slope)
    if slope > 0:
        slope *= active / len(history)
    if debut:
        slope = max(0.10, slope)
    # A large decline from the observed peak contradicts sustained growth.
    # Keep the fitted level, but do not compound a fading spike upward.
    if history[-1] < 0.5 * max(history):
        slope = min(0.0, slope)
    growth = slope * 0.7
    future = level * sum(math.exp(growth * day) for day in range(1, 31))
    raw_quality = math.sqrt(max(0.0, favorite_share / 0.05 * session / 13))
    staying = (raw_quality if raw_quality < 0.6
               else math.sqrt(min(1.6, max(0.6, raw_quality))))
    launch = 0.6 if active < 7 and not debut else 1.0
    return (game['visits'] + future) * staying * launch


def forecast(snapshot):
    games = snapshot['games']
    drift = platform_drift(games)
    if drift < 0.01:
        return {'ranked': []}
    limit = 10 if drift > 0.035 else 6 if drift > 0.025 else 4
    candidates = []
    for game in games:
        if game['visits'] < 25000:
            total = projected_total(game)
            if total >= 100000:
                candidates.append((-total, game['id']))
    candidates.sort()
    return {'ranked': [identifier for _, identifier in candidates[:limit]]}


def save_answer(source, destination=None):
    answer = forecast(json.loads(source.read_text(encoding='utf-8')))
    text = json.dumps(answer, separators=(',', ':'), ensure_ascii=False) + '\n'
    if destination is None:
        sys.stdout.write(text)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding='utf-8')


def main():
    if len(sys.argv) > 1:
        source = Path(sys.argv[1])
        destination = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        if destination is None and source.parent == Path('/input'):
            destination = Path('/output') / (source.stem + '.out')
        save_answer(source, destination)
        return
    sources = sorted(Path('/input').glob('*.in'))
    if not sources:
        workspace = Path(__file__).resolve().parents[2]
        sources = sorted(workspace.glob('*-kit/*-kit/examples/input/*.in'))
    if not sources:
        raise SystemExit('No snapshots found; supply an input JSON path.')
    output = Path('/output') if Path('/input').is_dir() else Path('output')
    for source in sources:
        save_answer(source, output / (source.stem + '.out'))


if __name__ == '__main__':
    main()
