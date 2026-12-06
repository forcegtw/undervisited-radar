#!/usr/bin/env python3
"""Undervisited Radar: forecast which low-visit games break out (100k visits in 30 days).

Usage: python3 main.py <snapshot.json> <output.json>
Deterministic, stdlib only.
"""
import json
import math
import sys

# ---- tuned weights (tuned on the 12 practice snapshots) ----
A_MOM = 3.6510        # log momentum, capped
B_SLOPE = 4.0650      # relative OLS slope, clipped
C_FRESH = -3.6756     # freshness bonus (negative: tuning found fresher = riskier)
D_SPIKE = 6.9947      # spike-decay penalty (max vs 2.5x median of nonzero days)
E_FAVZ = 0.9568       # favorites-ratio z-score
F_SESSZ = 0.2592      # session-min z-score
G_RATIO7 = -0.5879    # per-game recent7/earlier7
H_LAUNCH = 3.2754     # launch pattern: >=4 trailing zero days + level >= LVL_MIN
I_MOMOLD = 0.2388     # log of last3/prev6 ratio
J_SHAPE = 4.7831      # sustained-shape penalty (1 - mean7/max7)
K_NZ = 0.3292         # nonzero-day fraction
L_LVL = 1.4949        # log max of last 3 days
M_DSR = 2.9801        # days-since-release penalty
N_MOMGATE = 7.3840    # bonus when momentum >= MOM_GATE
CAP_M = 6.4649        # momentum cap inside log1p
LVL_MIN = 99.0111     # level threshold for launch bonus
MOM_GATE = 1.9284     # momentum gate

VIRAL_T = 1.15
RISING_T = 1.07
QUIET_T = 0.93
K_VIRAL, K_RISING, K_FLAT, K_QUIET = 4, 2, 0, 0


def platform_drift(games):
    tot = [0.0] * 14
    for g in games:
        for i, v in enumerate(g["daily_visits"]):
            tot[i] += v
    return sum(tot[7:]) / max(1e-9, sum(tot[:7]))


def prep_stats(games):
    def ms(xs):
        if not xs:
            return 0.0, 1.0
        mu = sum(xs) / len(xs)
        sd = (sum((x - mu) ** 2 for x in xs) / len(xs)) ** 0.5 or 1.0
        return mu, sd
    fr = [g["favorites"] / max(1, g["visits"]) for g in games]
    mu, sd = ms(fr)
    sess = [g["avg_session_min"] for g in games]
    cmu, csd = ms(sess)
    return mu, sd, cmu, csd


def _slope_rel(dv):
    n = len(dv)
    mx = (n - 1) / 2
    my = sum(dv) / n
    den = sum((x - mx) ** 2 for x in range(n))
    s = sum((x - mx) * (y - my) for x, y in zip(range(n), dv)) / max(1e-9, den)
    return s / max(1.0, my)


def features(g, mu, sd, cmu, csd):
    dv = g["daily_visits"]
    nz = [v for v in dv if v > 0]
    med = sorted(nz)[len(nz) // 2] if nz else 0
    maxd = max(dv)
    spike = maxd / max(1e-9, med) if med > 0 else 0.0
    n = len(dv)
    mx = (n - 1) / 2
    my = sum(dv) / n
    den = sum((x - mx) ** 2 for x in range(n))
    slope = sum((x - mx) * (y - my) for x, y in zip(range(n), dv)) / max(1e-9, den)
    slope_rel = slope / max(1.0, my)
    fresh = 1.0 if g["days_since_release"] < 7 else 0.0
    favr = g["favorites"] / max(1, g["visits"])
    favz = (favr - mu) / sd
    sessz = (g["avg_session_min"] - cmu) / csd
    r7 = sum(dv[7:])
    e7 = sum(dv[:7])
    ratio7 = r7 / max(1e-9, e7)
    m3 = sum(dv[-3:]) / 3
    pre = sum(dv[:10]) / max(1, min(10, len(dv)))
    momentum = m3 / max(1, pre)
    zrun = 0
    for v in reversed(dv):
        if v == 0:
            zrun += 1
        else:
            break
    lvl = max(dv[-3:])
    prev6 = dv[-9:-3] if len(dv) >= 9 else dv[:-3]
    p6 = sum(prev6) / len(prev6) if prev6 else 0.0
    momold = min(sum(l3 := dv[-3:]) / 3 / max(1e-9, p6), 30.0) if p6 > 0 else 0.0
    l7 = dv[-7:]
    m7 = max(l7)
    shape = (sum(l7) / len(l7) / m7) if m7 > 0 else 0.0
    return dict(slope_rel=slope_rel, spike=spike, fresh=fresh, favz=favz,
                sessz=sessz, ratio7=ratio7, momentum=momentum, zrun=zrun,
                lvl=lvl, momold=momold, shape=shape, nz=len(nz),
                dsr=g["days_since_release"], id=g["id"])


def score_game(f):
    s = 0.0
    s += A_MOM * math.log1p(min(f["momentum"], CAP_M))
    s += B_SLOPE * max(-2, min(4, f["slope_rel"]))
    s += C_FRESH * f["fresh"]
    s -= D_SPIKE * min(f["spike"], 50) / 50
    s += E_FAVZ * max(-2, min(2, f["favz"]))
    s += F_SESSZ * max(-2, min(2, f["sessz"]))
    s += G_RATIO7 * min(f["ratio7"], 20)
    s += H_LAUNCH * (1.0 if f["zrun"] >= 4 and f["lvl"] >= LVL_MIN else 0.0)
    s += I_MOMOLD * math.log(max(f["momold"], 0.3))
    s -= J_SHAPE * (1.0 - f["shape"])
    s += K_NZ * min(f["nz"], 14) / 14
    s += L_LVL * math.log1p(min(f["lvl"], 3000))
    s -= M_DSR * min(f["dsr"], 60) / 60
    s += N_MOMGATE if f["momentum"] >= MOM_GATE else 0.0
    return s


def rank(snapshot):
    games = [g for g in snapshot["games"] if g["visits"] < 25000]
    if not games:
        return []
    drift = platform_drift(snapshot["games"])
    stats = prep_stats(games)
    scored = [(score_game(features(g, *stats)), str(g["id"]), g["id"])
              for g in games]
    scored.sort(key=lambda t: (-t[0], t[1]))
    if drift > VIRAL_T:
        k = K_VIRAL
    elif drift > RISING_T:
        k = K_RISING
    elif drift >= QUIET_T:
        k = K_FLAT
    else:
        k = K_QUIET
    return [gid for _, _, gid in scored[:k]]


def main():
    snapshot = json.load(open(sys.argv[1]))
    ranked = rank(snapshot)
    with open(sys.argv[2], "w") as f:
        json.dump({"ranked": ranked}, f)


if __name__ == "__main__":
    main()
