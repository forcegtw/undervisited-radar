#!/usr/bin/env python3
"""Undervisited Radar: forecast which low-visit games reach 100,000 visits in 30 days.

Deterministic; Python 3 stdlib only. Reads a snapshot JSON at argv[1] and writes
{"ranked": [ids]} to argv[2].
"""
import json
import math
import sys

# feature weights (tuned on the kit's 12 practice snapshots)
W = [9.8514, 7.9669, -1.5331, -2.2274, 10.6324, -4.4464, -0.4335, -0.0589,
     -8.4316, -0.143, -1.0838, -0.2695, 0.2892, -0.0067, 3.3644, 0.9607,
     8.6888, -2.4785]
# pick counts by drift regime: (high, mid, flat-band, quiet) with drift gates
K = [10, 3, 2, 0]
GATE_MID, GATE_HIGH = 1.1453, 1.2479


def stats(games):
    fr = [g["favorites"] / max(1, g["visits"]) for g in games]
    mu = sum(fr) / len(fr)
    sd = (sum((x - mu) ** 2 for x in fr) / len(fr)) ** 0.5 or 1.0
    ss = [g["avg_session_min"] for g in games]
    cmu = sum(ss) / len(ss)
    csd = (sum((x - cmu) ** 2 for x in ss) / len(ss)) ** 0.5 or 1.0
    return mu, sd, cmu, csd


def features(g, mu, sd, cmu, csd):
    dv = g["daily_visits"]
    nz = [v for v in dv if v > 0]
    s = sorted(nz)
    m = len(s)
    med = (s[m // 2] if m % 2 else (s[m // 2 - 1] + s[m // 2]) / 2) if m else 0
    maxd = max(dv)
    my = sum(dv) / 14
    den = sum((x - 6.5) ** 2 for x in range(14))
    slope = sum((x - 6.5) * (y - my) for x, y in zip(range(14), dv)) / max(1e-9, den)
    fr = g["favorites"] / max(1, g["visits"])
    m3 = sum(dv[-3:]) / 3
    pre10 = sum(dv[:10]) / 10
    momentum = m3 / max(1, pre10)
    pre6 = sum(dv[-9:-3]) / 6
    momold = min(m3 / max(1e-9, pre6), 30.0) if pre6 > 0 else 0.0
    l7 = dv[-7:]
    m7 = max(l7)
    shape = sum(l7) / 7 / m7 if m7 > 0 else 0.0
    zrun = 0
    for v in reversed(dv):
        if v == 0:
            zrun += 1
        else:
            break
    lvl = max(dv[-3:])
    spike_ratio = maxd / max(1e-9, med) if med > 0 else 0.0
    spike_flag = 1.0 if maxd > 2.5 * med and med > 0 else 0.0
    spike_decay = min(1.0, max(0.0, (maxd - lvl) / maxd)) if maxd > 0 else 0.0
    days = g["days_since_release"]
    return [
        math.log1p(min(momentum, 6.5)),
        1.0 if momentum >= 1.5 else 0.0,
        min(momentum, 6.5),
        math.log(max(momold, 0.3)),
        max(-2, min(4, slope / max(1.0, my))),
        max(-2, min(4, slope / max(1.0, lvl))),
        min(spike_ratio, 50) / 50,
        spike_flag,
        spike_decay,
        -spike_decay,
        1.0 if days < 7 else 0.0,
        min(days, 60) / 60,
        max(-2, min(2, (fr - mu) / sd)),
        max(-2, min(2, (g["avg_session_min"] - cmu) / csd)),
        1.0 if zrun >= 4 and lvl >= 99 else 0.0,
        math.log1p(min(lvl, 3000)),
        min(len(nz), 14) / 14,
        1.0 - shape,
    ]


def main():
    with open(sys.argv[1]) as f:
        snap = json.load(f)
    games = snap["games"]
    mu, sd, cmu, csd = stats(games)
    tot = [0.0] * 14
    for g in games:
        for j, v in enumerate(g["daily_visits"][:14]):
            tot[j] += v
    drift = sum(tot[7:]) / max(1e-9, sum(tot[:7]))
    if drift > GATE_HIGH:
        k = K[0]
    elif drift > GATE_MID:
        k = K[1]
    elif drift > 1.07:
        k = K[2]
    else:
        k = K[3]
    elig = [(features(g, mu, sd, cmu, csd), str(g["id"]))
            for g in games if g["visits"] < 25000]
    scored = [(sum(c * x for c, x in zip(W, f)), gid) for f, gid in elig]
    scored.sort(key=lambda t: (-t[0], t[1]))
    ranked = [gid for _, gid in scored[:k]]
    with open(sys.argv[2], "w") as f:
        json.dump({"ranked": ranked}, f)


if __name__ == "__main__":
    main()
