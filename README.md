# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Given a snapshot of games with visits, favorites, session length, age, and recent daily-visit series, rank the games most likely to be undervisited (high favorites/session quality relative to current visit volume) — the goal is to surface games whose engagement suggests they should be getting far more traffic than they currently are.

## Model

`main.py` scores each game (visits < 25,000 eligible) with a linear model over 18
hand-engineered features, then picks the top K.

**Drift gate** — market drift is `sum(last 7 days) / sum(first 7 days)` of
total daily visits across all games. K by regime: drift > 1.2479 → 10 picks;
> 1.1453 → 3; > 1.07 → 2; else 0 (flat/quiet market: stay out).

**Features** — recent momentum (last-3 vs prior-10 mean, log-clamped), a
momentum ≥ 1.5 flag, older momentum baseline, trend slope normalized by mean
and by current level, spike shape (max/median ratio, spike flag, spike decay
since the peak), age terms (new-game flag < 7 days, age/60), breakout detection
(≥ 4 trailing zero days followed by a ≥ 99-visit level), current level
(log1p), non-zero-day coverage, and inverse weekly shape — plus z-scored
favorites-per-visit and avg-session-length vs the snapshot population.

**Pick-count policy** — scoring is a plain dot product; ties broken by id. K
varies only with the drift gate above, so the model picks aggressively in
rising markets and abstains (0 picks) when the market shows no lift, trading
recall for precision where breakouts are rare.

## Evaluation

12 practice snapshots, scored with the kit checker (pass bar 0.4):

| Case | Score |
|------|-------|
| p01  | 0.0   |
| p02  | 0.0   |
| p03  | 0.0   |
| p04  | 0.0   |
| p05  | 0.0   |
| p06  | 0.0   |
| p07  | 0.0   |
| p08  | 0.0   |
| p09  | 0.0   |
| p10  | 1.0   |
| p11  | 1.0   |
| p12  | 1.0   |

Average: 0.25.
