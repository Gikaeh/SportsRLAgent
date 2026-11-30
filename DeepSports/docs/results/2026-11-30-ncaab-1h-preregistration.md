# Pre-registration: do books already price "college first halves follow the spread"? (2026-11-30)

Written 2026-11-29, **before** any 1H line was pulled or probed. We hold no real first-half lines, so no
outcome at a real 1H line has been seen. Everything below is fixed now. Changes after the pull go in a dated
"Amendment" section at the end (what, why, whether any outcome had been seen). Watch-only research: nothing here
places, sizes or automates a bet. Owner-approved budget: 3,500 credits of the owner's key (2026-11-29).

## Background
`2026-11-29-parlay-markets.md`, lead 3: the actual 1H share of the ESPN closing total is 0.468 at |spread| < 4
and 0.481 at |spread| >= 15 (every season; about 1.9 1H points at a 145 total). Against a derived constant-share
1H line, 1H overs in big-spread games won 53.9% and 1H unders in close games 53.0%. Unknown: whether real books
already set the 1H total from the spread.

## Sample
- Games: 2024-25 college regular season (`season_type = 2`), completed, D1 vs D1 (both teams have an ESPN
  conference id in the markets study's `halves.csv`), both teams' 1H and 2H scores present, a latest ESPN
  `closing` row with spread and total (warehouse snapshot
  `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb`, read-only).
- Strata by ESPN closing |spread|: **close** < 4 (1,842 eligible games), **big** >= 15 (766). Middle games are
  not sampled. (The close is DraftKings at about tip; the 1H line is quoted about an hour earlier, when the
  spread is almost always in the same stratum.)
- Odds API event ids: matched (et-v2 matcher, `analysis/et_v2_lines.match_event`) in the cached 09:00 PT
  game-day `totals,spreads` snapshot, else the 21:00 PT night-before one: 1,840 close and 763 big matched.
- Order: within each stratum the ids are sorted and shuffled with `random.Random("20261130:<stratum>")`, then
  interleaved (`analysis/h1_lines.sample_order`). The ordered list is
  `reports/research/2026-11-30-ncaab-1h/candidates.csv` (built by `build_manifest.py` there, no network).
- Stopping rule: walk each stratum's list in order and fetch until it has **150 games with a `williamhill_us`
  1H total**, or until 3,400 credits are spent in all (100 kept for the probe and slack), whichever comes
  first. Games fetched without a WH 1H line stay in the data (other books) but do not count toward 150.

## Snapshot and books
- One request per game: historical event odds, `markets=totals_h1`, requested at **commence_time - 60 min**
  (the snapshot at or before it), `bookmakers` = the 10 capture books (`williamhill_us` primary; draftkings,
  fanduel, betmgm, betrivers, espnbet, bovada, betonlineag, lowvig, pinnacle as returned). A book's 1H line
  counts only when its over and under points agree, and only if the returned snapshot is pre-tip and at most
  60 min before the request time.
- Tooling: `deepsports odds-api-history event-pull` (files under `data/raw/oddsapi/historical/events/`, own
  ledger). No warehouse writes.
- Probe first: one event (about 10 credits if the market is returned, nothing otherwise). If no 10-book
  `totals_h1` quote comes back for 2024-25 games, stop and report.

## Q1: does the book's 1H/FG ratio rise with |spread|?
- Per game, **ratio = WH 1H total / ESPN closing full-game total** (primary). Secondary: WH 1H / WH full-game
  total in the cached 09:00 PT snapshot; and the median 1H total across the 10 books / ESPN close.
- Statistic: **Δbook = mean ratio (big) - mean ratio (close)**, Welch 95% CI; also the OLS slope of the ratio
  on |closing spread| over both strata.
- Benchmark: **Δactual = 0.013** (0.481 - 0.468, all seasons, markets study); the same gap computed on the
  sampled games is reported too.

## Q2: graded legs at the real 1H line and price
- Bets: **1H over** in every sampled big game, **1H under** in every sampled close game, at the WH 1H line and
  that side's WH price (1 unit; push = 0, out of win %). Actual 1H = both teams' first-half points.
- Report per leg type and pooled: n, win %, ROI with a normal 95% CI, break-even from the mean price; and the
  mean residual (actual 1H - WH line) per stratum. Secondary: the same at DraftKings and at the 10-book median
  line at -110.

## Decision rule (fixed now)
The ~10-12K follow-up pull (data plan item 2: about 1,100 more games across 2024-25 and 2025-26) is justified
only if **all** of these hold:
1. **Books do not already price it:** Δbook (primary) <= 0.0065, i.e. WH captures at most half of Δactual.
2. **Q2 points the right way at real lines:** pooled ROI (big overs + close unders at WH) > 0, and the mean
   residual is higher in big games than in close games (big overs and close unders both helped).
3. **Bettable:** WH quotes a 1H total for at least 60% of the fetched games in each stratum.
Otherwise **stop** the 1H idea (log it as priced or not bettable). If Δbook >= 0.0095 (about three-quarters of
Δactual), the conclusion is "books already price it" regardless of Q2. Q2 alone (n about 300) cannot prove an
edge: its 95% CI is about ±11% ROI, so it is a direction check, not a pass test.

## Amendments
- **2026-11-29, after the pull, before any grading was looked at (coverage counts only):** the stopping rule
  ended on the credit cap, not on 150 WH games: candidates were fetched in `candidates.csv` order, ranks 0-339
  (the first 300 as one batch, then the next 40, 20 per stratum, which is how the cap fell under the interleaved
  order). Every call returned at least one book and cost 10 credits (no free empty calls). Result: 170 fetched
  per stratum, WH 1H totals on 125 big and 145 close games. No rule or threshold changed.
