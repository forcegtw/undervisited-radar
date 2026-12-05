#!/usr/bin/env python3
"""Undervisited Radar - predict which under-25k-visit games pass 100,000 visits
within 30 days of the snapshot.

Usage: python3 main.py <snapshot.json> [<answer.json>]
With one argument, reads the snapshot and writes the answer next to it as
<id>.out (or /output/<id>.out when the input is /input/<id>.in).
Deterministic, Python 3.13 stdlib only.
"""
import json
import math
import os
import sys


def median(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2.0


# ---------------- week kind: platform-wide drift ----------------

def platform_drift(games):
    """Total daily visits across all games, second half of the shared history
    window vs the first half (+1 smoothing). Viral weeks in the practice set
    measured ~1.09-1.70; quiet weeks <= 1.07."""
    if not games:
        return 1.0
    length = max(2, min(len(g.get("daily_visits") or [0]) for g in games))
    half = length // 2
    if half < 1:
        return 1.0
    tot = [0.0] * length
    for g in games:
        for i, v in enumerate((g.get("daily_visits") or [])[:length]):
            tot[i] += v
    return (sum(tot[length - half:]) + 1.0) / (sum(tot[:half]) + 1.0)


VIRAL_MIN = 1.07

# ---------------- scoring (weights fitted by coordinate ascent on the 12
# practice snapshots, mean DCG objective) ----------------

W_LVL = 0.2      # sustained level: log1p(median of last 3 days)
W_MOM = 0.5      # smoothed momentum: last-3 avg vs prior-6 avg (capped 15x)
W_SPIKE = 0.1    # penalty: max(last7)/median(last7) - one-day spikes decay
W_SHAPE = 0.55   # penalty: raggedness of last-7 profile (1 - mean/max)
W_FAVR = 0.22    # favorites/visits staying-power signal
W_ASM = 0.1      # session length
W_NEW = -1.0     # ultra-fresh listings are noisy: net penalty unless proven

MOM_GATE = 1.4   # eligibility: smoothed momentum at least this
MOM_CAP = 15.0
MOM_FLOOR_NEW = 6.0  # momentum credited to a game with no prior-6 baseline


def score_game(lvl, mom, spike7, shape, nz, dsr, favr, asm):
    s = W_LVL * math.log1p(min(lvl, 3000))
    s += W_MOM * math.log(max(mom, 0.3))
    s -= W_SPIKE * min(spike7, 60)
    s -= W_SHAPE * (1.0 - min(shape, 1.0))
    s += W_FAVR * favr * 10
    s += W_ASM * min(asm, 30) / 30.0
    if dsr <= 5 and nz <= 6 and lvl >= 50:
        s += W_NEW
    return s


# ---------------- adaptive pick count by drift ----------------

def picks_for_drift(d):
    if d < 1.05:
        return 0
    if d < 1.23:
        return 2
    if d < 1.26:
        return 5
    return 10


def rank_picks(games):
    d = platform_drift(games)
    if d < VIRAL_MIN:
        return []  # quiet week: no visible breakout signal, stay empty
    cands = []
    for g in games:
        visits = g.get("visits", 0)
        if visits >= 25000:
            continue
        dv = g.get("daily_visits") or []
        n = len(dv)
        last3 = dv[-3:] if n >= 3 else dv
        last7 = dv[-7:] if n >= 7 else dv
        l3a = sum(last3) / len(last3) if last3 else 0.0
        med7 = median(last7)
        prev6 = dv[-9:-3] if n >= 9 else dv[:-3]
        p6a = sum(prev6) / len(prev6) if prev6 else 0.0
        if p6a > 0:
            mom = min(l3a / p6a, MOM_CAP)
        elif l3a > 0:
            mom = MOM_FLOOR_NEW  # game appeared inside the recent window
        else:
            mom = 0.0
        if mom < MOM_GATE:
            continue
        m7 = max(last7) if last7 else 0.0
        score = score_game(
            lvl=float(median(last3)),
            mom=mom,
            spike7=(max(last7) / med7) if med7 > 0 else 0.0,
            shape=(sum(last7) / len(last7) / m7) if last7 and m7 > 0 else 0.0,
            nz=sum(1 for v in dv if v > 0),
            dsr=g.get("days_since_release", 999),
            favr=g.get("favorites", 0) / max(visits, 1),
            asm=g.get("avg_session_min", 0.0),
        )
        cands.append((-score, str(g["id"])))
    cands.sort()
    return [gid for _, gid in cands[:picks_for_drift(d)]]


def resolve_paths(argv):
    if len(argv) >= 3:
        return [(argv[1], argv[2])]
    if len(argv) == 2:
        inp = argv[1]
        d, base = os.path.split(inp)
        stem = base.rsplit(".", 1)[0]
        outd = "/output" if d == "/input" else (d or ".")
        return [(inp, os.path.join(outd, stem + ".out"))]
    ids = sorted(f for f in os.listdir("/input") if f.endswith(".in"))
    return [("/input/" + f, "/output/" + f[:-3] + ".out") for f in ids]


def main():
    for inp, outp in resolve_paths(sys.argv):
        with open(inp, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
        ranked = rank_picks(snap.get("games", []))
        os.makedirs(os.path.dirname(outp) or ".", exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"ranked": ranked}, fh)
            fh.write("\n")


if __name__ == "__main__":
    main()
