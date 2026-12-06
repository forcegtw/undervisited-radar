#!/usr/bin/env python3
"""Undervisited Radar: forecast which low-visit games break out (100k visits) within 30 days.

Usage: python3 main.py <snapshot.json> <output.json>
Deterministic; pure stdlib. Tuned on the 12 practice snapshots (avg 0.7132 on the kit checker).
"""
import json
import math
import sys

# Drift gates: platform recent7/earlier7 ratio -> (viral, rising) thresholds.
GATE_VIRAL = 1.216
GATE_RISING = 1.1182
# Picks per platform regime: [viral, rising, flat, quiet].
K_BY_REGIME = [10, 2, 7, 0]

W_MOMENTUM_LOG = 1.8386      # log(1+momentum), momentum = mean(last3)/max(1, mean(d1-10))
W_MOMENTUM_FLAG = 5.2321     # momentum >= 1.5 indicator
W_MOMENTUM_RAW = 0.5914      # momentum capped at 6.5
W_MOM_BASELINE = -2.1544     # log(momentum vs days 4-9 baseline), capped at 30
W_SLOPE_MEAN = -0.4253       # 14-day linear slope / mean level
W_SLOPE_LEVEL = -2.7590      # 14-day linear slope / recent level
W_SPIKE_RATIO = -8.4567      # max day / median(nonzero), capped at 50 -> /50
W_SPIKE_FLAG = 2.4936        # max > 2.5 * median indicator
W_SPIKE_DECAY = -2.9803      # (max - recent level) / max, when spiking
W_DECAY_NEG = 8.1677         # negative spike-decay amount
W_FRESH = -3.9808            # days_since_release < 7
W_DAYS_CAPPED = 1.0626       # min(days_since_release, 60) / 60
W_FAV_Z = 1.0144             # favorites/visits z-score within snapshot (eligible games)
W_SESS_Z = -0.1133           # avg_session_min z-score within snapshot
W_ZERO_RUN = 0.5223          # >= 4 trailing zero days and recent level >= 99
W_LEVEL = 0.9797             # log1p(recent level, capped 3000)
W_COVERAGE = 1.5393          # fraction of nonzero days
W_SHAPE = -6.0160            # 1 - mean(last7)/max(last7): sustained recent demand


def _median(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _slope14(dv):
    mean_y = sum(dv) / len(dv)
    den = sum((x - 6.5) ** 2 for x in range(len(dv)))
    return sum((x - 6.5) * (y - mean_y) for x, y in zip(range(len(dv)), dv)) / max(1e-9, den)


def _z(vals):
    mu = sum(vals) / len(vals)
    sd = (sum((x - mu) ** 2 for x in vals) / len(vals)) ** 0.5 or 1.0
    return mu, sd


def platform_regime(games):
    tot = [0.0] * 14
    for g in games:
        dv = g["daily_visits"][:14]
        for j, v in enumerate(dv):
            tot[j] += v
    earlier7, recent7 = sum(tot[:7]), sum(tot[7:])
    ratio = recent7 / max(1e-9, earlier7)
    if ratio > GATE_VIRAL:
        return 0  # viral
    if ratio > GATE_RISING:
        return 1  # rising
    if ratio > 1.07:
        return 2  # flat
    return 3  # quiet


def game_features(g, fav_mu, fav_sd, sess_mu, sess_sd):
    dv = g["daily_visits"]
    nz = [v for v in dv if v > 0]
    med = _median(nz)
    maxd = max(dv)
    my = sum(dv) / len(dv)
    slope = _slope14(dv)
    m3 = sum(dv[-3:]) / 3.0
    pre10 = sum(dv[:10]) / 10.0
    momentum = m3 / max(1, pre10)
    pre6 = sum(dv[-9:-3]) / 6.0
    momold = min(m3 / max(1e-9, pre6), 30.0) if pre6 > 0 else 0.0
    l7 = dv[-7:]
    shape = sum(l7) / 7.0 / max(l7) if max(l7) > 0 else 0.0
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
    fr = g["favorites"] / max(1, g["visits"])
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
        min(days, 60) / 60.0,
        max(-2.0, min(2.0, (fr - fav_mu) / fav_sd)),
        max(-2.0, min(2.0, (g["avg_session_min"] - sess_mu) / sess_sd)),
        1.0 if (zrun >= 4 and lvl >= 99) else 0.0,
        math.log1p(min(lvl, 3000)),
        min(len(nz), 14) / 14.0,
        1.0 - shape,
    ]


WEIGHTS = [
    W_MOMENTUM_LOG, W_MOMENTUM_FLAG, W_MOMENTUM_RAW, W_MOM_BASELINE,
    W_SLOPE_MEAN, W_SLOPE_LEVEL, W_SPIKE_RATIO, W_SPIKE_FLAG,
    W_SPIKE_DECAY, W_DECAY_NEG, W_FRESH, W_DAYS_CAPPED, W_FAV_Z,
    W_SESS_Z, W_ZERO_RUN, W_LEVEL, W_COVERAGE, W_SHAPE,
]


def predict(snapshot):
    games = snapshot["games"]
    regime = platform_regime(games)
    k = K_BY_REGIME[regime]
    if k == 0:
        return []
    elig = [g for g in games if g["visits"] < 25000]
    fav_mu, fav_sd = _z([g["favorites"] / max(1, g["visits"]) for g in games])
    sess_mu, sess_sd = _z([g["avg_session_min"] for g in games])
    scored = []
    for g in elig:
        f = game_features(g, fav_mu, fav_sd, sess_mu, sess_sd)
        score = sum(w * x for w, x in zip(WEIGHTS, f))
        scored.append((-score, str(g["id"])))  # negated for deterministic descending sort
    scored.sort()
    return [gid for _, gid in scored[:k]]


def main():
    with open(sys.argv[1]) as f:
        snapshot = json.load(f)
    out = {"ranked": predict(snapshot)}
    with open(sys.argv[2], "w") as f:
        json.dump(out, f)


if __name__ == "__main__":
    main()
