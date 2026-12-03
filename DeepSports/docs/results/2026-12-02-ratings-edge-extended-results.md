# Where could a ratings edge still live? Torvik vs earlier/softer lines, spreads, season phase, line moves

Written 2026-12-02. Scored exactly as pre-registered (`2026-12-02-ratings-edge-extended-preregistration.md`,
commit `31d9d60`) with its **Amendment 1** (commit `048b08a`, written and committed before any outcome was
loaded). Watch-only research. Nothing here changes et-v1, the frozen models, ManualBets or `logs/**`.

## Verdict: none of the 8 rules pass, and neither move hypothesis passes. Don't buy KenPom.
- **No rule passes.** Every rule loses pooled. The smallest one-sided p is 0.633 (R8), against a first Holm
  threshold of 0.05 / 8 = 0.006. Only R7 and R8 are positive in any season, and each in at most 2.
- **Earlier and softer lines (Q1)** do not unlock Torvik:
  - At the 15:00 line (R1) it is -3.5%.
  - With 10-book line shopping (R2) it is -2.2%.
  - Against ESPN openers (R3, an upper bound) it is -3.9%.
  - At the same 15:00 lines our own models' cell does better than Torvik in every case: C0@E +0.3%, C0 shopped
    +1.3%, C0 vs opener -1.0%.
- **Spreads (Q2)** are worse than totals.
  - Torvik's spread edge loses -5.9% at WH 21:00 (R4) and -6.1% at 15:00 (R5).
  - Torvik's margin MAE is 0.11-0.22 pts worse than the line every season.
  - Its gap to the line has r = +0.03 / -0.02 / +0.00 with the cover margin.
- **Season phase (Q3).** Nov-Dec at the 21:00 line (R6) is -3.4%, no better than the full-season T1 (-3.8%).
- **Line moves (Q4).** Torvik's gap at 15:00 predicts a tiny part of the total's move, and not in 2022-23.
  - A 4-pt gap predicts ~0.2 pts of move (pooled slope +0.047).
  - M1 fails its pre-registered test because the 2022-23 slope is negative.
  - For spreads (M2) there is no signal: the pooled slope is +0.003, p = 0.35.
- **Disagreement (Q5).**
  - Betting Torvik against both our models (R7) is -2.6%.
  - Torvik plus a move toward it (R8) is -1.8% on 392 bets. That is too few bets, and it loses in 2022-23.

By the pre-registered outcome statement ("Nothing passes"), the recommendation is **not to buy KenPom**. With
this and the first test, Torvik-type ratings are priced in:
- at every line time we can test (15:00 D-1, 21:00 D-1, ESPN openers);
- at every book, best line included;
- in both markets (totals and spreads);
- in both halves of the season.

## Data and protocol (summary; detail in the pre-registration + Amendment 1)
- **Seasons and universe.** Graded seasons are 2022-23, 2023-24 and 2024-25; R3 uses only 2023-24 and 2024-25,
  because the openers start then. The universe is the et-v2 / first-test universe (16,801 graded games).
  2021-22 is fit-only.
- **Torvik row and fits.** The Torvik row is dated <= D-2 for every rule. The walk-forward fits are:
  - totals bias: +1.12 / +1.19 / +1.21 pts;
  - home court: 2.86 / 3.25 / 3.28 pts.
- **Spread lines** are rebuilt from the Odds API files with the et-v2 matching. WH at 09:00 vs ESPN's closing
  spread has a mean absolute difference of 0.43-0.57 pts, so orientation and matching are right.
- **The 15:00 book (Amendment 1).** It is WH, else DraftKings, else FanDuel, because WH quotes only 257 games at
  15:00 in 2024-25. The choice was made on counts only, before outcomes.
- **CIs and p.** Day-clustered bootstrap, 10,000 resamples, seed 0. The et-v2 grading and Holm code is unchanged.
  C0 at the 21:00 WH line reproduces exactly: 669 / 1,069 / 772 bets, -4.5% pooled.

## Pass test
BE = break-even at the actual prices. Baselines are the pre-registered ones, on the same seasons and the same
kind of line.

| rule | bets (22-23, 23-24, 24-25) | n | win % (BE) | pooled ROI (95% CI) | ROI by season | baseline ROI | p | Holm | season | >= 150 | PASS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 totals, 15:00 book | 372, 707, 665 | 1,744 | 50.6% (52.4) | -3.5% (-8.0 to +1.0) | -6.0 / -1.7 / -4.0 | C0@E +0.3% | 0.938 | no | fail | yes | **no** |
| R2 totals, 15:00 best line | 407, 862, 712 | 1,981 | 51.1% (52.2) | -2.2% (-6.5 to +2.0) | -3.4 / -1.2 / -2.8 | C0 shopped +1.3% | 0.851 | no | fail | yes | **no** |
| R3 totals vs ESPN opener (upper bound) | -, 959, 1,327 | 2,286 | 50.3% (52.4) | -3.9% (-7.6 to -0.1) | - / -5.6 / -2.7 | C0 vs opener -1.0% | 0.979 | no | fail | yes | **no** |
| R4 spread, WH 21:00 | 586, 774, 532 | 1,892 | 49.2% (52.4) | -5.9% (-10.0 to -2.0) | -3.2 / -10.0 / -3.1 | home every game -4.1% | 0.998 | no | fail | yes | **no** |
| R5 spread, 15:00 book | 175, 572, 497 | 1,244 | 49.2% (52.5) | -6.1% (-11.2 to -0.9) | -9.3 / -9.2 / -1.4 | home every game at E -2.6% | 0.991 | no | fail | yes | **no** |
| R6 totals Nov-Dec, WH 21:00 | 292, 370, 240 | 902 | 50.6% (52.4) | -3.4% (-9.7 to +2.9) | -1.5 / -2.9 / -6.5 | C0 Nov-Dec -7.7% | 0.855 | no | fail | yes | **no** |
| R7 Torvik vs both models | 263, 256, 264 | 783 | 51.0% (52.4) | -2.6% (-8.8 to +3.5) | -1.9 / -11.8 / +5.6 | C0@T -4.5% | 0.803 | no | fail | yes | **no** |
| R8 Torvik + move toward it | 50, 178, 164 | 392 | 51.4% (52.4) | -1.8% (-12.6 to +8.4) | -23.6 / +0.8 / +2.0 | C0@T -4.5% | 0.633 | no | fail (50 bets in 22-23) | no | **no** |

R6, R7 and R8 beat their baselines only because those baselines lose more (C0 at 21:00 is -4.5%, and -7.7% in
Nov-Dec). That is not an edge.

## Per rule: CLV and splits
CLV is the mean move toward the pick from the bet line to the ESPN close, with the share above 0 in brackets.
"09:00" is the CLV to the same book at 0@09:00.

| rule | CLV (share > 0) | CLV 09:00 | over / home | under / away | Nov-Dec | Jan-Mar | no D-1 games |
|---|---|---|---|---|---|---|---|
| R1 | +0.26 (46%) | +0.30 | -1.9% (1,256) | -7.7% (488) | +3.5% (720) | -8.4% (1,024) | -3.6% |
| R2 | +0.61 (53%) | +0.63 | -0.5% (1,416) | -6.4% (565) | +3.7% (796) | -6.2% (1,185) | -2.1% |
| R3 | +0.48 (45%) | n/a | -2.6% (1,631) | -7.2% (655) | +1.3% (868) | -7.1% (1,418) | -4.3% |
| R4 | +0.17 (41%) | +0.06 | -4.0% (754) | -7.2% (1,138) | -1.4% (920) | -10.2% (972) | -5.6% |
| R5 | -0.01 (40%) | -0.04 | -3.7% (462) | -7.5% (782) | -3.3% (694) | -9.6% (550) | -6.3% |
| R6 | +0.35 (50%) | +0.32 | -2.9% (652) | -4.9% (250) | -3.4% (902) | | -3.3% |
| R7 | -0.13 (38%) | -0.03 | +1.1% (529) | -10.4% (254) | +1.9% (178) | -4.0% (605) | -2.1% |
| R8 | +0.45 (52%) | +0.47 | -3.4% (257) | +1.1% (135) | +4.4% (190) | -7.8% (202) | -2.8% |

**Spreads, favourite vs dog:**
- R4: favourites -5.0% (518), dogs -6.3% (1,374).
- R5: favourites -2.3% (334), dogs -7.5% (910).

Torvik mostly backs dogs, and they lose.

**Leak check:** without games where either team played on D-1, every rule is within 1.0 point of its full
result.

## Q3: season phase
- **Nov-Dec beats Jan-Mar in every rule**, but not in a way that survives a check:
  - R6, the pre-registered Nov-Dec test at 21:00, is -3.4%.
  - Post hoc, by season, Nov-Dec at the early lines is:

    | rule | 2022-23 | 2023-24 | 2024-25 |
    |---|---|---|---|
    | R1 | +5.2% (49) | +7.0% (391) | -1.7% (280) |
    | R2 | +6.3% (54) | +6.3% (461) | -1.0% (281) |
    | R3 | | +4.5% (341) | -0.7% (527) |

  - That is one good season (2023-24) and a loss in the latest one, with tiny 2022-23 samples.
- **The first test's T1 at 21:00** splits -3.4% Nov-Dec, -4.0% Jan-Mar.
- **C0 at 21:00** is worse in Nov-Dec (-7.7%) than in Jan-Mar (-1.9%).
- **Reading:** early-season ratings are not an edge at the night-before line. The 2023-24 early-line pattern is
  a hypothesis at most. It would need a new pre-registration and forward data, and it can be tested with free
  Torvik, without KenPom.

## Q4: does Torvik's gap predict the line move?
Model: y = the move at one book (E book, Amendment 1), x = Torvik minus the 15:00 line. OLS with an intercept,
day-clustered CI.

| | 2022-23 | 2023-24 | 2024-25 | pooled (p) | PASS |
|---|---|---|---|---|---|
| **M1 totals, 15:00 -> 09:00 D** (primary) | -0.016 (-0.047 to +0.014) | +0.049 (+0.012 to +0.084) | +0.080 (+0.056 to +0.102) | +0.047 (p < 0.001) | **no** (2022-23 < 0) |
| M1, 15:00 -> ESPN close | -0.004 | +0.040 | +0.044 | +0.031 (p = 0.001) | |
| M1, 15:00 -> 21:00 D-1 | -0.039 | -0.004 | +0.041 | +0.006 (p = 0.16) | |
| **M2 spreads, 15:00 -> 09:00 D** (primary) | -0.012 | -0.026 (-0.046 to -0.005) | +0.040 (+0.009 to +0.072) | +0.003 (p = 0.35) | **no** |
| M2, 15:00 -> ESPN close | -0.015 | -0.017 | +0.057 | +0.014 (p = 0.08) | |

- **Direction when |gap| is large** (>= 4 total points, >= 3 spread points), the share of non-zero 15:00 ->
  09:00 moves that go toward Torvik:
  - totals: 46% / 56% / 63% (pooled 56%, n 1,416);
  - spreads: 55% / 46% / 53% (pooled 50%).
- **Reading:**
  - For totals, the market does drift toward Torvik overnight in the two later seasons.
  - The effect is small: about 5% of the gap, so ~0.2 pts on a 4-pt gap. That is far less than the 4-5% vig.
  - R1/R2's CLV (+0.26 / +0.61) did not turn into wins.
  - For spreads there is no move signal.
  - Ratings do not predict moves strongly enough for an early-betting edge.

## Secondary checks (not pass/fail)
- **R1's rule at each book at 15:00 (pooled ROI, n):**

  | book | pooled ROI (n) |
  |---|---|
  | betonlineag | -3.7% (1,738) |
  | lowvig | -3.2% (1,774) |
  | draftkings | -3.7% (1,175) |
  | fanduel | -1.6% (1,286) |
  | williamhill_us | -2.1% (831) |
  | pinnacle | -2.2% (792) |
  | bovada | -7.1% (503) |
  | betrivers | -5.0% (299) |
  | betmgm | -14.6% (196) |
  | espnbet | +4.9% (226; 2023-24 and 2024-25 only) |

  - No book with a real sample is positive.
  - espnbet's +4.9% is 226 bets over 2 seasons, among 10 books looked at.
- **Spread information test (21:00 WH):**

  | season | MAE of margin, line | MAE of margin, Torvik | partial slope of (margin - M) on (TM - M) |
  |---|---|---|---|
  | 2022-23 | 8.84 | 8.95 | +0.13 (-0.05 to +0.32) |
  | 2023-24 | 8.88 | 9.10 | -0.09 (-0.21 to +0.02) |
  | 2024-25 | 8.86 | 9.03 | +0.01 (-0.16 to +0.20) |

  Every CI straddles 0.
- **R4/R5 with the `<= D-1` join** (refit home court): R4 -6.6% (1,948), R5 -6.6% (1,302). The fresher row does
  not help.

## Exploratory (not pre-registered, not a Torvik finding)
Our own models' et-v1 cell (C0) does better at the earlier lines than at 21:00 WH:

| line | pooled ROI | n | ROI by season | CLV |
|---|---|---|---|---|
| 15:00 book | +0.3% | 1,910 | +3.4 / -0.7 / +0.1 | +0.80 |
| 15:00 best line | +1.3% | 2,129 | +8.1 / +1.1 / -1.7 | +1.09 |
| ESPN opener | -1.0% | | | |
| 21:00 WH (for comparison) | -4.5% | | | |

- At the best line, overs are +5.9% (1,399) and unders -7.6%.
- This repeats et-v2's momentum finding: the models' edge is partly taken by the market before 21:00.
- Getting the line earlier may matter more than any ratings purchase. That would need its own pre-registration
  and timestamped early lines, and it has nothing to do with KenPom.

## Does anything justify buying KenPom?
**No.** Across 13 pre-registered rules in the two tests (T1-T5, R1-R8) and 2 move hypotheses, no ratings rule
passes:
- at any line time, book, market or season phase;
- no ratings rule is even positive pooled;
- Torvik's number is less accurate than the line for both totals and margins.

**What KenPom-specific data would be needed to revisit:** KenPom's own daily archived ratings (AdjO, AdjD,
AdjT as published each morning, with timestamps). Those would test whether KenPom differs from T-Rank where
it matters. Without that history, a subscription can only be forward-tested. A cheaper path is to forward-test
the free Torvik numbers first. If a forward test is ever wanted, the only faint, post-hoc lead is early-season
(Nov-Dec) totals at the 15:00 line, and it can be run with free Torvik data before any purchase.

## Caveats
- **Torvik is a proxy for KenPom.** The archive is cbbdata's daily reconstruction, which leans on preseason
  projections early in the season.
- **The 15:00 lines are one snapshot.** Lines posted earlier (true openers) are tested only as an upper bound
  (R3): ESPN openers have no capture time, and 14-23% equal the close.
- **The 15:00 book mixes WH, DraftKings and FanDuel** (Amendment 1). WH alone at 15:00 covers too few 2024-25
  games.
- **R2 shops 10 books, offshore ones included.** It is an upper bound on what the owner (WH + Circa) can get.
- **Only 3 graded seasons** (2 for openers). 2025-26 has no Torvik data.

## Files and reproduction
- **Code:**
  - `src/deepsports/analysis/ratings_edge.py`: spread rows, Torvik margin, R1-R8 and baselines, the E-book rule,
    the move regression. Tests in `tests/test_ratings_edge.py`.
  - `tools/ratings_edge_backtest.py`: `spreads`, `features` (no outcomes), `outcomes`, `score`. It reuses
    `tools/torvik_totals_backtest.py` (universe, Torvik index, metrics).
- **Inputs:**
  - the et-v2 phase-2 files (`/Volumes/ExFATStorag/DeepSports/work/et-v2-2026-11-23/`);
  - the Odds API historical files;
  - the Torvik archive;
  - a warehouse copy (`/Volumes/ExFATStorag/DeepSports/work/ratings-edge-2026-12-02/warehouse_copy.duckdb`,
    copied 2026-12-02).
- **Outputs:** `/Volumes/ExFATStorag/DeepSports/work/ratings-edge-2026-12-02/` (`spreads.json`, `features.json`,
  `outcomes.json`, `results.json`, `features.out`, `score.out`).
- **Commands** (from `DeepSports/`; the copy must exist first):
  1. `cp /Volumes/ExFATStorag/DeepSports/data/deepsports.duckdb /Volumes/ExFATStorag/DeepSports/work/ratings-edge-2026-12-02/warehouse_copy.duckdb`
  2. `uv run python tools/ratings_edge_backtest.py spreads` (~8 min)
  3. `uv run python tools/ratings_edge_backtest.py features`
  4. `uv run python tools/ratings_edge_backtest.py outcomes`
  5. `uv run python tools/ratings_edge_backtest.py score`
- **Commits:**
  - pre-registration `31d9d60`;
  - Amendment 1 + code `048b08a` (before outcomes);
  - this results commit (branch `research/ratings-edge-extended`).
