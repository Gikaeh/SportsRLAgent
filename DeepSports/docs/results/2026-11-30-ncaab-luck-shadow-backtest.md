# Shooting luck in DS's college totals model: walk-forward backtest (2026-11-30)

**Question.** The parlay form study (`2026-11-29-parlay-form.md`) found that recent shooting luck (3P% and FT%
above norm, last 5 games, both teams) is under-corrected by the market before the close, and that both DS and MB
"chase" it (model miss slope about -0.06). Does adding that luck to `ncaab-v1`'s total model improve totals out
of sample, and the et-v1 cell at the bet line? Owner-approved 2026-11-29 as a watch-only shadow if it is not worse
on MAE out of sample in most seasons.

**Answer. Barely, but it is not worse, so the shadow goes ahead.** Adding `luck_tot` lowers total MAE in 4 of 5
full seasons (and the partial 2026-27), by 0.003-0.014 pts; pooled -0.004 (95% CI -0.012 to +0.004). The fitted
effect is stable (the model takes about 0.09-0.10 pts off the total per point of luck, every season), but it
**over-corrects**: the miss-vs-luck slope goes from -0.057 to +0.038, so it overshoots zero by about as much as v1
missed. In the et-v1 cell at the 21:00 William Hill line, ROI goes from -3.7% to -3.2% (n ~3,450 both); the paired
gain (+18 units over 4 seasons, CI -21 to +55) comes almost all from 2023-24. Nothing here is a betting edge.
Built as hidden `ncaab-v1.1luck` + shadow log `et-v1-luck` under the pre-registration
`2026-11-30-ncaab-luck-shadow-preregistration.md`.

## Data and method
- Warehouse copy 2026-11-29 23:13 PT (only `deepsports serve` was running; no writer).
- Luck feature: `src/deepsports/analysis/luck_features.py` (tested). Same definition as the merged
  `shooting_luck.game_total_luck` (F4); the bulk version matched it exactly on 300 random real games (228 with a
  value, 0 mismatches) and the form study's `games_ncaab.json` on 23,794 games (median |diff| 0.000). Per team:
  last 5 games before the game's ESPN date (US/Eastern), completed, non-preseason, both box scores, norms
  season-to-date shrunk to the previous season. Game value = home + away; NaN if either team has < 5 such
  games (the model's mean imputer fills it). Only games already final count: no information from the game day.
- Variants: `luck` = `luck_tot` (one feature); `luck2` = its 3-point and free-throw parts (`luck_3p`,
  `luck_ft`). **Only these 2 were tried.**
- Walk-forward: the altitude study's path (`ncaab_prior.build_arms`, frozen `ncaab_v1` + `ncaab_prior`
  configs), weekly folds from 2021-12-01 to 2026-11-30, each fold trained on every D1 game that tipped before
  the fold (all earlier seasons plus earlier weeks of the current one). That is stricter than "seasons before
  -> next season" in that no test game is ever in its own training set, and closer to live (refit daily).
  Only the total model (players set, Ridge alpha 10, same imputer/scaler) is refit per variant. DS number as
  live: v1 when rt_n >= 5, else the prior arm (`ncaab-v1-early`, unchanged by luck). The baseline reproduces
  the et-v2 DS numbers (median |diff| 0.000 on 26,762 games; p99 2.1, from 2025-26 games et-v2 took from a
  holdout file).
- MAE/RMSE vs the final total on games with an ESPN closing total, CIs day-clustered (2,000 resamples).
- Slope: OLS of (final - prediction) on `luck_tot`, gate games with a luck value, day-clustered SE.
- Cell: et-v2's C0 (`et_v2_score`; both DS and MB edges > 0, average >= 4) at the 21:00 PT D-1
  `williamhill_us` line and price, universe, lines, MB and outcomes exactly as et-v2 phase 2
  (`work/et-v2-2026-11-23/scoring`), with only the DS number swapped. Graded seasons 2022-23 to 2025-26 (no
  WH history for 2021-22 or 2026-27). ROI CIs: day-clustered, 10,000 resamples.
- Work folder: `/Volumes/ExFATStorag/DeepSports/work/luck-shadow-2026-11-30/` (`wf.py`, `preds.json`,
  `evaluate.py`/`.out`, `results.json`, `shift.py`/`.out`, `luckcheck.py`, `dist.py`).

## Total MAE and RMSE (gate games rt_n >= 5, with a closing total)
d MAE = variant minus base (negative = better), 95% CI.

| season | n | close MAE | base MAE / RMSE | luck MAE / RMSE | d MAE luck (CI) | luck2 MAE | d MAE luck2 |
|---|---|---|---|---|---|---|---|
| 2021-22 | 4,318 | 12.84 | 13.096 / 16.726 | 13.090 / 16.726 | -0.006 (-0.030, +0.016) | 13.110 | +0.014 |
| 2022-23 | 4,728 | 12.85 | 12.991 / 16.454 | 12.978 / 16.434 | -0.014 (-0.030, +0.003) | 12.978 | -0.013 |
| 2023-24 | 4,783 | 12.96 | 13.286 / 16.868 | 13.292 / 16.873 | +0.006 (-0.012, +0.025) | 13.293 | +0.007 |
| 2024-25 | 4,814 | 12.61 | 12.965 / 16.618 | 12.962 / 16.604 | -0.003 (-0.021, +0.014) | 12.962 | -0.003 |
| 2025-26 | 4,791 | 13.28 | 13.583 / 17.104 | 13.580 / 17.099 | -0.002 (-0.018, +0.012) | 13.580 | -0.002 |
| 2026-27 (to 11-29) | 414 | 13.10 | 13.926 / 17.741 | 13.904 / 17.708 | -0.022 (-0.087, +0.040) | 13.903 | -0.023 |
| 2021-26 | 23,434 | 12.91 | 13.186 / 16.757 | 13.183 / 16.750 | -0.004 (-0.012, +0.004) | 13.187 | +0.000 |

All games (incl. rt_n < 5, where every variant uses the unchanged prior arm) give the same picture: d MAE
-0.006 / -0.012 / +0.005 / -0.002 / -0.002, pooled -0.003. **Bar (owner): not worse in most seasons. `luck`
passes (4 of 5 full seasons better, 2023-24 +0.006 with a CI spanning 0); `luck2` is not better than `luck`.**
No CI excludes 0; the market's close is still 0.27 pts better than either model.

## Miss-vs-luck slope (does the model still chase luck?)
Slope of (final - prediction) on game luck, day-clustered SE in brackets. 0 = luck fully priced.

| season | n | base | luck | luck2 | ESPN close |
|---|---|---|---|---|---|
| 2021-22 | 4,322 | -0.030 (0.045) | +0.073 (0.046) | +0.078 | -0.092 |
| 2022-23 | 4,728 | -0.106 (0.035) | -0.009 (0.035) | -0.010 | -0.097 |
| 2023-24 | 4,785 | -0.017 (0.040) | +0.083 (0.040) | +0.083 | -0.018 |
| 2024-25 | 4,810 | -0.061 (0.036) | +0.029 (0.036) | +0.029 | -0.036 |
| 2025-26 | 4,804 | -0.062 (0.037) | +0.026 (0.037) | +0.026 | -0.032 |
| 2026-27 (partial) | 409 | -0.323 (0.083) | -0.236 (0.084) | -0.236 | +0.006 |
| 2021-26 | 23,449 | **-0.057 (0.017)** | **+0.038 (0.017)** | +0.039 | -0.053 |

The base slope reproduces the form study's DS number (-0.044 / -0.060). The luck model moves its total by
-0.102 / -0.097 / -0.100 / -0.091 / -0.088 / -0.087 pts per luck point (2021-22 .. 2026-27; sd of the shift
0.6-0.8 pts, max 2-3.7 pts): a stable fit, but about 0.04 more than the marginal slope says it should. Likely
cause: luck is correlated with features already in the model (recent scoring), so the partial coefficient
is not the marginal correction. Over-correction is a known risk to watch live, not a reason to tune: tuning
the coefficient on these seasons would make the live test less independent.

## et-v1 cell (C0) at the 21:00 William Hill line and price

| season | base n | base win % | base ROI (95% CI) | luck n | luck win % | luck ROI (95% CI) | paired units luck - base (CI) | differing bets |
|---|---|---|---|---|---|---|---|---|
| 2022-23 | 669 | 52.7% | +0.6% (-6.7, +8.1) | 662 | 52.2% | -0.3% (-8.0, +7.5) | -6.4 (-25.0, +12.0) | 99 |
| 2023-24 | 1,069 | 49.8% | -4.9% (-10.8, +1.4) | 1,068 | 51.3% | -2.1% (-7.9, +4.2) | +30.6 (+11.3, +50.9) | 137 |
| 2024-25 | 772 | 48.0% | -8.3% (-15.6, -1.0) | 768 | 47.9% | -8.5% (-16.2, -0.4) | -0.8 (-21.8, +18.9) | 104 |
| 2025-26 | 949 | 51.6% | -1.5% (-7.5, +4.4) | 941 | 51.3% | -2.1% (-8.4, +4.0) | -5.4 (-21.8, +11.7) | 90 |
| 2022-26 | 3,459 | 50.4% | -3.7% (-7.0, -0.3) | 3,439 | 50.7% | -3.2% (-6.6, +0.2) | +18.0 (-20.9, +55.5) | 430 |

`luck2`: 3,451 bets, -3.3%, paired +11.8 units. The base cell equals et-v2's C0 in 2022-25 exactly (669 / 1,069 /
772 bets, same ROI); in 2025-26 it has 949 bets (-1.5%) vs C0's 960 (-2.5%) because of the holdout-file DS
difference noted above. Swaps: luck adds 205 bets (55.7% win, +6.2% ROI) and drops 225 (51.1%, -2.4%) over four
seasons; 3 of 4 seasons lose units on the swap, so the gain is one season's.

F4 split of the same cells (luck "disagrees" = an over after luck >= +5.95 or an under after luck <= -4.20):
base disagree 626 bets 49.7% / -5.1%, agree 580 53.3% / +1.7% (the form study's finding, reproduced); the luck
model has fewer disagreeing bets (489, 49.4% / -5.7%) and more agreeing ones (732, 53.7% / +2.5%).

## Caveats
- The MAE gain is ~0.004 pts on a 13-pt MAE; no season's CI excludes 0. "Not worse" is all this shows.
- The feature over-corrects (slope +0.04). The live test reports the slope so this is visible.
- Every cell number is negative ROI at the bet line, with or without luck (et-v2's finding stands).
- The luck effect was discovered on 2021-22 .. 2025-26 (form study), so this backtest is not independent of the
  discovery; the pre-registered live test on 2026-27 is.
- 2 variants tried; picking `luck` (fewer features, the owner's suggestion) needs no multiple-test correction for
  the decision made (build a watch-only shadow).
- Training rows in the backtest include all games through the day before the test week; at the 21:00 D-1 log,
  games on D-1 still in progress are not yet in the luck window. Same for every other feature.

## Next steps
1. Shadow built (branch `research/ncaab-luck-shadow`): `ncaab-v1.1luck` predicted by the scheduled sync after the
   altitude shadow; `et-v1-luck` logged by the 21:00 run; `early-totals grade --luck`. Verdict per the
   pre-registration, games through 2027-03-08.
2. If it passes, an owner decision on a DS college version with the luck feature (possibly with a shrunk
   coefficient, tested then on 2026-27 data not used here).
