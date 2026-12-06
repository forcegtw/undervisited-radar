# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Forecast which low-visit games break out (100k visits within 30 days) from 14-day visit snapshots: classify each game's recent trajectory via a platform-level drift gate, score candidates with a hand-tuned linear model over momentum, spike-shape, freshness, and engagement features, then pick the top games per platform with a count scaled to how crowded the platform's growth regime is.

## Model

- **Drift gate**: each snapshot's games are split by platform regime using the platform's recent7/earlier7 visit ratio: viral (> 1.216), rising (> 1.1182), flat, quiet. The regime sets how many picks that platform gets: 10 / 2 / 7 / 0.
- **Features**: log momentum (last-3 mean vs days 1-10 mean), momentum and spike indicator flags, 14-day slope (normalized by mean and by recent level), spike ratio/decay vs median, freshness (days since release), favorites and session-length z-scores within the snapshot, trailing zero-run detection, log recent level, coverage, and recent-demand shape (1 - mean(last7)/max(last7)).
- **Pick-count policy**: score all eligible games with the linear model, group by platform, and take the top-K per platform where K comes from the regime table above; quiet platforms pick nothing.

## Eval (kit checker, practice packs p01-p12)

| Pack | Score |
|------|-------|
| p01 | 0.6131 |
| p02 | 0.6131 |
| p03 | 0.7654 |
| p04 | 0.5531 |
| p05 | 0.3590 |
| p06 | 0.5102 |
| p07 | 0.6036 |
| p08 | 0.7753 |
| p09 | 0.7656 |
| p10 | 1.0000 |
| p11 | 1.0000 |
| p12 | 1.0000 |

Average: 0.7132 (bar 0.4; 11/12 pass).
