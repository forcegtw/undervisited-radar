# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A drift-gated breakout forecaster for the make.fun bounty "Undervisited Radar: Rank the Next Roblox Breakout". The program reads one JSON snapshot of Roblox game records, notices whether the week as a whole is heating up, and only then ranks the eligible sub-25k games it expects to cross 100,000 visits within 30 days — quiet weeks return an empty list, viral weeks return a confidence-scaled shortlist.


## Model

**Drift gate.** The forecaster first measures platform-wide drift: total daily visits summed across all games in the second half of the shared 14-day window divided by the first half (+1 smoothing). Weeks below 1.07 are treated as quiet — the model returns no picks at all, since quiet weeks in the practice set rarely produce breakouts and wrong picks cost points.

**Features.** Each eligible game (visits < 25,000) is scored on:
- sustained level — log1p of the median of the last 3 daily counts
- smoothed momentum — mean of the last 3 days vs the prior 6 days, capped at 15x; games with no prior baseline get a floor of 6x
- spike penalty — max(last7) / median(last7); one-day spikes decay
- shape penalty — flatness of the last-7 profile (1 - mean/max)
- staying power — favorites/visits and average session length
- ultra-fresh noise penalty — games released <= 5 days ago are net-negative unless already at a real level

Momentum below 1.4x is disqualifying. Weights were fitted by coordinate ascent on the practice snapshots.

**Pick-count policy.** The number of picks adapts to the measured drift: < 1.05 -> 0 picks, < 1.23 -> 2, < 1.26 -> 5, otherwise up to 10. Quiet weeks stay empty, mid weeks stay conservative, and viral weeks fill the slate.

## Eval results (public practice snapshots, checker bar 0.4)

| Puzzle | Score | Result |
|--------|-------|--------|
| p01 | 0.6131 | pass |
| p02 | 0.6131 | pass |
| p03 | 0.7654 | pass |
| p04 | 0.3392 | fail |
| p05 | 0.3301 | fail |
| p06 | 0.0000 | fail |
| p07 | 0.6281 | pass |
| p08 | 0.8166 | pass |
| p09 | 0.6678 | pass |
| p10 | 1.0000 | pass |
| p11 | 1.0000 | pass |
| p12 | 1.0000 | pass |

Average score: 0.6478 (9/12 tests passed at the 0.4 bar).

## Usage

```
python3 main.py <snapshot.json> <answer.json>
```

Writes `{"ranked": [...up to 10 ids, surest first]}`. Python 3.13, stdlib only, deterministic.
