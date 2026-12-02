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

Pre-registration commit: `31d9d60` (branch `research/ratings-edge-extended`, 2026-12-02, before any new join).

## Amendment 1 (2026-12-02, before outcomes)

**No outcome had been loaded when this was written.** Read so far: the et-v2 `models.json` (outcome fields
stripped there), `lines.json`, `games.parquet`/`teams.parquet`, the Torvik archive, the Odds API spread rows
(`tools/ratings_edge_backtest.py spreads`) and, from the warehouse copy, ESPN opening/closing *lines* only
(`features`; no scores). `outcomes.json` for this study does not exist yet.

### 1. Change: the -1@15:00 book (counts only, no outcomes)
WH quotes very few games at 15:00 in some seasons, so WH-only rules at E could not reach 100 bets a season
(R1 counted 259 / 424 / 41, R5 103 / 445 / 34, R8 29 / 125 / 7). Games in the universe with a quote at E:

| market, season | WH | else DraftKings | else FanDuel | none |
|---|---|---|---|---|
| totals 2022-23 | 1,448 | 344 | 105 | 3,652 |
| totals 2023-24 | 2,685 | 787 | 500 | 1,638 |
| totals 2024-25 | 257 | 1,062 | 1,799 | 2,524 |
| spreads 2022-23 | 1,453 | 353 | 121 | 3,622 |
| spreads 2023-24 | 2,692 | 779 | 517 | 1,622 |
| spreads 2024-25 | 257 | 1,062 | 1,796 | 2,527 |

**New rule for every E-line:** the E book is the first of **WH, DraftKings, FanDuel** that quotes the game at E
(`ratings_edge.E_BOOKS`, `e_book`); line, price and CLV-at-N come from that book. This applies to R1, R5 and their
baselines C0@E and HOME@E. **R8**'s move (E -> T) is measured within the first of those books that quotes at
both E and T; R8 still bets and grades at WH's 21:00 line. **Q4**'s move uses the first of those books quoting at
both ends (E and N; E and T), and the book quoting at E for the ESPN-close target. Everything else is unchanged.
Why these books: US retail books like WH (the owner's book); DraftKings is et-v2 C4's fallback. Chosen from the
coverage table above, with no outcome seen.

### 2. Join and coverage (lines + Torvik only)
| season | universe | + Torvik number | WH total at T | WH spread at T | >= 3 books total at E | ESPN opener |
|---|---|---|---|---|---|---|
| 2021-22 (fit only) | 4,328 | 4,328 | 2,503 | 2,504 | 296 | 0 |
| 2022-23 | 5,549 | 5,427 | 3,940 | 3,953 | 1,769 | 0 |
| 2023-24 | 5,610 | 5,501 | 4,799 | 4,802 | 3,738 | 5,607 |
| 2024-25 | 5,642 | 5,642 | 3,881 | 3,883 | 2,703 | 5,640 |

- **Spread lines:** 28,288 games with a spread at some key; 752 events unmatched (et-v2 totals: 656), 11 duplicate
  events (first kept, as et-v2). WH's spread at 0@09:00 vs ESPN's closing spread (same orientation): mean
  -0.02 / -0.01 / +0.02, mean absolute 0.57 / 0.43 / 0.55, |diff| > 3 in 2.1% / 0.4% / 0.3%: orientation and
  matching are right.
- **ESPN openers** equal the ESPN close in 13.6% (2023-24) and 22.7% (2024-25) of games: some "openers" are
  late captures, which makes R3 even more clearly an upper bound with noise.

### 3. Bet counts (no outcomes; TVc with bias 0, TM with a placeholder home court of 3.0 pts)
| rule | 2022-23 | 2023-24 | 2024-25 |
|---|---|---|---|
| R1 (E book) | 349 | 615 | 658 |
| R2 | 384 | 806 | 703 |
| R3 | (no openers) | 900 | 1,303 |
| R4 | 562 | 799 | 565 |
| R5 (E book) | 166 | 592 | 518 |
| R6 | 289 | 328 | 215 |
| R7 | 268 | 291 | 302 |
| R8 | 50 | 160 | 163 |
| C0@E / C0@shop / C0@open | 307 / 339 / - | 909 / 1,081 / 1,350 | 694 / 709 / 1,384 |
| C0@T / C0@T Nov-Dec | 669 / 355 | 1,069 / 483 | 772 / 281 |
| HOME@E / HOME@T | 1,927 / 3,953 | 3,988 / 4,802 | 3,115 / 3,883 |

R8 will likely have < 100 bets in 2022-23, so it is expected to fail the season test as written; it is kept
(and kept in the Holm family) rather than changed after seeing counts. The real bias and home court are fitted
walk-forward at scoring, so the final counts will differ a little.

### 4. Implementation choices the text leaves open
1. CLV for R3 uses the ESPN close vs the opener; CLV-at-N is not defined for R3 (no book).
2. Spread CLV and Q4's close target use ESPN's latest closing spread (|spread| <= 60), negated into M form.
3. Over/under splits for spreads are home/away; favourite = the side laying points at the bet line.
4. "Win % at the close" is not reported in this study (CLV covers the close).
5. Fit sets for `bias_S` and `hca_S`: universe games of seasons < S from 2021-22 on with a final score
   (`hca` also non-neutral). R4/R5's `<= D-1` sensitivity refits `hca` on that column.
