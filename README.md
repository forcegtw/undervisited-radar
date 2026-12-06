# Undervisited Radar

Forecast which low-visit games are most likely to break out (reach 100k visits within 30 days) from a 14-day snapshot of platform data. The approach: compute a platform-level "drift" signal (recent-week vs prior-week visit ratio) to pick how many games to flag, then score every eligible game with a hand-tuned linear model over engineered per-game features (momentum, slope, spike decay, launch pattern, engagement z-scores, etc.) and return the top-k ids deterministically.

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## Model

`main.py` filters to games under 25k total visits, then scores each with a tuned linear model (14 weights, tuned on the 12 practice snapshots):

- **Momentum** (log of last-3-day mean vs first-10-day mean, capped) with a bonus gate at momentum >= 1.93
- **Relative OLS slope** over the 14 daily visits, clipped
- **Spike decay penalty** (max day vs median of nonzero days)
- **Sustained-shape penalty** (1 - mean7/max7) and per-game recent7/earlier7 ratio
- **Launch pattern bonus**: >= 4 trailing zero days with level >= ~99
- **Engagement z-scores**: favorites/visits ratio and avg session length
- **Freshness / days-since-release penalties** and nonzero-day fraction, log level of last 3 days

**Pick-count policy**: the platform drift ratio (week-2 total / week-1 total over all games) sets k — 4 picks if drift > 1.15 (viral), 2 if > 1.07 (rising), 0 otherwise (flat/quiet).

## Evaluation

Ran `python3 main.py examples/input/pNN.in /tmp/uv/ans.json` then the reference checker (`main.ts <input> <reference> <answer>`, bar 0.4) on all 12 practice cases:

| Case | Score | Result |
|------|-------|--------|
| p01 | 0.6131 | pass |
| p02 | 0.6131 | pass |
| p03 | 0.7654 | pass |
| p04 | 0.6548 | pass |
| p05 | 0.6367 | pass |
| p06 | 0.2749 | fail |
| p07 | 0.2489 | fail |
| p08 | 0.5638 | pass |
| p09 | 0.4249 | pass |
| p10 | 1.0000 | pass |
| p11 | 1.0000 | pass |
| p12 | 1.0000 | pass |

**Average score: 0.6830** (10/12 above the 0.4 bar).
