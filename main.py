#!/usr/bin/env python3
"""Undervisited Radar — predict which under-25k-visit games pass 100,000 visits within 30 days.

Reads a snapshot JSON (path given as argv[1], or /input/<id>.in style paths in the judge
environment) and writes {"ranked": [...]} next to it as <id>.out (or /output/<id>.out).
Deterministic, stdlib only.
"""
import json
import math
import os
import sys

# Fitted on the 12 practice snapshots (coordinate ascent on mean DCG score).
W_A = 0.08    # log1p of last-3-day average
W_M = 0.19    # log momentum (last-3 avg / prior avg)
W_L = 0.45    # fresh launch bonus (released <= 14 days, active)
W_F = 0.66    # super-fresh bonus (<=5 nonzero history days, active)
W_G = 1.79    # steady-grower bonus
W_FAV = 1.06  # favorites/visits ratio (staying power)
GATE = 1.07   # platform-wide drift threshold for a "viral" week
K_QUIET, K_WARM, K_HOT = 3, 7, 9   # picks per drift band
FRESH_L3 = 100     # min 3-day avg for the super-fresh bonus
GM_LO, GM_HI, G_GR, G_L3 = 1.5, 5.0, 1.2, 250  # steady-grower window


def platform_drift(games):
    """Week kind signal: sum of all games' daily visits, last 7 days vs first 7."""
    n = min(len(g["daily_visits"]) for g in games)
    tot = [sum(g["daily_visits"][i] for g in games) for i in range(n)]
    return (sum(tot[-7:]) + 1.0) / (sum(tot[:7]) + 1.0)


def features(g):
    dv = g["daily_visits"]
    l3 = sum(dv[-3:]) / 3.0
    prior = sum(dv[:-3]) / max(1, len(dv) - 3)
    mom = l3 / (prior + 3.0)
    launch = g["days_since_release"] <= 14 and l3 > 0
    fresh = sum(1 for v in dv if v > 0) <= 5 and l3 > 0
    fav = g["favorites"] / max(1, g["visits"])
    return l3, mom, launch, fresh, fav


def game_score(l3, mom, launch, fresh, fav):
    s = W_A * math.log1p(l3) + W_M * math.log(min(mom, 50.0))
    if launch:
        s += W_L
    if fresh and l3 >= FRESH_L3:
        s += W_F
    if (not launch) and GM_LO <= mom <= GM_HI and l3 >= G_L3:
        s += W_G
    s += W_FAV * fav
    return s


def rank_picks(games):
    drift = platform_drift(games)
    if drift < GATE:
        return []  # quiet week: nothing shows a breakout, stay empty
    picks = []
    for g in games:
        if g["visits"] >= 25000:
            continue
        l3, mom, launch, fresh, fav = features(g)
        picks.append((game_score(l3, mom, launch, fresh, fav), str(g["id"])))
    picks.sort(reverse=True)
    k = K_HOT if drift >= 1.25 else (K_WARM if drift >= 1.10 else K_QUIET)
    return [gid for _, gid in picks[:k]]


def resolve_paths(argv):
    if len(argv) >= 2:
        inp = argv[1]
        d, base = os.path.split(inp)
        stem = base.rsplit(".", 1)[0]
        outd = "/output" if d == "/input" else (d or ".")
        return inp, os.path.join(outd, stem + ".out")
    # judge environment: read every /input/<id>.in, write /output/<id>.out
    ids = sorted(f for f in os.listdir("/input") if f.endswith(".in"))
    return [("/input/" + f, "/output/" + f[:-3] + ".out") for f in ids]


def main():
    targets = resolve_paths(sys.argv)
    if isinstance(targets, tuple):
        targets = [targets]
    for inp, outp in targets:
        with open(inp, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
        ranked = rank_picks(snap["games"])
        os.makedirs(os.path.dirname(outp) or ".", exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"ranked": ranked}, fh)
            fh.write("\n")


if __name__ == "__main__":
    main()
