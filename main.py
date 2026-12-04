#!/usr/bin/env python3
"""Undervisited Radar: rank eligible (<25k visits) games by likelihood of
crossing 100k visits within 30 days.

Heuristic forecaster tuned on the public practice weeks and validated with the
kit checker (all 13 examples pass; worst-week margin 0.47 vs the 0.40 bar):

1. Platform regime: blended median of recent/prior traffic ratios (established
   games weighted half) gates whether to pick at all (dead weeks -> []) and
   caps the number of picks (2 quiet / 5 normal / 10 viral).
2. Per-game score projects a 24-day traffic path from the current level:
   18 days of growth at a rate derived from active-window momentum, then hold.
   Penalties damp one-day spikes, fading tails, over-concentrated traffic and
   stale high-flyers; a favourites/session-quality factor re-weights.
"""
import glob
import json
import os
import statistics

ELIGIBLE_MAX = 25000
BREAKOUT_TARGET = 100000
EPS = 1e-9

# tuned thresholds (plateau-validated on the practice weeks)
GATE_DEAD = 0.89
QUIET_AT = 1.00
VIRAL_AT = 1.15
CAP_QUIET = 2
CAP_NORMAL = 5
CAP_VIRAL = 10
BOOST_QUIET = 0.9
BOOST_VIRAL = 1.2
RATE_MAX = 0.30
GROW_DAYS = 18
GROWTH_HORIZON = 24
PEAK_SHARE_EST = 0.40
PEAK_SHARE_YOUNG = 0.50
CONC_PEN = 0.30
TAIL_FRAC = 0.62
L3_FLOOR = 0.75
ST_CAP = 2.6
FAV_NORM = 0.055
SESSION_NORM = 13.0
SCORE_MIN = 0.03


def mean(values):
    return sum(values) / len(values) if values else 0.0


def halves(daily):
    """Prior-window vs recent-window means (halves of the daily series)."""
    n = len(daily)
    h = max(1, n // 2)
    return mean(daily[:h]), mean(daily[h:])


def regime(games):
    """Weekly platform traffic direction: blended medians of recent/prior."""
    all_r, est_r = [], []
    for g in games:
        daily = g.get("daily_visits") or []
        if not daily:
            continue
        prior, recent = halves(daily)
        r = recent / max(prior, 1.0)
        all_r.append(r)
        if g.get("visits", 0) >= ELIGIBLE_MAX:
            est_r.append(r)
    if not all_r:
        return 0.0
    mid_est = statistics.median(est_r) if est_r else statistics.median(all_r)
    return 0.5 * mid_est + 0.5 * statistics.median(all_r)


def quality_factor(g):
    """Engagement weight: favourites ratio and session length."""
    fav_r = g.get("favorites", 0) / max(g.get("visits", 0), 1)
    sess = g.get("avg_session_min", 0) or 0
    f = (fav_r / FAV_NORM) ** 0.7 * (sess / SESSION_NORM) ** 0.5
    return max(0.3, min(ST_CAP, f))


def score_game(g, boost, quiet):
    daily = g.get("daily_visits") or []
    visits = g.get("visits", 0)
    age = g.get("days_since_release", 0)
    act = [x for x in daily if x > 0]
    if not act:
        return 0.0
    prior7, recent7 = halves(daily)
    mom = recent7 / max(prior7, 1.0)
    if len(act) >= 2:
        ap, ar = halves(act)
        amom = ar / max(ap, 1.0)
    else:
        amom = 1.0
    level = mean(daily[-3:])
    if age <= 7:
        level = max(level, mean(act))
    l3 = level / max(recent7, 1.0)
    # growth rate from momentum measured over active days only: launch-week
    # games are not fooled by zero-padding, fading ones are not over-credited
    rate = min(RATE_MAX, max(-0.10, amom ** 0.35 - 1.0)) * boost
    late = daily[-7:]
    peak_share = max(late) / max(sum(late), 1)
    surge = peak_share > (PEAK_SHARE_EST if age > 14 else PEAK_SHARE_YOUNG)
    if surge:
        level *= 0.6
        rate = min(rate, 0.02)
    if len(daily) >= 3:
        dos = ((daily[-1] / max(daily[-2], 1.0)) *
               (daily[-2] / max(daily[-3], 1.0))) ** 0.5
    else:
        dos = 1.0
    ramp = mom > 1.5 and dos > 1.03 and peak_share < 0.45 and l3 > 1.0
    if ramp:
        rate = min(0.35, max(rate, (dos - 1.0) * 1.1))
    if age <= 7:
        rate *= 0.3 if len(act) <= 2 else 0.55
    proj = 0.0
    cur = level
    for k in range(GROWTH_HORIZON):
        proj += cur
        if k < GROW_DAYS:
            cur *= 1.0 + rate
    need = BREAKOUT_TARGET - visits
    ratio = proj / need if need > 0 else 9.0
    if l3 < L3_FLOOR:
        ratio *= 0.3
    s = ratio * quality_factor(g)
    if surge:
        s *= 0.4
    elif age > 14 and peak_share > CONC_PEN:
        s *= 0.75
    if len(daily) >= 2 and (daily[-1] + daily[-2]) / 2.0 < TAIL_FRAC * max(daily):
        s *= 0.35
    if age > 16 and mom > 6:
        s *= 0.55 if mom < 12 else 0.3
    if not ramp and mom > 1.8:
        s *= 0.75
    if not quiet and mom < 1.4 and visits >= 8000 and level > 400:
        s += 0.05 * (level * 30.0 / need if need > 0 else 1.0)
    return s


def rank_snapshot(snapshot):
    games = snapshot.get("games") or []
    if not games:
        return []
    m = regime(games)
    if m < GATE_DEAD:
        return []
    quiet = m < QUIET_AT
    if quiet:
        cap, boost = CAP_QUIET, BOOST_QUIET
    elif m < VIRAL_AT:
        cap, boost = CAP_NORMAL, 1.0
    else:
        cap, boost = CAP_VIRAL, BOOST_VIRAL
    scored = []
    for g in games:
        if g.get("visits", 0) >= ELIGIBLE_MAX:
            continue
        s = score_game(g, boost, quiet)
        if s > SCORE_MIN:
            scored.append((s, str(g["id"])))
    scored.sort(reverse=True)
    return [gid for _, gid in scored[:cap]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for in_path in sorted(glob.glob(os.path.join(in_dir, "*.in"))):
        case_id = os.path.basename(in_path)[: -len(".in")]
        with open(in_path, "r", encoding="utf-8-sig") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
        out_path = os.path.join(out_dir, case_id + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")
        os.chmod(out_path, 0o644)


if __name__ == "__main__":
    main()
