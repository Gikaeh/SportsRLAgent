# Pre-registration: where could a ratings edge still live? Torvik vs earlier/softer lines, spreads, season phase, line moves

Written 2026-12-02, **before** any Torvik number was joined to a spread, a 15:00 line, an ESPN opener or a
line move, and before any outcome is loaded for this study. Every rule, threshold and pass test below is fixed
now. Changes after this commit go in a dated "Amendment" section at the end (what, why, and whether any outcome
had been seen), never by editing the text above it. Watch-only research: nothing here places, sizes or automates
a bet. et-v1, the frozen models, ManualBets and `logs/**` are not changed.

## The decision this serves
Whether the owner pays for KenPom (~$125/yr API). The first test (`2026-12-02-torvik-totals-preregistration.md`
and `-results.md`) found Torvik T-Rank, the free historical KenPom stand-in, adds nothing to night-before totals
at the 21:00 PT William Hill line. That test was narrow. This one tests the places where a ratings edge is most
plausible and untested: earlier and softer lines (Q1), spreads (Q2), early season (Q3), the direction of the
line move (Q4) and disagreement with our models or agreement with the move (Q5).

## Already seen (outcomes known before this document; not evidence here)
- The first test, all of it: T1 (Torvik edge >= 4 at WH 21:00) -3.8% pooled, losing every season; T2/T3 worse
  than C0; the Torvik-vs-line gap has r = -0.02 with the result; over/under, DraftKings and `<= D-1` splits.
  Implied: C0 bets where Torvik *disagrees* (C0 minus T2) were about -2% pooled.
- et-v2 (`2026-11-23-et-v2-results.md`): the market-momentum rules C4/K2 (line moved toward the models between
  -1@15:00 and 21:00) were the only positive ones (+0.6% / +3.6%, not passing). R8 below borrows that idea for
  Torvik, so it is not a clean ex-ante hypothesis.
- Sides with our own models were dropped in the 2026-11-23 lotto/betting-type study. Torvik has never been
  joined to any spread.
- The Torvik-vs-WH-21:00 totals join (first test) has been run; Torvik vs the -1@15:00 lines, other books,
  ESPN openers and spreads has not.

## Data
- **Torvik:** `data/raw/cbbdata/torvik_archive/<year>.parquet`, team map `config/torvik_teams.csv`, through
  `deepsports.analysis.torvik_totals.TorvikIndex` unchanged (season-scoped map, per-day league averages).
- **Totals lines, model numbers, universe:** the et-v2 phase-2 inputs, unchanged
  (`/Volumes/ExFATStorag/DeepSports/work/et-v2-2026-11-23/scoring/lines.json`, `models.json`,
  `games.parquet`, `teams.parquet`). `lines.json` holds every book's total at all four snapshot keys.
- **Spread lines (new, lines only):** built from the same Odds API historical files
  (`data/raw/oddsapi/historical/basketball_ncaab/totals,spreads/...`) with the et-v2 matching code
  (`et_v2_lines.match_event`, snapshot timestamp check, pre-game events only, same `ALIASES`). Per game x key x
  book: the home team's point and both prices, kept only when the two points are equal and opposite. When the
  vendor's home/away is swapped against ESPN's, the point is flipped to ESPN's home team.
- **ESPN openers (totals):** `odds_snapshots source='opening'`, read from a copy of the warehouse
  (`/Volumes/ExFATStorag/DeepSports/work/ratings-edge-2026-12-02/warehouse_copy.duckdb`). They carry no capture
  time of their own, so **opener results are an upper bound**: we cannot show the opener was bettable at a time
  when the Torvik row we use was published. Openers exist from 2023-24 on, so R3 has 2 graded seasons.
- **Outcomes, loaded only after Amendment 1 is committed:** final total and final home margin, ESPN closing
  total and closing home spread (latest `source='closing'` row; total within 100-220, |spread| <= 60).

## Shared definitions
- **Universe:** the et-v2 universe exactly as in the first test (`tools/torvik_totals_backtest.py:universe`):
  D1 games, both teams listed, season type 2/3, not postponed/canceled, tip >= 21:00 PT on D-1 + 60 min, with a
  DS and an MB number. Same games for every rule.
- **Graded seasons:** 2022-23, 2023-24, 2024-25 (R3: 2023-24 and 2024-25 only). 2021-22 (December on) is
  fit-only. 2025-26 has no Torvik data.
- **Torvik row:** latest row of the season with `date <= D - 2` for every rule (the -1@15:00 and 21:00 bets are
  both on D-1, after the D-2 end-of-day row is published; ESPN openers use the same row, see caveat above).
- **Torvik-implied total TVc** = the first test's TV + bias_S (walk-forward, unchanged).
- **Torvik-implied home margin TM** (KenPom/Torvik standard tempo-free matchup, with home court):
  `poss = tH * tA / t_avg`, `TM0 = poss / 100 * (oH * dA - oA * dH) / o_avg`, `TM = TM0 + hca_S` for a true home
  game and `TM = TM0` when ESPN's `neutral_site` is true. `hca_S` = mean(final margin - TM0) over non-neutral
  universe games of seasons < S (2021-22 on) with a Torvik number (walk-forward; no line needed).
- **Spreads in totals form:** the market's expected home margin is `M = -spread_home`. Betting the home side is
  "over M" and the away side "under M", so the et-v2 grading (`et_v2_score.grade`, `toward`) applies unchanged
  with x = TM, line = M, final = final home margin. Torvik spread edge for home = TM - M, for away = M - TM.
- **Snapshot keys:** E = -1@15:00 PT on D-1 (the earliest pulled), T = -1@21:00 PT on D-1, N = 0@09:00 PT on D.
- **Price:** the grading book's price for that side at that key; missing -> -110. ESPN opener: -110.
- **Grading:** 1 unit, pushes 0 (out of win %), break-even = mean implied probability.
- **Season phase:** Nov-Dec = game day in November or December; Jan-Mar = January on (season types 2 and 3).

## Rules (8; one Holm family)
| id | Q | market | line (key, book) | rule (exact) | baseline it must beat (pooled ROI, same seasons) |
|---|---|---|---|---|---|
| R1 | Q1 | total | E, WH | bet the side with TVc edge >= 4.0 vs WH's line at E | C0 at E, WH |
| R2 | Q1 | total | E, best line | line shopping at E: for each side, the book with the best line for that side among books quoting at E (over: lowest, under: highest; ties: better price, then book key alphabetically). Bet the side whose TVc edge vs its best line is >= 4.0, at that book's line and price. Needs >= 3 books quoting at E. | C0 at the same shopped lines (C0's cell evaluated against each side's best line) |
| R3 | Q1 | total | ESPN opener | TVc edge >= 4.0 vs the ESPN opening total, at -110. **Upper bound** (no capture time). | C0 vs the opener |
| R4 | Q2 | spread | T, WH | bet the side with Torvik spread edge >= 3.0 vs WH's spread at T | home side of every game at the same line |
| R5 | Q2 | spread | E, WH | as R4 vs WH's spread at E | home side of every game at E |
| R6 | Q3 | total | T, WH | the first test's T1 (TVc edge >= 4.0 at WH 21:00) restricted to Nov-Dec games | C0 at T, WH, Nov-Dec |
| R7 | Q5 | total | T, WH | Torvik vs our models: TVc edge >= 4.0 on side X **and** the mean of the DS and MB edges on X <= -2.0 (both models' average on the other side by >= 2); bet X | C0 at T, WH |
| R8 | Q5 | total | T, WH | Torvik agrees with the move: TVc edge >= 2.0 on side X at T **and** WH's line moved >= 1.0 point toward X from E to T (`toward(X, L_E, L_T) >= 1.0`); WH must quote at E and T | C0 at T, WH |

C0 = et-v2's base cell (DS and MB edges > 0 on one side, average >= 4.0), the same code as the first test.
Threshold choices: 4.0 is the first test's totals threshold; 3.0 for spreads scales it by the spread/total
result noise (~11 vs ~16 points, 4 x 11/16 = 2.75, rounded up). R8's 2.0 / 1.0 are lower because the move
condition already selects; R7's 2.0 means the models clearly lean the other way. No other rules count.

## Pass test (each of R1-R8)
1. ROI > 0 at its line in **>= 2 of the 3** graded seasons (R3: both of its 2), with >= 100 bets in every graded
   season;
2. pooled win % > pooled break-even after **Holm** across R1-R8 (family-wise alpha 0.05, one-sided; p = share
   of 10,000 day-clustered resamples, seed 0, with win % <= break-even);
3. pooled ROI above its baseline's pooled ROI (table above) over the same seasons.

**Practical:** >= 150 bets in each graded season. **R3 passing alone** is not actionable (upper bound); it would
call for a timestamped opener test, not a purchase.

## Q4: does the Torvik gap predict the line move? (separate family, 2 hypotheses)
- **M1 (totals) / M2 (spreads):** at WH, y = L_N - L_E (the move from 15:00 D-1 to 09:00 D at the same book),
  x = Torvik's number - L_E (TVc for totals, TM for spreads). OLS with an intercept on universe games with WH
  quotes at E and N and a Torvik number, per graded season and pooled.
- **Pass:** slope > 0 in each of the 3 seasons **and** pooled one-sided day-clustered bootstrap p (share of
  10,000 resamples, seed 0, with slope <= 0) < 0.025 (Bonferroni over M1, M2).
- **Reported:** slope with 95% CI, the share of non-zero moves in Torvik's direction when |x| >= 4 (totals) /
  >= 3 (spreads), the same regression with the ESPN close in place of L_N, and the E -> T move alone.
- **Interpretation:** a passing M with failing R1/R5 means Torvik predicts moves but the move does not pay at
  the closing price structure we can get; it would point to betting earlier than 15:00 D-1 (openers), which needs
  timestamped opener data.

## Reported for every rule (not pass/fail)
n, W-L-P, win %, ROI with 95% day-clustered CI per season and pooled, CLV (move toward the pick from the bet line
to the ESPN close; spreads: to the ESPN closing spread; mean and share > 0), CLV to WH at N (except R3), over vs
under (spreads: home vs away, favourite vs dog), Nov-Dec vs Jan-Mar (Q3 for every rule and for C0 and the first
test's T1), and the leak check without games where either team played on D-1.

**Secondary descriptive (not pass/fail):** R1's rule graded at each of the 10 books at E (n, pooled ROI);
the spread information test (MAE of the final margin for M_T and for TM, and the in-season clustered partial
slope of (margin - M_T) on (TM - M_T)); R4/R5 with the `<= D-1` join.

## What each outcome means (KenPom decision)
- **A practical passer (excluding R3):** a ratings edge exists where tested. Recommend a KenPom trial with a new
  pre-registered forward test using live KenPom numbers at that line/time before any rule is used for picks.
- **Only M1/M2 pass, or only R3 / a non-practical rule:** recommend not buying yet; the next step is a
  timestamped early-line test (openers), which needs data, not KenPom.
- **Nothing passes:** recommend not buying KenPom: the ratings are priced in at every line and market tested.

## Caveats known now
- Torvik is a proxy for KenPom; KenPom-specific differences are not testable with this data.
- The archive is cbbdata's daily reconstruction; early-season rows lean on preseason projections, and later
  algorithm versions would favour Torvik, not hurt it.
- WH coverage at 15:00 may be thinner than at 21:00 (the et-v2 sanity report saw this); Amendment 1 reports it.
- ESPN openers: no capture time, provider varies; upper bound only.
- Spread lines are rebuilt for this study (totals reuse et-v2's); Amendment 1 reports their match rate and their
  agreement with ESPN's closing spread before outcomes.

## Commit record
This document is committed before any new join is run; its hash is recorded in Amendment 1.
