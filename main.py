#!/usr/bin/env python3
"""Undervisited Radar — drift-gated breakout forecaster.

Usage: python3 main.py <snapshot.json> <answer.json>
Writes {"ranked": [...up to 10 ids, surest first]}.

Python 3.13, stdlib only, deterministic.
"""
import json
import math
import statistics
import sys


# ---------------- week kind: platform-wide drift ----------------

def platform_drift(snap):
    """Ratio of total daily visits across all games in the second half of the
    shared history window vs the first half (+1 smoothing). Viral weeks in the
    practice set measured ~1.09-1.70, quiet weeks <= 1.07."""
    games = snap.get("games") or []
    if not games:
        return 1.0
    lens = [len(g.get("daily_visits") or [0]) for g in games]
    length = max(2, min(lens))
    half = length // 2
    if half < 1:
        return 1.0
    tot = [0.0] * length
    for g in games:
        dv = g.get("daily_visits") or []
        for i, v in enumerate(dv[:length]):
            tot[i] += v
    first = sum(tot[:half]) + 1.0
    last = sum(tot[length - half:length]) + 1.0
    return last / first


VIRAL_MIN = 1.07


# ---------------- per-game features ----------------

def features(g):
    dv = g.get("daily_visits") or []
    n = len(dv)
    visits = g.get("visits", 0)
    last3 = dv[-3:] if n >= 3 else dv
    lvl = float(statistics_median(last3)) if last3 else 0.0
    l3a = sum(last3) / len(last3) if last3 else 0.0
    last7 = dv[-7:] if n >= 7 else dv
    med7 = statistics_median(last7) if last7 else 0.0
    spike7 = (max(last7) / med7) if med7 > 0 else 0.0
    m = max(last7) if last7 else 0.0
    shape = (sum(last7) / len(last7) / m) if m > 0 else 0.0
    nz = sum(1 for v in dv if v > 0)
    prev = dv[-9:-3] if n >= 9 else dv[:-3]
    p6a = sum(prev) / len(prev) if prev else 0.0
    if p6a > 0:
        mom = min(l3a / p6a, 15.0)
    elif l3a > 0:
        mom = 6.0  # game appeared inside the recent window
    else:
        mom = 0.0
    return {
        "id": g["id"],
        "lvl": lvl,
        "mom": mom,
        "spike7": spike7,
        "shape": min(shape, 1.0),
        "nz": nz,
        "dsr": g.get("days_since_release", 10**9),
        "favr": g.get("favorites", 0) / max(visits, 1),
        "asm": g.get("avg_session_min", 0.0),
    }


def statistics_median(vals):
    return statistics.median(vals) if vals else 0.0


# ---------------- scoring (weights fitted by coordinate ascent) ----------------

W_LVL = 0.2      # sustained level: log1p(median of last 3 days)
W_MOM = 0.5      # smoothed momentum: last-3 avg vs prior-6 avg (capped 15x)
W_SPIKE = 0.1    # penalty: max(last7)/median(last7) — one-day spikes decay
W_SHAPE = 0.55   # penalty: flatness of last-7 profile (1 - mean/max)
W_FAVR = 0.22    # favorites/visits staying-power signal
W_ASM = 0.1      # session length
W_NEW = -1.0     # ultra-fresh listings are noisy: net penalty unless proven

MOM_GATE = 1.4   # eligibility: smoothed momentum at least this
MOM_CAP = 15.0
MOM_FLOOR_NEW = 6.0  # momentum credited to a game with no prior-6 baseline


def score_game(f):
    s = W_LVL * math.log1p(min(f["lvl"], 3000))
    s += W_MOM * math.log(max(f["mom"], 0.3))
    s -= W_SPIKE * min(f["spike7"], 60)
    s -= W_SHAPE * (1.0 - f["shape"])
    s += W_FAVR * f["favr"] * 10
    s += W_ASM * min(f["asm"], 30) / 30.0
    if f["dsr"] <= 5 and f["nz"] <= 6 and f["lvl"] >= 50:
        s += W_NEW
    return s


# ---------------- adaptive pick count by drift ----------------
# (drift band upper bound, picks): quiet weeks get few picks, viral weeks many.

def picks_for_drift(d):
    if d < 1.05:
        return 0
    if d < 1.23:
        return 2
    if d < 1.26:
        return 5
    return 10


def forecast(snap):
    if platform_drift(snap) < VIRAL_MIN:
        return []
    cands = []
    for g in snap.get("games", []):
        if g.get("visits", 0) >= 25000:
            continue
        dv = g.get("daily_visits") or []
        n = len(dv)
        last3 = dv[-3:] if n >= 3 else dv
        last7 = dv[-7:] if n >= 7 else dv
        med7 = statistics_median(last7) if last7 else 0.0
        l3a = sum(last3) / len(last3) if last3 else 0.0
        prev6 = dv[-9:-3] if n >= 9 else dv[:-3]
        p6a = sum(prev6) / len(prev6) if prev6 else 0.0
        if p6a > 0:
            mom = min(l3a / p6a, MOM_CAP)
        elif l3a > 0:
            mom = MOM_FLOOR_NEW
        else:
            mom = 0.0
        f = {
            "id": str(g["id"]),
            "lvl": float(statistics_median(last3)) if last3 else 0.0,
            "mom": mom,
            "spike7": (max(last7) / med7) if med7 > 0 else 0.0,
            "shape": (sum(last7) / len(last7) / max(last7)) if last7 and max(last7) > 0 else 0.0,
            "nz": sum(1 for v in dv if v > 0),
            "dsr": g.get("days_since_release", 999),
            "favr": g.get("favorites", 0) / max(g.get("visits", 1), 1),
            "asm": g.get("avg_session_min", 0.0),
        }
        if f["mom"] < MOM_GATE:
            continue
        f["_s"] = score_game(f)
        cands.append(f)
    cands.sort(key=lambda f: -f["_s"])
    k = picks_for_drift(platform_drift(snap))
    return [f["id"] for f in cands[:k]]


def statistics_median(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2.0


def main():
    if len(sys.argv) != 3:
        sys.stderr.write("usage: main.py <snapshot.json> <answer.json>\n")
        return 2
    with open(sys.argv[1], "r", encoding="utf-8") as fh:
        snap = json.load(fh)
    ranked = forecast(snap)
    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
