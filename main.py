#!/usr/bin/env python3
"""Undervisited Radar: forecast which games with visits < 25,000 reach 100,000
visits within 30 days.

Usage: python3 main.py <snapshot.json> <output.json>
Deterministic, Python 3.13 stdlib only, <2s per case.

Model (weights tuned on the 12 practice snapshots, see /tmp/uv/train2.py):
  - Platform drift = total daily_visits recent7 / earlier7 ratio across all
    games; bands gate the pick count k.
  - Per eligible game, six required features (each with a few variants):
    momentum, linear-fit slope, spike-decay penalty, freshness bonus,
    favorites-ratio z-score, session-minutes bonus. Weighted sum ranks games.
"""
import json
import math
import sys

# ---- weights over the feature vector in FEATURES order -----------------------
W = [
    9.6206,   # 0  momentum: log1p(mean(last3)/max(1, mean(days1-10 pre-window)))
    7.6441,   # 1  momentum flag: >= 1.5
    -1.2183,  # 2  momentum raw (capped 6.5)
    -2.2309,  # 3  momentum vs recent baseline (last3 / mean(days 4..9))
    10.5872,  # 4  slope / mean level
    -3.4284,  # 5  slope / recent level
    -1.0132,  # 6  spike ratio: max(day)/median(nonzero), capped
    -0.6639,  # 7  spike flag: max > 2.5*median(nonzero)
    -8.0735,  # 8  spike decay: (max - current level)/max
    -0.9258,  # 9  (negated decay variant)
    -1.2895,  # 10 freshness flag: days_since_release < 7
    0.5287,   # 11 days_since_release capped 60 / 60
    0.3351,   # 12 favorites ratio z-scored within snapshot
    0.0439,   # 13 avg_session_min z-scored within snapshot
    3.4934,   # 14 zero-run flag: last 4+ days zero but level >= 99
    0.5538,   # 15 recent level: log1p(max(last3))
    9.1460,   # 16 nonzero-day coverage / 14
    -2.7194,  # 17 recent shape: 1 - mean(last7)/max(last7)
]

# pick count by drift band: viral, rising, flat, quiet (gates below)
K_VIRAL, K_RISING, K_FLAT, K_QUIET = 10, 2, 4, 0
GATE_RISING, GATE_VIRAL = 1.1111, 1.2119

ELIGIBLE_MAX_VISITS = 25000.0


def drift_ratio(games):
    tot = [0.0] * 14
    for g in games:
        for j, v in enumerate((g.get("daily_visits") or [])[:14]):
            tot[j] += float(v)
    return sum(tot[7:]) / max(1e-9, sum(tot[:7]))


def pick_count(ratio):
    if ratio > GATE_VIRAL:
        return K_VIRAL
    if ratio > GATE_RISING:
        return K_RISING
    if ratio > 1.07:
        return K_FLAT
    return K_QUIET


def _zs(xs):
    mu = sum(xs) / len(xs)
    sd = (sum((x - mu) ** 2 for x in xs) / len(xs)) ** 0.5 or 1.0
    return mu, sd


def features(g, fav_mu, fav_sd, sess_mu, sess_sd):
    dv = [float(v) for v in g["daily_visits"]]
    nz = sorted(v for v in dv if v > 0)
    m = len(nz)
    med = (nz[m // 2] if m % 2 else (nz[m // 2 - 1] + nz[m // 2]) / 2) if m else 0.0
    maxd = max(dv)
    my = sum(dv) / 14
    den = sum((x - 6.5) ** 2 for x in range(14))
    slope = sum((x - 6.5) * (y - my) for x, y in zip(range(14), dv)) / max(1e-9, den)

    # momentum: mean(last3) / max(1, mean of the 10 days before that window)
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
    spike_flag = 1.0 if (med > 0 and maxd > 2.5 * med) else 0.0
    spike_decay = min(1.0, max(0.0, (maxd - lvl) / maxd)) if maxd > 0 else 0.0

    days = g["days_since_release"]
    fav_z = max(-2.0, min(2.0, (g["favorites"] / max(1, g["visits"]) - fav_mu) / fav_sd))
    sess_z = max(-2.0, min(2.0, (g["avg_session_min"] - sess_mu) / sess_sd))

    return [
        math.log1p(min(momentum, 6.5)),
        1.0 if momentum >= 1.5 else 0.0,
        min(momentum, 6.5),
        math.log(max(momold, 0.3)),
        max(-2.0, min(4.0, slope / max(1.0, my))),
        max(-2.0, min(4.0, slope / max(1.0, lvl))),
        min(spike_ratio, 50.0) / 50.0,
        spike_flag,
        spike_decay,
        -spike_decay,
        1.0 if days < 7 else 0.0,
        min(days, 60) / 60,
        fav_z,
        sess_z,
        1.0 if (zrun >= 4 and lvl >= 99) else 0.0,
        math.log1p(min(lvl, 3000)),
        min(len(nz), 14) / 14,
        1.0 - shape,
    ]


def rank_games(snapshot):
    games = snapshot["games"]
    fr = [g["favorites"] / max(1, g["visits"]) for g in games]
    fav_mu, fav_sd = _zs(fr)
    sess = [g["avg_session_min"] for g in games]
    sess_mu, sess_sd = _zs(sess)

    scored = []
    for g in games:
        if g["visits"] >= ELIGIBLE_MAX_VISITS:
            continue
        f = features(g, fav_mu, fav_sd, sess_mu, sess_sd)
        scored.append((sum(c * x for c, x in zip(W, f)), str(g["id"])))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return scored


def run(snapshot):
    ratio = drift_ratio(snapshot["games"])
    k = pick_count(ratio)
    scored = rank_games(snapshot)
    return [gid for _, gid in scored[:k]]


def main():
    if len(sys.argv) < 3:
        print("usage: main.py <snapshot.json> <output.json>", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1], "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = run(snapshot)
    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")


if __name__ == "__main__":
    main()
