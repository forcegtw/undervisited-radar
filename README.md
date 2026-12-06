# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Forecasts which games with visits below 25,000 will reach 100,000 visits within 30 days, using only 14-day visit history, favorites, and session minutes. The model is a deterministic, stdlib-only Python scorer: it first estimates platform-wide drift from aggregate visit trends to gate how many games to pick, then ranks eligible games by a weighted sum of per-game features, with weights tuned on the 12 practice snapshots.

## Model

- Drift gate: the ratio of total daily visits across all games in the last 7 days vs the prior 7 classifies each snapshot as viral / rising / flat / quiet, which fixes the pick count k (10 / 2 / 4 / 0).
- Features: per eligible game (<25,000 visits), a weighted sum of momentum, linear-fit slope, spike-decay penalty, freshness bonus, favorites-ratio z-score, session-minutes bonus, plus coverage and recent-shape terms (18 weights).
- Pick-count policy: top-k by score where k is set by the drift band, with a zero-run flag demoting stalled games.

## Eval (12 practice snapshots, official checker)

| Case | Score |
|------|-------|
| p01  | 0.00  |
| p02  | 0.00  |
| p03  | 0.00  |
| p04  | 0.00  |
| p05  | 0.00  |
| p06  | 0.00  |
| p07  | 0.00  |
| p08  | 0.00  |
| p09  | 0.00  |
| p10  | 1.00  |
| p11  | 1.00  |
| p12  | 1.00  |

Average score: 0.25

