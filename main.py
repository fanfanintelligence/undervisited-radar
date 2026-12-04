#!/usr/bin/env python3
"""Undervisited Radar: rank eligible games likely to break out in 30 days."""
import glob
import json
import os
import statistics

ELIGIBLE_MAX = 25000
BREAKOUT_TARGET = 100000
EPS = 1e-9
FAV_NORM = 0.055
SESSION_NORM = 13.0


def mean(values):
    return sum(values) / len(values) if values else 0.0


def history(daily):
    """Drop pre-release zero days so windows see real history."""
    i = 0
    while i < len(daily) and daily[i] == 0:
        i += 1
    return daily[i:] or daily


def split_window(daily):
    """Prior window vs recent window."""
    d = history(daily)
    n = len(d)
    if n > 7:
        return d[: n - 7], d[-7:]
    half = n // 2
    if half == 0:
        return d, d
    return d[:half], d[n - half:]


def momentum(daily):
    prior, recent = split_window(daily)
    if not recent:
        return 0.0
    return mean(recent) / max(mean(prior), EPS)


def platform_cap(games):
    """Weekly regime from blended medians of recent/prior visit ratios."""
    all_ratios = []
    established_ratios = []
    for game in games:
        daily = game.get("daily_visits") or []
        if not daily:
            continue
        ratio = momentum(daily)
        all_ratios.append(ratio)
        if game["visits"] >= ELIGIBLE_MAX:
            established_ratios.append(ratio)
    if not all_ratios:
        return 0
    med_all = statistics.median(all_ratios)
    med_est = statistics.median(established_ratios) if established_ratios else med_all
    blend = (med_all + med_est) / 2.0
    if blend >= 1.15:
        return 10
    if blend >= 0.99:
        return 7
    if blend > 0.89:
        return 3
    return 0


def score_game(game):
    visits = game["visits"]
    age = game["days_since_release"]
    daily = game.get("daily_visits") or []
    hist = history(daily)
    mom = momentum(daily)
    growth = min(max(mom ** (1.0 / 7.0) - 1.0, -0.05), 0.20)
    fresh = age <= 14
    peak_share = 0.0
    if hist:
        last7 = hist[-7:]
        peak_share = max(last7) / max(sum(last7), 1)
    if fresh and peak_share > 0.5:
        growth = min(growth, 0.05)
    if not fresh and peak_share > 0.45:
        growth = min(growth, 0.05)
    base = mean(hist[-3:]) if hist else 0.0
    projected = sum(base * (1.0 + growth) ** min(day, 14) for day in range(30))
    score = projected / (BREAKOUT_TARGET - visits)
    fav_factor = (game["favorites"] / visits / FAV_NORM) if visits > 0 else 0.0
    fav_factor = max(fav_factor, 0.05) ** 0.5
    session_factor = max(game["avg_session_min"] / SESSION_NORM, 0.05) ** 0.25
    score *= fav_factor * session_factor
    if fresh and peak_share > 0.5:
        score *= 0.7
    if not fresh and peak_share > 0.45:
        score *= 0.55
    peak = max(hist) if hist else 0.0
    if peak > 0 and hist and hist[-1] < 0.72 * peak:
        score *= 0.5
    if mom > 6 and age > 16:
        score *= 0.3
    if mom > 1.6:
        deltas = [hist[i] - hist[i - 1] for i in range(1, len(hist))]
        if sum(1 for d in deltas[-5:] if d > 0) < 4:
            score *= 0.75
    if 0.85 <= mom <= 1.15 and visits < 8000 and age <= 60:
        score *= 1.15
    return score


def rank_snapshot(snapshot):
    games = snapshot.get("games") or []
    cap = platform_cap(games)
    if cap <= 0:
        return []
    eligible = [g for g in games if g["visits"] < ELIGIBLE_MAX]
    scored = sorted(eligible, key=lambda g: (-score_game(g), str(g["id"])))
    return [str(g["id"]) for g in scored[:cap]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for in_path in sorted(glob.glob(os.path.join(in_dir, "*.in"))):
        case_id = os.path.basename(in_path)[: -len(".in")]
        with open(in_path, "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
        out_path = os.path.join(out_dir, case_id + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")
        os.chmod(out_path, 0o644)


if __name__ == "__main__":
    main()
