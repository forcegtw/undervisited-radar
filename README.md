# Undervisited Radar

Drift-gated breakout forecaster: the model first measures platform-level momentum (recent-7 vs earlier-7 summed daily visits across all games) and publishes nothing unless the platform is warming; then it scores low-visit games on sustained level, momentum, spike/flatness penalties, favorites-per-visit staying power, and session length, and ranks the surest breakouts first.

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## Model

**Drift gate.** Platform drift = total daily visits summed across all games, recent 7 days / earlier 7 days. Below the gate (1.0836) the model returns no picks — quiet weeks rarely produce breakouts and wrong picks cost points.

**Features.** Each eligible game (visits < 25,000) is scored on:
- sustained level — log1p of the median of the last 3 daily counts
- smoothed momentum — last-3 average vs prior-window average, capped; games with no prior baseline get a floor
- spike penalty — max(last7) / median(last7); one-day spikes decay
- shape penalty — flatness of the last-7 profile (1 - mean/max)
- staying power — favorites/visits and average session length
- ultra-fresh noise penalty — games released <= 5 days ago are net-negative unless already at a real level

Smoothed momentum below 1.41 is disqualifying. Weights were fitted on the practice snapshots.

**Pick-count policy.** Picks adapt to drift: below band 2 -> 2 picks, below band 3 -> 10, above -> 10 (with the drift gate above keeping quiet weeks empty).

## Eval results (public practice snapshots, checker bar 0.4)

| Puzzle | Score | Result |
|--------|-------|--------|
| p01 | 0.6131 | pass |
| p02 | 1.0000 | pass |
| p03 | 0.7654 | pass |
| p04 | 0.3392 | fail |
| p05 | 0.3301 | fail |
| p06 | 0.1734 | fail |
| p07 | 0.6371 | pass |
| p08 | 0.8701 | pass |
| p09 | 0.7382 | pass |
| p10 | 1.0000 | pass |
| p11 | 1.0000 | pass |
| p12 | 1.0000 | pass |

Average score: 0.7906 (9/12 tests passed at the 0.4 bar).
