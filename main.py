#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to pass 100k visits
in the 30 days after a snapshot.

Approach (fitted on the 12 public practice snapshots):
  * Robust level: a spike-clipped log-linear fit of the game's daily visits
    over its active days (days since release), so one-day spikes cannot
    inflate the level. The level used is min(fitted last-day value, last day).
  * Growth: the fitted log-slope, shrunk toward zero when few active days
    exist (a 2-day launch's slope is mostly noise) and capped for very
    young games. The score integrates level * exp(slope * t) over the next
    30 days and divides by the daily run-rate the game still needs to
    reach 100k visits; the integral, not one horizon day, is what a fast
    grower actually banks.
  * Quality: favorites share and session length are noisy staying-power
    signals; they multiply the score, capped so extremes cannot dominate.
  * Week kind: the platform drift of established games (visits >= 25k)
    separates no-breakout weeks (~0.85-0.88) from quiet weeks (~0.98+);
    below 0.93 the answer is empty, since any pick on such a week scores 0.
  * Picks: every eligible game scoring >= 1.5, best first, at most 10.
    The threshold makes the list short on quiet weeks (where extra picks
    dilute the score) and full on viral weeks.

Stdlib only. Fully deterministic: no randomness, no clock, no network.
Reads one snapshot JSON from /input/<id>.in (or argv paths) and writes
{"ranked": [...]} to /output/<id>.out.
"""

import json
import math
import os
import sys

# --- tuned constants (see README) ---
DRIFT_EMPTY = 0.93      # established-game drift below this -> answer []
PICK_THRESHOLD = 1.5    # minimum score to be picked
GROWTH_DAYS = 30.0      # days the fitted growth is integrated over
SLOPE_SHRINK = 6.0      # slope shrinkage vs active-day count
YOUNG_DAYS = 5          # games this young get their slope capped
YOUNG_SLOPE_CAP = 0.04
SLOPE_CAP = 0.25
SLOPE_FLOOR = -0.05
QUALITY_CAP = 2.5
TARGET_VISITS = 100000
ELIGIBLE_BELOW = 25000
MAX_PICKS = 10


def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(vals[mid])
    return (vals[mid - 1] + vals[mid]) / 2.0


def fit_level_and_slope(daily, active_days):
    """Spike-clipped log-linear fit over the game's active days.

    Returns (fitted level at the last active day, log-slope per day).
    Days before release are structural zeros and are excluded.
    """
    m = min(len(daily), max(1, active_days))
    act = daily[-m:] if m else []
    if not act:
        return 0.0, 0.0
    med = median(act)
    cap = max(3.0 * med, 1.0)
    xs = list(range(len(act)))
    ys = [math.log(min(v, cap) + 1.0) for v in act]
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return float(act[-1]), 0.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    fit = math.exp(my + slope * (n - 1 - mx)) - 1.0
    return max(fit, 0.0), slope


def game_score(game):
    """Predicted breakout strength; higher means more likely to reach 100k."""
    visits = game.get("visits", 0)
    if not isinstance(visits, (int, float)) or visits >= ELIGIBLE_BELOW:
        return None
    daily = game.get("daily_visits") or []
    if not daily:
        return 0.0
    days = game.get("days_since_release", len(daily))
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = len(daily)
    fit, slope = fit_level_and_slope(daily, days)
    last = daily[-1]
    level = min(fit, float(last))
    if level <= 0:
        return 0.0
    m = min(len(daily), max(1, days))
    if m > 1:
        slope *= (m - 1) / (m - 1 + SLOPE_SHRINK)
    else:
        slope = 0.0
    if m <= YOUNG_DAYS:
        slope = min(slope, YOUNG_SLOPE_CAP)
    slope = max(SLOPE_FLOOR, min(slope, SLOPE_CAP))
    need = (TARGET_VISITS - visits) / 30.0
    if need <= 0:
        return 0.0
    # Expected 30-day total if the fitted growth persists: the integral of
    # level * exp(slope * t) over the next 30 days, not the level at one
    # horizon day. For a fast grower the integral is far above any single
    # day's value (slope 0.2: the 30-day average is ~67x level, the day-18
    # value only ~37x), which is what the weakest practice weeks missed.
    if abs(slope) < 1e-9:
        growth = 1.0
    else:
        growth = (math.exp(GROWTH_DAYS * slope) - 1.0) / (GROWTH_DAYS * slope)
    value = level * growth / need
    fav = game.get("favorites", 0)
    try:
        fav_ratio = float(fav) / float(visits) if visits else 0.0
    except (TypeError, ValueError):
        fav_ratio = 0.0
    try:
        sess = float(game.get("avg_session_min", 0) or 0)
    except (TypeError, ValueError):
        sess = 0.0
    quality = (0.5 + fav_ratio / 0.07) * (0.7 + sess / 25.0)
    value *= min(quality, QUALITY_CAP)
    med = median(daily[-m:]) if m else 0.0
    if med > 0:
        # A last day far above the game's own 14-day median is a one-day
        # spike that fades within days, not a new level: damp it from 2.5x
        # (the old 3.0x bar let clear spikes through nearly undamped).
        spike = last / med
        if spike > 2.5:
            value *= (2.5 / spike) ** 0.5
    return value


def platform_drift(games):
    """Last-3-days / first-3-days total daily visits of established games."""
    est = [g for g in games
           if isinstance(g.get("visits"), (int, float))
           and g["visits"] >= ELIGIBLE_BELOW
           and isinstance(g.get("daily_visits"), list)
           and len(g["daily_visits"]) >= 3]
    if not est:
        return 1.0
    first = sum(sum(g["daily_visits"][:3]) for g in est)
    last = sum(sum(g["daily_visits"][-3:]) for g in est)
    return last / first if first > 0 else 1.0


def rank(snapshot):
    games = snapshot.get("games") or []
    if platform_drift(games) < DRIFT_EMPTY:
        return []
    scored = []
    for game in games:
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        value = game_score(game)
        if value is None or value < PICK_THRESHOLD:
            continue
        scored.append((-value, gid))
    scored.sort()
    return [gid for _, gid in scored[:MAX_PICKS]]


def find_io_paths(argv):
    """Return (input_path, output_path).

    argv paths win; otherwise the single .in file under /input (or ./input)
    maps to the same-named .out under /output (or ./output).
    """
    if len(argv) >= 3:
        return argv[1], argv[2]
    if len(argv) == 2:
        inp = argv[1]
        base = os.path.basename(inp)
        stem = base[:-3] if base.endswith(".in") else base
        return inp, os.path.join("/output", stem + ".out")
    for in_dir, out_dir in (("/input", "/output"), ("./input", "./output")):
        try:
            names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
        except OSError:
            continue
        if names:
            stem = names[0][:-3]
            return os.path.join(in_dir, names[0]), os.path.join(out_dir, stem + ".out")
    return None, None


def main(argv):
    in_path, out_path = find_io_paths(argv)
    if in_path is None:
        raise SystemExit("no input snapshot found (expected /input/<id>.in)")
    with open(in_path, "r", encoding="utf-8-sig") as f:
        snapshot = json.load(f)
    picks = rank(snapshot)
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"ranked": picks}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
