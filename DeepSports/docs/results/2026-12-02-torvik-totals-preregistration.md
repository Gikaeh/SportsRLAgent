# Pre-registration: do Barttorvik T-Rank ratings add edge to night-before college totals?

Written 2026-12-02, **before** any Torvik number was joined to a game, line or outcome. Every rule, threshold
and pass test below is fixed now. Changes after this commit go in a dated "Amendment" section at the end (what,
why, and whether any outcome had been seen), never by editing the text above it. Watch-only research: nothing
here places, sizes or automates a bet. et-v1, the frozen models and ManualBets are not changed.

## The decision this serves
Whether the owner pays ~$125/yr for KenPom's API, the only clean source of live tempo/efficiency ratings this
season (cbbdata's Torvik archive stops after 2024-25, `docs/DATA_SOURCES.md`). Torvik T-Rank is the free,
historical stand-in for KenPom: same family of ratings (adjusted offense, defense, tempo). If Torvik adds no
edge at the bet line, KenPom is unlikely to either.

What is already known (outcomes seen before this document, so not tested here): et-v1's cell at the 21:00 WH
line (et-v2's C0) is -3.9% ROI pooled, +0.6% / -4.9% / -8.3% in 2022-23 / 2023-24 / 2024-25
(`2026-11-23-et-v2-results.md`). The Torvik join itself has not been run on any game.

## Data
- **Torvik:** `data/raw/cbbdata/torvik_archive/<year>.parquet` (season end year), one row per team per rating
  day (end-of-day snapshot: a row dated D includes the games of ESPN game day D). Team map
  `config/torvik_teams.csv` (Torvik name -> ESPN `team_id`; renamed programs share an id in non-overlapping
  seasons).
- **Lines, model numbers, games:** reused unchanged from et-v2 phase 2
  (`/Volumes/ExFATStorag/DeepSports/work/et-v2-2026-11-23/scoring/`: `lines.json`, `models.json`,
  `coverage.json`, built before any outcome was loaded there; `games.parquet`, `teams.parquet`).
- **Outcomes and close:** `outcomes.json` from the same run (final total; close = latest `source='closing'`
  total within 100-220 from the warehouse). Loaded only after Amendment 1 below is committed.

## Shared definitions (identical to the et-v2 pre-registration + its Amendment 1 unless stated)
- **Game day D, log time T = 21:00 America/Los_Angeles on D-1**; universe = the et-v2 universe (D1 games, both
  teams listed, season type 2 or 3, not postponed/canceled, tip >= T + 60 min, with both a DS and an MB number).
  All rules are scored on this same universe, so they are compared on the same games.
- **Line L, price P:** `williamhill_us` total and that side's price in the snapshot at T. No WH quote -> no bet.
  Missing price -> -110.
- **Graded seasons:** 2022-23, 2023-24, 2024-25 (WH coverage >= 60% per et-v2 Amendment 1). 2021-22 is not
  graded (coverage < 60%) but its games may be used in fits (as in et-v2 Amendment 1, item 2). 2025-26 has no
  Torvik data and is not used.
- **Torvik row for a game on D (primary): the latest row of that season with `date <= D - 2`.** This is
  stricter than the tip-off rule in `DATA_SOURCES.md` (`<= D - 1`) on purpose: we bet at 21:00 PT on D-1, and the
  D-1 end-of-day row includes D-1 evening games that end after T and is not published by T. The `<= D - 1` join
  is run as a secondary sensitivity only. No row in the current season by D-2 (or a team not in the map) -> no
  Torvik number for the game.
- **Torvik-implied total TV** (KenPom/Torvik standard matchup, no home-court term: the home-court shift on one
  team's offense and the other's is close to equal and opposite, so it nearly cancels in a total):
  with league averages on that rating date `t_avg` = mean `adj_tempo` and `o_avg` = mean `adj_o` over all teams
  in that day's rows, `poss = tH * tA / t_avg` and `TV = poss / 100 * (oH * dA + oA * dH) / o_avg`, where
  t, o, d are `adj_tempo`, `adj_o`, `adj_d`. If the two teams' rows have different dates, each team uses its
  own row and the averages come from the home team's row date.
- **Bias-corrected Torvik total TVc = TV + bias_S**, bias_S = mean(final - TV) over universe games of seasons
  < S that have a TV and a final score (no line needed). For S = 2022-23 that is 2021-22 (December on).
- **Edges:** over `x - L`, under `L - x` for each number x in {DS, MB, TVc}.
- **Grading:** 1 unit at P, pushes 0 and left out of win %; break-even = mean implied probability of P.

## Rules (all inputs known at T)
| id | rule (exact) |
|---|---|
| C0 | Baseline, not a Torvik hypothesis: et-v2's C0 (the et-v1 cell: DS and MB edges > 0 on one side, avg >= 4.0) at L. Reproduced by the same code; must match the et-v2 numbers (669 / 1,069 / 772 bets). |
| T1 | **Torvik alone:** bet the side with TVc edge >= 4.0. |
| T2 | **Torvik confirms the model:** C0 AND TVc edge > 0 on C0's side. No TV -> no bet. |
| T3 | **Torvik as a third model:** DS, MB and TVc edges all > 0 on one side AND their mean >= 4.0. |
| T4 | **Torvik added to the model (stacked):** for test season S, OLS without intercept of (final - L) on (DS - L, MB - L, TVc - L) over universe games of seasons < S with a WH line at T, a TV and a final score; each b clipped to [0, 1]. Bet the side where s = b_DS x DS edge + b_MB x MB edge + b_TV x TVc edge >= 1.5. |
| T5 | **Torvik alone, stacked:** as T4 with TVc - L as the only regressor; bet when b_TV x TVc edge >= 1.5. |

The 1.5 in T4/T5 is et-v2 C5's first-principles threshold (P(win) ~ Phi(s/17), s = 1.5 -> ~53.5%, about one
point above -110 break-even). T4/T5 for 2022-23 are fitted on 2021-22 games only. No other rules count.

## Expected bets per season
Not knowable without the join; Amendment 1 reports counts per rule and season from lines, models and Torvik only
(no outcomes), before outcomes are loaded. Guesses: T2 ~ 0.6-0.8 x C0 (the ratings and the models share
inputs); T3 ~ 0.5-0.7 x C0; T1 similar to C0; T4/T5 small (et-v2's C5, the same construction without Torvik,
had 11-85 bets a season), likely below the practical floor.

## Metrics and pass test
- **Primary:** ROI at P per season and pooled, 95% day-clustered bootstrap CI (clusters = game days, 10,000
  resamples, seed 0), with the et-v2 code (`deepsports.analysis.et_v2_score`).
- **Reported for every rule:** n, W-L-P, win % at L, win % at the close (-110), CLV = move toward the pick from L
  to the close (mean, share > 0), CLV to WH at 0@09:00, break-even, and ROI minus C0's ROI in the same season.
- **PASS** (a Torvik rule T1-T5) requires all of:
  1. ROI > 0 at L in **each** of the 3 graded seasons, with >= 100 bets in each;
  2. pooled win % > pooled break-even after **Holm** across the 5 hypotheses T1-T5 (family-wise alpha 0.05,
     one-sided; p = share of day-clustered resamples with win % <= break-even);
  3. pooled ROI above C0's pooled ROI over the same 3 seasons.
- **Practical:** >= 150 bets in each graded season (the owner bets ~5-15 a night).
- **Information test (secondary, not pass/fail):** per test season S, out-of-sample MAE and RMSE of the final
  total for (a) L, (b) L + the C5-style fit on (DS - L, MB - L) from seasons < S, (c) the same fit with TVc - L
  added (T4's fit); and the in-season partial OLS coefficient on TVc - L given (DS - L, MB - L), with a
  day-clustered 95% CI. This says whether Torvik carries information the line and our models lack, even if no
  rule profits.
- **Secondary (not pass/fail):** the `<= D - 1` join (all rules); over vs under; the leak check without games
  where either team played on D-1; T1-T3 graded at DraftKings at T.

## What each outcome means (KenPom decision)
- **A practical passer among T1-T5:** Torvik-type ratings add edge at the bet line. Recommend buying the KenPom
  API, and write a new pre-registered forward test with live KenPom numbers before any rule is used for picks.
- **A non-practical passer only:** report it; recommend not buying yet (too few bets to justify the cost).
- **None pass:** recommend not buying KenPom for totals. If the information test shows a positive TVc
  coefficient whose CI excludes 0 in all 3 seasons, note it as a model-feature lead for a new pre-registration
  (it does not change the recommendation).

## Caveats known now
- Torvik is a proxy for KenPom; their ratings correlate highly but are not the same numbers.
- The archive is cbbdata's reconstruction of daily T-Rank; early-season rows lean on Torvik's preseason
  projections, and the archive may be recomputed with a later algorithm version than the one live at the time.
- Only 3 graded seasons; 2025-26 (et-v1's tuning season) cannot be tested.
- DS/MB walk-forward numbers can see D-1 evening results (et-v2's leak check found no effect); the Torvik join
  at `<= D - 2` cannot.

## Commit record
This document is committed before the Torvik join is run; its hash is recorded in Amendment 1.

Pre-registration commit: `f1ea690` (branch `research/torvik-totals`, 2026-12-02, before the Torvik join).

## Amendment 1 (2026-12-02, before outcomes)

**No outcome had been loaded when this was written.** Only the et-v2 `models.json` (outcome fields already
stripped there), `lines.json`, the et-v2 `games.parquet`/`teams.parquet` and the Torvik archive had been read
(`tools/torvik_totals_backtest.py features`, which never opens `outcomes.json`). The rules above are unchanged.

### 1. Join and coverage (lines and Torvik only)
| season | universe | WH at T | + Torvik number | TV - L, mean (sd) |
|---|---|---|---|---|
| 2021-22 (Dec on; fit only) | 4,328 | 2,503 | 2,503 (100%) | -0.33 (2.97) |
| 2022-23 | 5,549 | 3,940 | 3,826 (97.1%) | -0.09 (3.43) |
| 2023-24 | 5,610 | 4,799 | 4,737 (98.7%) | -0.40 (3.14) |
| 2024-25 | 5,642 | 3,881 | 3,881 (100%) | -0.58 (3.23) |

Every game without a Torvik number is in the season's first days (114 in Nov 2022, 62 in Nov 2023): no row of
that season by D-2 yet. No mapped team is missing otherwise.

### 2. Bet counts (no outcomes; TVc approximated with bias 0, since bias needs prior finals)
| rule | 2022-23 | 2023-24 | 2024-25 |
|---|---|---|---|
| C0 | 669 | 1,069 | 772 |
| T1 | 873 | 940 | 849 |
| T2 | 282 | 474 | 308 |
| T3 | 204 | 352 | 229 |

C0 matches et-v2 exactly, so the universe and line code are reproduced. T2 keeps only ~40% of C0: Torvik
disagrees in direction with most of the C0 cell. T4/T5 counts depend on fits that need finals; not computed.

### 3. Implementation choices the text leaves open
1. **Team map by season:** a Torvik name maps to its ESPN id only within its `first_season..last_season` row
   (renamed programs share an id in non-overlapping ranges). Unmapped rows still count in the daily league
   averages (they are D1 teams on that rating day).
2. **Fit sets** for T4/T5 (and the C5-style fit in the information test) are universe games of seasons < S from
   2021-22 on with a WH line at T, a Torvik number and a final; their TVc uses the same bias_S as season S.
   Seasons before 2021-22 are not used (no DS/MB numbers there). bias_S uses universe games of seasons < S
   from 2021-22 on with a Torvik number and a final (line not needed).
3. **Information test:** the partial coefficient's CI uses 2,000 day-clustered resamples (seed 0), not 10,000.
   It is fitted within the test season (descriptive, not a forecast); the MAE/RMSE comparison is out of sample.
4. **Secondary `<= D - 1` join:** bias and fits are recomputed with that column, so it is a full rerun of the
   rules with the later Torvik row.
