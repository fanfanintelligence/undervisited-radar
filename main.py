#!/usr/bin/env python3
# Undervisited Radar: rank eligible games (<25k visits) likely to pass 100k in 30 days.
import json, os, statistics

IN_DIR = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
OUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")

def halves_rate(d):
    n = len(d)
    h = max(1, n // 2)
    p7 = sum(d[:h]) / h
    r7 = sum(d[h:]) / (n - h)
    return p7, r7

def regime(games):
    # platform drift from established games + all games, blended
    est = [g for g in games if g["visits"] >= 25000]
    def gr(g):
        p7, r7 = halves_rate(g["daily_visits"])
        return r7 / max(p7, 1.0)
    vals = [gr(g) for g in games]
    a = statistics.median([gr(g) for g in est]) if est else 1.0
    b = statistics.median(vals) if vals else 1.0
    return 0.5 * a + 0.5 * b

def score_game(g, boost, quiet):
    d = g["daily_visits"]
    visits = g["visits"]
    days = g["days_since_release"]
    n = len(d)
    act = [x for x in d if x > 0]
    nact = len(act)
    p7, r7 = halves_rate(d)
    mom = r7 / max(p7, 1.0)
    c = sum(d[-3:]) / 3.0  # current daily rate
    if days <= 7:
        # calendar-3 mean dilutes young games still ramping from zero
        c = max(c, sum(act) / nact)
    late_ratio = c / max(r7, 1.0)  # current rate vs recent-half average
    g_rate = max(-0.10, min(0.25, mom ** 0.35 - 1.0)) * boost
    # a surge concentrates its late volume into one or two peak days;
    # genuine ramps spread it (established breakouts: peak_share <= 0.34)
    late = d[-7:]
    peak_share = max(late) / max(sum(late), 1)
    tail2 = (d[-1] + d[-2]) / 2.0 if nact >= 2 else d[-1]
    surge = peak_share > (0.45 if days > 14 else 0.6)
    if surge:
        c *= 0.6  # the peak will not repeat; forecast lower
        g_rate = min(g_rate, 0.02)
    # geometric-mean day-over-day growth over the last 3 days (1.0 = flat)
    dos_growth = ((d[-1] / max(d[-2], 1.0)) * (d[-2] / max(d[-3], 1.0))) ** 0.5
    # sustained smooth ramp: the breakout archetype
    ramp = mom > 1.5 and dos_growth > 1.03 and peak_share < 0.45 and late_ratio > 1.0
    if ramp:
        g_rate = min(0.35, max(g_rate, (dos_growth - 1.0) * 1.1))
    if days <= 7:
        g_rate *= 0.3 if nact <= 2 else 0.55  # launch rates cool off
    # 30-day projection: capped compounding for 12 days then hold
    proj = 0.0
    cur = c
    for k in range(30):
        proj += cur
        if k < 12:
            cur *= 1.0 + g_rate
    need = 100000 - visits
    ratio = proj / need if need > 0 else 9.0
    if late_ratio < 0.75:  # already fading
        ratio *= 0.3
    # staying power from favorites ratio and session length (noisy)
    fav_r = g["favorites"] / max(visits, 1)
    staying_power = max(0.3, min(2.2, (fav_r / 0.055) ** 0.7 * (g["avg_session_min"] / 13.0) ** 0.5))
    s = ratio * staying_power
    if surge:
        s *= 0.4  # single-surge games collapse rather than compound
    elif days > 14 and peak_share > 0.36:
        s *= 0.75  # too concentrated to keep compounding
    if tail2 < 0.72 * max(d):
        s *= 0.35  # past the peak and sliding: fading launch or dead spike
    if days > 16 and mom > 6:
        s *= 0.55 if mom < 12 else 0.3  # old games that suddenly jumped
    if not ramp and mom > 1.8:
        s *= 0.75  # momentum without a smooth ramp is suspect
    # flat games with low headroom may still rise later: small credit
    if not quiet and mom < 1.4 and visits >= 8000 and c > 400:
        s += 0.05 * (c * 30.0 / need if need > 0 else 1)
    return s

def solve(snap):
    games = snap["games"]
    m = regime(games)
    if m < 0.89:  # dead week: nothing broke out
        return []
    if m < 0.99:  # quiet: few breakouts, wrong picks cost most here
        k, boost, quiet = 3, 0.75, True
    elif m < 1.15:  # normal
        k, boost, quiet = 7, 1.0, False
    else:  # viral
        k, boost, quiet = 10, 1.2, False
    elig = [g for g in games if g["visits"] < 25000]
    scored = sorted(((score_game(g, boost, quiet), g["id"]) for g in elig), reverse=True)
    return [gid for s, gid in scored[:k] if s > 0.025]  # admit borderline candidates

def main():
    if not os.path.isdir(IN_DIR):
        return
    os.makedirs(OUT_DIR, exist_ok=True)
    for fn in sorted(os.listdir(IN_DIR)):
        if not fn.endswith(".in"):
            continue
        with open(os.path.join(IN_DIR, fn), "rb") as f:
            snap = json.loads(f.read().decode("utf-8-sig"))
        ranked = solve(snap)[:10]
        out = os.path.join(OUT_DIR, fn[:-3] + ".out")
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps({"ranked": ranked}))

if __name__ == "__main__":
    main()
