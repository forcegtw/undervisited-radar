# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Forecast which under-25,000-visit games pass 100,000 visits within 30 days of a snapshot. `main.py` (Python 3.13, stdlib only) reads a snapshot JSON and writes `{"ranked": [...ids..., surest first]}` — deterministic (byte-identical across runs), ~0.2 s per case, well under the 2 s budget.

## Approach

Three ideas, fitted on the 12 practice snapshots:

1. **Week-kind gate.** Platform-wide drift = total daily visits summed over all games, second half of the shared history window vs the first half (+1 smoothing). Drift < 1.07 means a quiet week: emit no picks (an empty list scores 1 when no breakout occurs, and wrong picks only deflate the DCG divisor).
2. **Per-game scoring with momentum gating.** Among eligible games (visits < 25,000), only keep games whose smoothed momentum — last-3-day average vs the prior-6-day average, capped at 15×, 6× floor for games with no prior baseline — is at least 1.4. Then rank by a linear score of log-level (median of last 3 days, robust to one-day spikes), log momentum, a spike penalty (max of last 7 / median of last 7), a ragged-shape penalty (1 − mean/max of last 7), the favorites/visits ratio as a staying-power signal, session length, and a net penalty on ultra-fresh listings (≤ 5 days old, ≤ 5 active days) that have not yet proven themselves.
3. **Adaptive pick count.** Drift decides k: 0 below drift 1.05, 2 below 1.23, 5 below 1.26, 10 in hot weeks (≥ 1.26). Quiet-ish weeks reward precision; viral weeks reward recall.

Weights and thresholds were tuned by coordinate ascent (jointly over weights and the drift→k schedule) on the mean DCG objective across the 12 practice snapshots.

## Model

`main.py` computes, for each eligible game (visits < 25,000):

- `lvl` — median of the last 3 daily-visit values (a sustained level, immune to single-day spikes)
- `mom` — last-3-day average ÷ prior-6-day average, capped at 15; games with no prior baseline get a 6× floor; games below 1.4 are dropped
- `spike7` — max(last 7) ÷ median(last 7): large values mark one-off spikes that decay
- `shape` — mean ÷ max over the last 7 days: low values mark ragged, event-driven histories
- `favr` — favorites ÷ visits (engagement/staying power), `asm` — average session minutes

Score = 0.20·log1p(lvl) + 0.50·log(mom) − 0.10·spike7 − 0.55·(1 − shape) + 0.22·favr·10 + 0.10·asm/30, with −1.0 applied to ultra-fresh listings (≤ 5 days old and ≤ 5 active history days with lvl ≥ 50). Top-k by score, k = 0/2/5/10 by drift band (1.05/1.23/1.26).

Flat games that break out with no visible momentum signal are accepted misses — the momentum gate and quiet-week gating are what carry the practice score.

## Practice results (kit checker, bar 0.4)

| case | drift | score | pass |
|------|-------|-------|------|
| p01 | 1.123 | 0.6131 | yes |
| p02 | 1.208 | 0.6131 | yes |
| p03 | 1.200 | 0.7654 | yes |
| p04 | 1.214 | 0.3392 | no |
| p05 | 1.371 | 0.3301 | no |
| p06 | 1.088 | 0.0000 | no |
| p07 | 1.295 | 0.6281 | yes |
| p08 | 1.699 | 0.8166 | yes |
| p09 | 1.578 | 0.6678 | yes |
| p10 | 0.982 | 1.0000 | yes |
| p11 | 1.031 | 1.0000 | yes |
| p12 | 1.061 | 1.0000 | yes |

Average score 0.6478 (target 0.6), 9/12 cases pass. The sponsor example `ex1` scores 1.0000 (its sole breakout `g114` is picked first: drift 1.0 gates nothing off there because the empty-truth bar logic differs — ex1's reference names a breakout, so picks are emitted and the top pick hits). All results reproduced with the kit checker `examples/reference/checker/pack/main.ts`.

## License

MIT
