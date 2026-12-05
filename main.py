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


# ---------------- platform drift ----------------

def platform_drift(games):
    """recent7 / earlier7 ratio of the summed daily_visits across all games."""
    tot = [0.0] * 14
    for g in games:
        for i, v in enumerate((g.get("daily_visits") or [])[:14]):
            tot[i] += v
    return sum(tot[7:]) / max(1e-9, sum(tot[:7]))


def picks_for_drift(d, p):
    """Pick count by drift band (tuned on the 12 practice snapshots)."""
    if d < p["band2"]:
        return p["k2"]
    if d < p["band3"]:
        return p["k3"]
    return p["k4"]


P = {
    "viral_min": 1.0836,   # drift gate: below this, publish nothing
    "mom_cap": 37.5,       # momentum cap (new-game spikes are noisy)
    "mom_floor": 4.2,      # momentum credited to a game with no prior window
    "lvl_cap": 5312.0,
    "mom_gate": 1.41,      # eligibility: smoothed momentum at least this
    "w_lvl": 0.374,        # sustained level: log1p(median of last 3 days)
    "w_mom": 0.938,        # momentum: last-3 avg vs prior-window avg
    "w_spike": 0.162,      # penalty: max(last7)/median(last7) — spikes decay
    "w_shape": 0.490,      # penalty: flatness of last-7 profile (1 - mean/max)
    "w_favr": 0.436,       # favorites/visits staying-power signal
    "w_asm": 0.180,        # session length
    "w_new": -1.487,       # ultra-fresh listings are noisy unless proven
    "band2": 1.2375,
    "band3": 1.3630,
    "k2": 2,
    "k3": 10,
    "k4": 10,
}


def forecast(snap):
    games = snap.get("games") or []
    d = platform_drift(games)
    if d < P["viral_min"]:
        return []
    cands = []
    for g in games:
        if g.get("visits", 0) >= 25000:
            continue
        dv = g.get("daily_visits") or []
        n = len(dv)
        last3 = dv[-3:] if n >= 3 else dv
        last7 = dv[-7:] if n >= 7 else dv
        med7 = statistics.median(last7) if last7 else 0.0
        lvl = float(statistics.median(last3)) if last3 else 0.0
        l3a = sum(last3) / len(last3) if last3 else 0.0
        prev = dv[-9:-3] if n >= 9 else dv[:-3]
        pva = sum(prev) / len(prev) if prev else 0.0
        if pva > 0:
            mom = min(l3a / pva, P["mom_cap"])
        elif l3a > 0:
            mom = P["mom_floor"]  # game appeared inside the recent window
        else:
            mom = 0.0
        if mom < P["mom_gate"]:
            continue
        m7 = max(last7) if last7 else 0
        shape = (sum(last7) / len(last7) / m7) if m7 > 0 else 0.0
        spike7 = (max(last7) / med7) if med7 > 0 else 0.0
        nz = sum(1 for v in dv if v > 0)
        s = P["w_lvl"] * math.log1p(min(lvl, P["lvl_cap"]))
        s += P["w_mom"] * math.log(max(mom, 0.3))
        s -= P["w_spike"] * min(spike7, 60)
        s -= P["w_shape"] * (1.0 - shape)
        s += P["w_favr"] * (g.get("favorites", 0) / max(g.get("visits", 1), 1)) * 10
        s += P["w_asm"] * min(g.get("avg_session_min", 0.0), 30) / 30.0
        if g.get("days_since_release", 999) <= 5 and nz <= 6 and lvl >= 50:
            s += P["w_new"]
        cands.append((s, str(g["id"])))
    cands.sort(reverse=True)
    k = picks_for_drift(d, P)
    return [gid for _, gid in cands[:k]]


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
