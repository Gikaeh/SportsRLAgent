# Torvik T-Rank and night-before college totals: scoring T1-T5 at the 21:00 WH line

Written 2026-12-02. Scored exactly as pre-registered (`2026-12-02-torvik-totals-preregistration.md`, commit
`f1ea690`) with its **Amendment 1** (commit `7ea6f96`, written and committed before any outcome was loaded).
Watch-only research. Nothing here changes et-v1, the frozen models or ManualBets.

## Verdict: none pass. Don't buy the KenPom API for totals.
- **No Torvik rule passes.** Each loses in at least 2 of the 3 graded seasons. No pooled win % beats
  break-even: the smallest one-sided p is 0.643 (T4), against a first Holm threshold of 0.05 / 5 = 0.01.
- **Torvik alone (T1)** loses in all 3 seasons: -1.1% / -6.9% / -3.4%, pooled -3.8% on 2,704 bets. That is
  0.7 points better than C0 pooled, but still loses every season.
- **Adding Torvik to the models makes them worse at the bet line.**
  - Torvik as a filter on C0 (T2) loses -6.9% pooled.
  - Torvik as a third model (T3) loses -8.1%.
  - Both are worse than C0's -4.5% on the same seasons.
  - The stacked fit (T4) is -2.0% on 347 bets, with only 44 bets in 2024-25.
  - The Torvik-only stack (T5) never bets: walk-forward, its fitted weight on Torvik is 0.00 / 0.02 / 0.00.
- **The reason (information test):** at 21:00 PT the WH line already contains T-Rank.
  - Torvik's disagreement with the line has a correlation of -0.02 with the result in every season.
  - The partial coefficient on (TVc - L), given DS and MB, is +0.03 / -0.07 / -0.00. Each 95% CI straddles 0.
  - Adding Torvik to the line-plus-models fit leaves out-of-sample MAE unchanged or worse.
  - KenPom's ratings come from the same tempo/efficiency method and are widely followed, so there is no reason
    to expect them to carry information the 21:00 line lacks.

By the pre-registered outcome statement ("None pass"), the recommendation is **don't buy KenPom for totals**.
The information test also gives no model-feature lead: no season's Torvik coefficient has a CI above 0.

## Data and protocol (summary; detail in the pre-registration + Amendment 1)
- **Graded seasons:** 2022-23, 2023-24 and 2024-25, at `williamhill_us` at T = 21:00 PT on D-1.
- **Universe:** the et-v2 universe of 21,129 games with DS, MB and a final, 2021-22 to 2024-25. Of the graded
  seasons' games, WH quotes 12,620 at T, and 12,444 of those have a Torvik number.
- **Torvik number:** the row dated <= D-2, i.e. what had been published by T. TV = the tempo x efficiency matchup
  total. TVc = TV + bias, with the bias walk-forward from earlier seasons' finals: +1.12 / +1.19 / +1.21 pts.
  The raw formula runs about 1.2 pts low.
- **ROI CIs:** day-clustered bootstrap, 10,000 resamples, seed 0. The et-v2 grading code is unchanged.
- **C0 reproduces et-v2 exactly:** 669 / 1,069 / 772 bets, +0.6% / -4.9% / -8.3%.
- **Stack fits** (no intercept, clipped to [0, 1]; fit set = earlier seasons from 2021-22, WH line at T):

  | test season | fit n | T4 b_DS, b_MB, b_TV | T5 b_TV | C5-style b_DS, b_MB (reference) |
  |---|---|---|---|---|
  | 2022-23 | 2,503 | 0.114, 0.106, 0.069 | 0.000 | 0.120, 0.085 |
  | 2023-24 | 6,329 | 0.123, 0.074, 0.051 | 0.023 | 0.137, 0.056 |
  | 2024-25 | 11,066 | 0.120, 0.047, 0.000 | 0.000 | 0.120, 0.047 |

## Pass test
| rule | bets (22-23, 23-24, 24-25) | pooled n | win % (BE 52.4%) | pooled ROI (95% CI) | ROI sign by season | vs C0 pooled (-4.5%) | p (one-sided) | Holm | season test | >= 150/season | PASS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C0 (baseline) | 669, 1,069, 772 | 2,510 | 50.0% | -4.5% (-8.5 to -0.6) | + - - | | 0.987 | | | | |
| T1 Torvik alone | 932, 951, 821 | 2,704 | 50.3% | -3.8% (-7.3 to -0.4) | - - - | better | 0.987 | no | fail | yes | **no** |
| T2 C0 + Torvik agrees | 311, 553, 367 | 1,231 | 48.7% | -6.9% (-12.3 to -1.4) | - - - | worse | 0.992 | no | fail | yes | **no** |
| T3 three-model cell | 244, 428, 265 | 937 | 48.1% | -8.1% (-14.2 to -1.6) | - - - | worse | 0.993 | no | fail | yes | **no** |
| T4 stacked DS+MB+TV | 128, 175, 44 | 347 | 51.3% | -2.0% (-12.5 to +8.3) | - + - | better | 0.643 | no | fail | no | **no** |
| T5 stacked TV only | 0, 0, 0 | 0 | - | no bets | | | 1.000 | no | fail | no | **no** |

T5 has no bets because its fitted Torvik weight is ~0. The script's "beats C0" flag for it is a convention for
an empty rule, not evidence.

## Per season
CLV = mean move toward the pick from L to the ESPN close (pts). "Win % close" = the same side graded at the
close at -110. Δ C0 = the rule's ROI minus C0's ROI in that season.

| rule | season | n | W-L-P | win % at L | win % close | CLV | ROI (95% CI) | Δ C0 |
|---|---|---|---|---|---|---|---|---|
| C0 | 2022-23 | 669 | 349-313-7 | 52.7% | 52.0% | +0.27 | +0.6% (-6.7 to +8.1) | |
| C0 | 2023-24 | 1,069 | 525-530-14 | 49.8% | 48.0% | +0.28 | -4.9% (-10.8 to +1.4) | |
| C0 | 2024-25 | 772 | 365-396-11 | 48.0% | 47.8% | +0.22 | -8.3% (-15.6 to -1.0) | |
| T1 | 2022-23 | 932 | 474-441-17 | 51.8% | 52.0% | +0.15 | -1.1% (-7.8 to +5.5) | -1.7 |
| T1 | 2023-24 | 951 | 459-483-9 | 48.7% | 47.3% | +0.19 | -6.9% (-12.9 to -1.3) | -2.0 |
| T1 | 2024-25 | 821 | 411-402-8 | 50.6% | 50.2% | -0.02 | -3.4% (-8.7 to +1.9) | +4.9 |
| T2 | 2022-23 | 311 | 157-150-4 | 51.1% | 51.1% | +0.24 | -2.3% (-13.1 to +8.9) | -2.9 |
| T2 | 2023-24 | 553 | 264-285-4 | 48.1% | 46.1% | +0.40 | -8.2% (-16.3 to +0.2) | -3.3 |
| T2 | 2024-25 | 367 | 173-190-4 | 47.7% | 47.4% | +0.16 | -8.9% (-19.1 to +1.4) | -0.6 |
| T3 | 2022-23 | 244 | 116-123-5 | 48.5% | 48.4% | +0.27 | -7.2% (-20.0 to +6.1) | -7.8 |
| T3 | 2023-24 | 428 | 206-219-3 | 48.5% | 46.1% | +0.55 | -7.4% (-16.6 to +1.9) | -2.5 |
| T3 | 2024-25 | 265 | 123-138-4 | 47.1% | 46.0% | +0.14 | -9.9% (-21.7 to +2.0) | -1.6 |
| T4 | 2022-23 | 128 | 58-67-3 | 46.4% | 47.2% | +0.41 | -11.2% (-28.5 to +7.6) | -11.8 |
| T4 | 2023-24 | 175 | 97-76-2 | 56.1% | 54.0% | +0.59 | +6.9% (-7.0 to +20.1) | +11.8 |
| T4 | 2024-25 | 44 | 20-23-1 | 46.5% | 43.2% | +0.33 | -11.0% (-38.3 to +16.3) | -2.7 |

**Pooled CLV:** C0 +0.26, T1 +0.11, T2 +0.29, T3 +0.36 and T4 +0.49 pts. CLV to WH at 0@09:00 is
+0.17 / +0.16 / +0.19 / +0.29 / +0.48. All WH prices were present (no -110 fallbacks).

## Information test (secondary)
**Out-of-sample error of the final total.** The C5-style fit uses (DS - L, MB - L); the T4 fit adds TVc - L.

| season | n | MAE: L | MAE: L + C5-style fit | MAE: L + T4 fit | RMSE: L | RMSE: L + C5-style fit | RMSE: L + T4 fit |
|---|---|---|---|---|---|---|---|
| 2022-23 | 3,826 | 12.883 | 12.875 | 12.878 | 16.315 | 16.308 | 16.308 |
| 2023-24 | 4,737 | 13.037 | 13.046 | 13.050 | 16.653 | 16.648 | 16.651 |
| 2024-25 | 3,881 | 12.604 | 12.619 | 12.620 | 16.286 | 16.303 | 16.303 |

**In-season partial OLS of (final - L).** No intercept, day-clustered 95% CI (2,000 resamples):

| season | DS - L | MB - L | TVc - L |
|---|---|---|---|
| 2022-23 | +0.141 (-0.09 to +0.38) | +0.034 (-0.15 to +0.23) | +0.030 (-0.12 to +0.19) |
| 2023-24 | +0.125 (-0.03 to +0.27) | +0.017 (-0.13 to +0.16) | -0.071 (-0.22 to +0.09) |
| 2024-25 | -0.227 (-0.47 to +0.02) | +0.138 (-0.06 to +0.34) | -0.000 (-0.18 to +0.18) |

**Descriptive** (computed after scoring, same data): MAE of the final for each number, then three correlations.

| season | MAE: L | MAE: TVc | MAE: DS | MAE: MB | corr(TVc, L) | corr(TVc - L, final - L) | corr(TVc - L, DS - L) |
|---|---|---|---|---|---|---|---|
| 2022-23 | 12.88 | 13.19 | 13.03 | 13.17 | 0.962 | -0.019 | +0.09 |
| 2023-24 | 13.04 | 13.34 | 13.35 | 13.41 | 0.954 | -0.022 | +0.12 |
| 2024-25 | 12.60 | 12.88 | 12.94 | 13.00 | 0.958 | -0.018 | +0.04 |

- Torvik alone tracks the line closely (r ~0.96) and is about 0.3 pts MAE worse than it.
- Where it disagrees with the line, the line is right slightly more often.
- Its disagreement is nearly uncorrelated with our models' disagreement, so it is not a stand-in for DS/MB.

## Pre-registered secondary checks (not pass/fail)
- **The `<= D-1` join** (the row that includes D-1 evening games, not yet published at T) changes no
  conclusion:

  | rule | pooled ROI | by season | n |
  |---|---|---|---|
  | T1 | -3.7% | -2.4 / -5.3 / -3.4 | |
  | T2 | -4.3% | +2.7 / -6.9 / -6.9 | |
  | T3 | -7.1% | | |
  | T4 | -3.0% | | 329 |
  | T5 | no bets | | |

  The fresher row helps T2 a little, but it still loses in 2 of 3 seasons.
- **Over vs under (pooled ROI):**

  | rule | over | under |
  |---|---|---|
  | C0 | -2.2% (1,688) | -9.3% (822) |
  | T1 | -3.2% (1,927) | -5.3% (777) |
  | T2 | -7.5% (921) | -5.2% (310) |
  | T3 | -8.9% (721) | -5.4% (216) |
  | T4 | +0.3% (261) | -9.1% (86) |
- **Leak check** (games where either team played on D-1 removed): C0 -4.7%, T1 -3.6%, T2 -7.6%, T3 -9.1%,
  T4 -2.8%. No change.
- **Graded at DraftKings at T:**

  | rule | n | pooled ROI | by season |
  |---|---|---|---|
  | C0 | 2,909 | -3.7% | -0.6 / -4.2 / -5.0 |
  | T1 | 3,093 | -5.9% | -2.8 / -8.3 / -6.1 |
  | T2 | 1,435 | -7.1% | |
  | T3 | 1,105 | -9.7% | |

## Caveats
- **Torvik is a proxy for KenPom.** The two are built the same way and correlate highly, but this tests
  T-Rank, not KenPom's exact numbers. A KenPom-specific edge would have to come from what differs between them,
  which this data cannot test.
- **The archive is cbbdata's daily reconstruction.**
  - Its early-season rows lean on preseason projections.
  - It may have been recomputed with a later algorithm, which would favor Torvik, not hurt it.
  - The result is negative even so.
- **Only 3 graded seasons.** 2025-26 (et-v1's tuning season) has no Torvik data.
- **Night-before only.** Ratings could matter more against softer or earlier lines (openers, small books)
  or in other markets (spreads). That is not tested here, and the et-v2 study already dropped spreads.
- The `<= D-2` join is a little staler than what a live KenPom subscriber sees at 21:00 PT, because KenPom
  updates overnight. The `<= D-1` sensitivity bounds that and changes nothing.

- **One fix after the first scoring run:** the first `score` run crashed before printing any rule (T5 had no
  bets, so no bootstrap p). The fix gives an empty rule p = 1 and ROI 0 (no evidence). No rule, threshold or
  fit changed.

## Files and reproduction
- **Code:**
  - `src/deepsports/analysis/torvik_totals.py`: the leak-free lookup, the implied total, T1-T5, the fits and
    the clustered OLS. Tests in `tests/test_torvik_totals.py`.
  - `tools/torvik_totals_backtest.py`: `features` (no outcomes) and `score`.
- **Inputs:** `/Volumes/ExFATStorag/DeepSports/work/et-v2-2026-11-23/scoring/` (`lines.json`, `models.json`,
  `outcomes.json`) and `data/raw/cbbdata/torvik_archive/2022-2025.parquet`.
- **Outputs:** `/Volumes/ExFATStorag/DeepSports/work/torvik-totals-2026-12-02/` (`torvik.json`,
  `results.json`, `score.out`).
- **Commands** (from `DeepSports/`): `uv run python tools/torvik_totals_backtest.py features`, then
  `uv run python tools/torvik_totals_backtest.py score`.
- **Commits:** pre-registration `f1ea690`, Amendment 1 + code `7ea6f96` (before outcomes), and this results
  commit (branch `research/torvik-totals`).
