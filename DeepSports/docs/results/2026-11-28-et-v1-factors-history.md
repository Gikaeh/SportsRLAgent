# et-v1 factors in history: what goes with winning and losing (2026-11-28, exploratory)

**Question.** In 4 seasons of history, which factors go with et-v1 night-before college totals bets winning or
losing, so we can tell which patterns in the ~170 live bets are real? Owner's ask: teams, line moves with or
against us, and as many other factors as possible. A parallel study looks at the live log; this one is history only.

**Answer.** Almost nothing is real. No team or conference is consistently good or bad. Overs beat unders in
history, but only because overtime pays overs; in regulation both sides lose about 5%. **The one lead that
holds in all four seasons is a move toward our side between 15:00 and 21:00 on the bet night (known at bet time):
686 bets, 374-301-11, +5.7% ROI, positive in every season.** It is only borderline after correction (BH q 0.093;
nothing passes at q 0.05), and it is the same momentum idea that et-v2's C4/K2 rules failed and that
`2026-11-23-momentum-forward-preregistration.md` already tests on live data. Line moves after the bet predict
results strongly, but they are diagnostics, not filters.

## Data and method
- **Bets:** the et-v2 `C0` set, et-v1's cell (DS and MB both on one side, average edge >= 4) at the 21:00 PT D-1
  `williamhill_us` line and price, 2022-23 to 2025-26, rebuilt from the et-v2 scoring inputs with
  `et_v2_score.pick`. **Reproduced exactly: 3,470 bets (669 / 1,069 / 772 / 960), 1726-1706-38, ROI -3.95%
  (95% CI -7.3 to -0.7)**, the same as `2026-11-23-et-v2-results.md`.
- **Factors** come from the et-v2 line snapshots (10 books at -1@15:00, -1@18:00, -1@21:00, 0@09:00), the ESPN
  scoreboard cache (conference ids, conference-game flag, periods for OT), the warehouse, read-only (neutral site,
  venue elevation, `team_game_context.rest_days`, possessions from `team_game_stats` for games that finished
  before T), and the spread at T from the raw 21:00 snapshot (median of the books). Every factor marked `pre` is
  known at 21:00 on D-1. `POST` factors (moves after the bet, OT) are labeled diagnostics, not filters.
- **Pre-bet move 15:00 to 21:00** is the WH move when WH quoted at 15:00 (1,107 bets), else the median move over
  the books quoting at both times (2,547 of 3,470 bets have one). "with" = the line moved to make our side cost
  more (over: up; under: down).
- **Tests:** each slice against the rest of the C0 bets, difference in win % with a night-clustered bootstrap
  standard error (4,000 resamples, seed 0) and a normal two-sided p. **Benjamini-Hochberg over all 218 pre-bet
  slices** (separately over the 28 POST slices), plus 5 persistence tests. "Survives" = q < 0.10. Season signs
  are ROI by season (2022-23 / 2023-24 / 2024-25 / 2025-26), "n<15" where too thin. Slice cutoffs were fixed
  before looking, except tercile cutoffs (slate size, pace), which come from the bets' own distribution.

## Headline answers
**1. Overs vs unders: overs ahead, but because of overtime, not skill.**

| slice | n | W-L-P | ROI (95% CI) | by season | q |
|---|---|---|---|---|---|
| overs | 2,094 | 1066-1000-28 | -1.5% (-5.9, +3.0) | +5.2 / -5.6 / -3.3 / +1.3 | 0.30 |
| unders | 1,376 | 660-706-10 | -7.7% (-12.3, -2.9) | -7.7 / -3.3 / -17.1 / -5.4 | 0.30 |
| overs, regulation only (POST) | 1,969 | 961-980-28 | -5.4% (-9.9, -0.9) | +2.3 / -10.5 / -6.7 / -2.6 | |
| unders, regulation only (POST) | 1,319 | 651-658-10 | -5.0% (-9.7, -0.2) | -3.7 / -1.0 / -15.8 / -2.3 | |
| overs in OT games (POST) | 125 | 105-20 | +60.4% | | |
| unders in OT games (POST) | 57 | 9-48 | -69.9% | | |

Unders lose in all 4 seasons; overs beat unders in 3 of 4 (not 2023-24). The gap isn't significant (q 0.30).
OT games are 6.0% of our overs and 4.1% of our unders, and OT nearly always sends a game over. Without OT the
two sides are the same. The live 42-37-1 vs 31-37 split fits that: a small structural tilt plus noise, and the
live analyst sees it already reversing.

**2. Line movement.** Before the bet (usable):

| move 15:00 to 21:00 (pre) | n | W-L-P | ROI (95% CI) | by season | p | q |
|---|---|---|---|---|---|---|
| with us | 686 | 374-301-11 | **+5.7%** (-1.7, +12.4) | +11.2 / +2.0 / +4.6 / +8.2 | 0.0025 | 0.093 |
| with, 0.5 pt | 294 | 168-119-7 | +11.4% (+1.0, +21.3) | +14.2 / -2.1 / +16.1 / +18.4 | 0.0025 | 0.093 |
| with, >= 1 pt | 392 | 206-182-4 | +1.3% (-8.2, +10.5) | +7.4 / +4.6 / -6.5 / +2.4 | 0.23 | 0.53 |
| none | 956 | 474-472-10 | -4.3% (-10.9, +2.0) | +2.5 / -1.4 / -15.0 / +0.6 | 0.90 | 0.98 |
| against us | 905 | 424-474-7 | **-9.8%** (-15.6, -4.2) | -5.6 / -10.6 / -13.9 / -8.2 | 0.022 | 0.22 |
| against, >= 1 pt | 651 | 305-340-6 | -9.6% (-16.5, -2.8) | all four negative | 0.078 | 0.35 |
| DK only: with | 396 | 224-167-5 | +9.2% (-0.1, +18.6) | +24.8 / +2.4 / +19.4 / +8.2 | 0.0037 | 0.10 |
| DK only: against | 571 | 262-306-3 | -11.8% (-18.9, -4.7) | -21.3 / -11.0 / -7.6 / -11.0 | 0.017 | 0.22 |
| with, Jan onward | 424 | 241-177-6 | +9.9% (+1.1, +18.6) | +16.5 / +0.5 / +14.0 / +10.4 | 0.0008 | 0.090 |
| with, Nov-Dec | 262 | 133-124-5 | -1.2% | -/+/-/+ | 0.63 | 0.89 |
| overs with / unders with | 410 / 276 | | +6.7% / +4.1% | ++++ / +--+ | | |

The live "against = 22-37-1" pattern has the same sign in history: against loses in every season, at WH/median
and at DK alone. "Skip when against" filters (pre):

| filter | n | ROI (95% CI) | nights | bets/night | by season |
|---|---|---|---|---|---|
| C0 (et-v1 at 21:00 WH) | 3,470 | -3.9% (-7.3, -0.7) | 513 | 6.8 | +0.6 / -4.9 / -8.3 / -2.5 |
| skip against (keep bets with no 15:00 line) | 2,565 | -1.9% (-5.8, +2.0) | 502 | 5.1 | +1.5 / -2.8 / -6.8 / +0.9 |
| skip against, need a 15:00 line | 1,642 | -0.2% (-5.0, +4.6) | 448 | 3.7 | +5.8 / -0.1 / -7.0 / +4.3 |
| skip against, DK only | 2,899 | -2.4% (-6.1, +1.3) | 501 | 5.8 | +3.1 / -3.2 / -8.4 / -0.2 |
| only "with" (> 0) | 686 | +5.7% (-1.7, +12.4) | 309 | 2.2 | +11.2 / +2.0 / +4.6 / +8.2 |

Skipping "against" stops the bleeding but doesn't make money; only strict "with" is positive (C4 in et-v2 was
">= 0" and got +0.6%). After the bet (POST, diagnostics): 21:00 to close with us +3.2% (n 1,777), against -14.0%
(n 1,192, negative in all 4 seasons); 21:00 to 09:00 WH with +1.7%, against -11.9%. The market follows our
right picks, but at 21:00 we can't tell which ones those will be.

**3. Teams and conferences: no persistent skill.** Team win rates across 2022-24 vs 2024-26 correlate at
r = +0.04 (92 teams with >= 10 bets in each half, permutation p 0.37); odd vs even seasons r = +0.07 (p 0.25);
team x side r = +0.17 (p 0.11); conferences r = -0.10 (p 0.69). Beta-binomial shrinkage finds no excess spread
across teams (prior strength infinite: every team shrinks to the 50.3% mean). Alabama (77 bets, 26-51, q 0.093)
is the one team flagged; with no persistence anywhere it is noise.

## Every pre-bet slice with q < 0.25 (sorted by p; full table of 218 + 28 in `f2_slices.out`)
| factor | level | n | W-L-P | ROI (95% CI) | by season | p | q | label |
|---|---|---|---|---|---|---|---|---|
| side x conf game | under, non-conference | 628 | 275-348-5 | -15.6% (-22.8, -8.6) | -10.3 / -17.9 / -26.3 / -12.3 | 0.0007 | 0.090 | survives (borderline) |
| move 15-21 x phase | with, Jan+ | 424 | 241-177-6 | +9.9% (+1.1, +18.6) | +16.5 / +0.5 / +14.0 / +10.4 | 0.0008 | 0.090 | survives (borderline) |
| side x month | under, December | 184 | 73-111 | -24.2% (-37.0, -11.7) | -18.0 / -10.2 / -43.9 / -27.4 | 0.0016 | 0.093 | survives (borderline); seen 2026-11-23 |
| team | Alabama | 77 | 26-51 | -35.6% | n<15 / -54.5 / -44.5 / -22.2 | 0.0021 | 0.093 | noise (no team persistence) |
| move 15-21 size | with 0.5 | 294 | 168-119-7 | +11.4% (+1.0, +21.3) | +14.2 / -2.1 / +16.1 / +18.4 | 0.0025 | 0.093 | survives (borderline) |
| move 15-21 | with | 686 | 374-301-11 | +5.7% (-1.7, +12.4) | +11.2 / +2.0 / +4.6 / +8.2 | 0.0025 | 0.093 | survives (borderline) |
| book range at T | 2+ pts | 349 | 151-197-1 | -17.1% (-26.2, -7.8) | -20.5 / -20.6 / -0.1 / -18.4 | 0.0033 | 0.10 | noise (just misses) |
| move 15-21 DK | with | 396 | 224-167-5 | +9.2% | +24.8 / +2.4 / +19.4 / +8.2 | 0.0037 | 0.10 | noise (just misses) |
| side x pace | over, slow pace | 829 | 441-373-15 | +3.4% (-3.0, +10.0) | +5.8 / +0.5 / +3.9 / +4.6 | 0.0075 | 0.18 | noise |
| conference game | OVC | 47 | 32-15 | +30.0% | thin | 0.012 | 0.21 | noise |
| tier matchup | high-mid vs power | 136 | 54-80-2 | -22.7% | all four negative | 0.012 | 0.21 | noise |
| side x spread | under, spread 15+ | 230 | 97-132-1 | -19.1% | -34.2 / +1.8 / -35.5 / -17.7 | 0.012 | 0.21 | noise |
| conference game? | non-conference | 1,480 | 700-763-17 | -8.6% (-13.4, -3.5) | all four negative | 0.017 | 0.22 | noise |
| WH vs consensus | WH line worse for us | 413 | 181-223-9 | -14.2% (-23.1, -4.7) | all four negative | 0.024 | 0.22 | noise |

The "survives" rows are q 0.090-0.093 in a family of correlated slices (the move rows overlap each other), and
none passes q 0.05. Treat them as leads, not findings. No slice is profitable after correction (smallest profit
q = 1.0).

**Nothing:** total-line size (incl. side x line), edge size (4-5 is the *best* bucket, -0.9%), which model has the
bigger edge, DS-MB gap, 18:00 to 21:00 move, books quoting, neutral site (-10.1%, q 0.51), altitude, games played,
postseason, day of week, weekend, slate size, et-v1 bets that night, rest days, rest gap, tip time, price,
half-point lines, a team playing on D-1, and the 28 conference and 8 team slices other than those above.

## Caveats
- 4 seasons, 513 nights; bets within a night share news and market moves, hence the night-clustered errors.
- The move filter needs a 15:00 line: WH quoted at 15:00 on only 1,107 bets (6-60% by season; any book 41-84%), so most
  moves are the median of other books. Live, the 15:00 WH line exists for every bet.
- Several leads were already seen before this study (unders in December and unders overall on 2026-11-23,
  momentum in et-v2), so this is not new evidence for them. The move result is the et-v2 C4/K2 idea re-cut;
  et-v2 pre-registered C4 (">= 0") and it failed.
- Conference tiers use ESPN's conference per game (realignment handled); "high-mid" = A-10, American, Mountain
  West, WCC, MVC is a judgment call.

## Worth pre-registering (forward data only)
1. **Strict momentum filter:** et-v1 at the bet line, only when the 15:00 to bet-time move is > 0 toward the pick
   (about 2 bets a night). The live momentum test (`2026-11-23-momentum-forward-preregistration.md`) already
   covers ">= 0" and its variants; add "> 0" and "skip against" as amendments **before** its verdict, if the owner
   wants. Expected effect from history: +5% ROI, wide CI.
2. **Skip unders in non-conference games** (-15.6%, all 4 seasons). Low prior; it overlaps the December-unders
   cell (non-conference season).
3. Not worth it: teams, conferences, overs-only (OT-driven), edge-size tiers, pace, spread size.

## Files
- Module: `src/deepsports/analysis/factor_slices.py` (BH, clustered slice tests, empirical Bayes shrink,
  split-half persistence), tests in `tests/test_factor_slices.py`.
- Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-28-factors/history/`:
  `run.sh` (runs both steps), `f1_build.py` -> `bets.json` (C0 rebuild + check + factors), `f2_slices.py` ->
  `results.json`, `f2_slices.out` (every slice). Inputs, all read-only: `work/et-v2-2026-11-23/scoring/*.json`,
  the ESPN scoreboard cache, the Odds API historical 21:00 snapshots and the warehouse.
