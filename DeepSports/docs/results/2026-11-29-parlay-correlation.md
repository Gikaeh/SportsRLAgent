# Parlays: same-game correlation, SGP fair prices, slate drift, ticket structure (2026-11-29, exploratory)

**Question:** can a parlay itself (not its legs) be +EV for the owner: correlated legs priced as independent,
boosts, or ticket structure? College + NBA, spreads, totals, halves.
**Answer:** no main-line combo carries enough correlation to beat -110 x -110 pricing, and books price SGP
correlation in. What actually moves EV is **profit boosts**: a 25% boost on a fairly priced 2-3 leg ticket of coin
flips is +5-8%, a 50% boost +21-24%. The owner's two example SGPs were both **-EV** as placed (CHI one even with
its 25% boost). One correlation is solid and useful for pricing: **college big favorites (20+) cover together with
the over** (so big dog + over is the wrong side).

Script (re-runs in ~2 min, read-only):
`uv run python /Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/correlation/parlay_correlation.py`
(run from `DeepSports/`). Outputs `results.json`, `summary.txt`, linescore caches in the same folder.

## Data and method
- Warehouse snapshot `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb`: completed regular + postseason
  games with a `source='closing'` spread and total (one row per game). College 29,672 games (2021-22 to 2026-27 so
  far), NBA 6,852. Home margin correlates -0.59 with `spread_home` (sign checked).
- **Halves:** not in the warehouse; taken from ESPN scoreboard caches (`data/raw/espn/*/scoreboard`, period
  linescores), 100% coverage. **No historical 1H lines exist anywhere on the drive** (Odds API pulls are full-game
  totals/spreads only). 1H lines are proxies: 1H total = k_t x FG total, 1H spread = k_s x FG spread, rounded to .5,
  k fitted on prior seasons only (first season on itself): college k_t 0.472, k_s 0.52-0.545; NBA k_t 0.504,
  k_s 0.58-0.62. 2H line = FG line - 1H line. Team totals = (total +- spread)/2, rounded to .5 (no posted TT history).
- Each pair: n, joint P, lift = P(A&B)/(P(A)P(B)), phi, and **q50 = 0.25 + cov** (the joint probability if both legs
  were fair 50/50, which is what matters against a book's prices). 95% CIs by game bootstrap. Discovery seasons
  2021-22 to 2023-24, confirmation 2024-25 to 2026-27. 319 cell tests, Benjamini-Hochberg at q 0.05 (243 pass, almost
  all mechanical pairs). Label: **solid** = BH pass + same sign and p < 0.05 in both halves; **lead** = one half only;
  **noise** otherwise.
- Q2 fair prices: empirical joint distribution of (fav margin - spread, points - total) from games with a similar
  closing spread (+-15% college, +-20% NBA), which handles alt lines. Includes the market's own leg biases in that
  bucket. Pushes count as losses.

## Q1: same-game correlations (q50 = fair joint at 50/50 legs; independent = 0.250)
| Pair | College q50 [CI] | NBA q50 [CI] | Label |
|---|---|---|---|
| Fav covers & over, all | 0.246 [0.243, 0.249] | 0.253 [0.248, 0.259] | noise (≈ independent) |
| ... college spread 20+ (n 2,170) | **0.273** [0.263, 0.284]; disc 0.271, conf 0.275 | NBA 10+: 0.246 | **solid** (college only) |
| ... college spread 3.5-12 | 0.242 / 0.238; disc 0.246/0.243, conf 0.235/0.231 | NBA 3.5-6.5: 0.258 | lead (confirm half only) |
| 1H over & FG over (proxy 1H line) | 0.375 | 0.371 | solid, mechanical |
| 1H fav cover & FG fav cover | 0.363 | 0.356 | solid, mechanical |
| 1H fav leads & fav wins (ML) | joint 0.589 vs 0.491 indep | 0.526 vs 0.430 | solid, mechanical |
| 1H over & 2H over | **0.268**, every season 1.05-1.08 lift | 0.247 (none) | solid (college only) |
| Fav team total over & game over | 0.408 | 0.408 | solid, mechanical |
| Fav covers & fav TT over | 0.346 | 0.352 | solid, mechanical |
| Fav covers & dog TT over | 0.145 | 0.145 | solid, mechanical (negative) |
| 1H over & FG fav cover, college 20+ | 0.272; disc 0.280, conf 0.265 | 0.254 all | solid (same effect as row 2) |

3-leg (lift vs independent, stable in both halves): fav cover + over + 1H over 1.53 (college) / 1.51 (NBA), q50
~0.19 (fair +425); fav cover + fav TT over + over ~2.0 (q50 ~0.25, fair +300); 1H over + 2H over + FG over 2.1.
By total size nothing stable (college 135.5-150 fav&over 0.239 in the confirm half only: lead). NBA has no
non-mechanical correlation that replicates (1H fav cover & FG over p 0.015 pooled, confirm half 0.67: noise).

## Q2: fair SGP prices vs what books offer
Break-even price for a joint probability q with a profit boost b: P = (1/q - 1)/(1 + b).
q 0.25 -> +300 / +240 (25%) / +200 (50%); q 0.27 -> +270 / +216 / +180; q 0.23 -> +335 / +268 / +223.

| Combo (main lines, -110 legs) | Fair joint | Fair price | Two independent -110 legs pay +264 |
|---|---|---|---|
| College fav 20+ & over, or dog 20+ & under | 0.272 [0.247, 0.297] (both halves 0.26-0.28) | **+267** | ≈ break-even unboosted |
| College dog 20+ & over, or fav 20+ & under | 0.207-0.234 | +327 to +383 | needs ≥ +327 |
| College 7.5-12 dog & over | 0.259 (disc 0.250, conf 0.271) | +286 | lead only |
| NBA, any bucket | 0.22-0.28, no stable pattern | +264 to +348 | priced as independent: -EV |
| Fav cover + 1H fav cover + FG over (3 legs) | ~0.18-0.19 | ~+430 | vs +596 independent (books block or shade) |

**Owner's examples** (lines from the warehouse's DK pregame rows; check against the ticket):
- *Stonehill +30.5 & O149.5 at WH ~+275* (Notre Dame closed -27.5 to -29.5, total 149.5): fair joint 0.245-0.263
  (dog + over is negatively correlated in 20+ games, lift 0.90), fair **+280 to +309**. At +275: EV -1% to -8%.
  Break-even with a 25% boost: +224 to +247, so the same ticket with a 25% boost would have been about +17-23%.
- *CHI -5.5 & O231.5, +425 with 25% boost (= +531)*: CHI closed **+2.5** (DK), so -5.5 is an alt line (CHI by 6+).
  Fair joint 0.142 [0.128, 0.156], fair **+606**. At +531: EV **-11%**; unboosted -26%; break-even needs a 50% boost
  (+4%). A +425 price on two main-line legs would have been a huge overlay; on these lines it was not.

**Typical SGP prices (assumption, not measured):** books price SGPs with their own correlation model and roughly
10-25% hold, so a main-line 2-leg SGP usually quotes +220 to +260, below the fair +267 to +300. Under that
assumption **no unboosted SGP is +EV**; a 25% boost makes a ~fair-priced 2-leg SGP (base >= +240 when q≈0.25,
>= +216 for the college 20+ fav & over) +EV, and a 50% boost makes almost any main-line 2-3 leg SGP +EV. The
correlation that matters for picking which legs to boost: for college 20+ spreads take fav & over or dog & under,
never dog & over (that's 0.23 vs 0.27, about 15% of EV).

## Q3: cross-game (slate) correlation
| | College | NBA |
|---|---|---|
| Same-night 2-game both-over lift (per season) | 1.02-1.04 in 5 of 6 seasons (CI often excludes 1) | 1.01-1.04, CIs include 1 |
| Over rate, first 21 days of a season | 48.2 / 48.3 / 51.9 / 50.3 / 50.3 / 49.5% | 37.5 / 47.8 / 54.5 / 51.6 / 55.1 / 43.5% |
| Prior-3-nights over share -> tonight (slope, p) | +0.16 (p 0.002); disc +0.20 (0.002), conf +0.05 (0.54); 2024-25 negative | +0.11 (0.016); disc 0.10 (0.10), conf 0.13 (0.07) |
| "Follow the drift" rule (bet the side of the prior 3 nights) | 50.8% | 50.8% |

- The slate correlation is real but tiny (solid, consistent with the 2026-11-23 ICC ~0.005). A 2-leg cross-game
  all-overs parlay needs lift 1.10 to break even at -110 x -110; it has 1.03. **Not exploitable.**
- Early-season all-overs: no consistent sign in either league (noise). The momentum predictors pass BH in their
  6-test family pooled, but don't replicate in the confirm half for college and win 50.8%, below the 52.4%
  break-even: **noise for betting.**
- Q4 shows what correlation would be needed: an exchangeable rho of 0.1 between legs makes a 4-leg parlay of coin
  flips +35%; the measured cross-game rho (~0.005-0.02) moves a 4-leg ticket only from -17% to -15%/-7%.

## Q4: ticket structure ($1 total, -110 legs, independent, exact)
| p per leg | Singles EV | 2-leg | 3-leg | 4-leg | RR 2s of 4 | P(any cash): singles / RR2-of-4 / 2-leg / 4-leg |
|---|---|---|---|---|---|---|
| 0.50 | -4.5% | -8.9% | -13.0% | -17.0% | -8.9% | 94% / 69% / 25% / 6% |
| 0.524 | 0.0% | +0.1% | +0.1% | +0.2% | +0.1% | 95% / 72% / 27% / 7.5% |
| 0.55 | +5.0% | +10.2% | +15.8% | +21.5% | +10.2% | 96% / 76% / 30% / 9% |
| 0.50, 25% boost | (n/a) | +7.6% | +5.6% | +2.2% | +7.6%* | |
| 0.50, 50% boost | | +24.2% | +24.2% | +21.4% | +24.2%* | |
| 0.524, 25% boost | | +18.2% | +21.5% | +23.3% | +18.2%* | |

\* only if the book applies the boost to every RR ticket; most apply a boost to one straight parlay ticket.
Bankroll growth per bet at the best fixed fraction (Kelly) at p = 0.55: singles 55 bp, RR 2s of 4 50 bp, 2-leg 19 bp,
4-leg 18 bp: **singles grow a bankroll fastest** for the same edge; parlays multiply the edge (EV = (p x 1.909)^n - 1)
but shrink the cash rate as p^n, and round robins are just a bundle of 2-leg parlays (same EV per $, smoother).

**Rule of thumb for the owner**
1. No boost: a parlay is never better than the same legs as singles. With no proven leg edge (p ≈ 0.50) each added
   leg costs ~4.5% more. Parlays are only for entertainment money.
2. With a profit boost: put it on a **2-leg** (or 3-leg) ticket of your best legs, stake at the boost's max. 25% on a
   2-leg of coin flips = +7.6%; on longer tickets the boost's value shrinks relative to the extra vig.
3. Same-game: only boost-worthy if the SGP's base price is at or above the break-even (q 0.25 -> +240 with 25%,
   +200 with 50%). In college 20+ spreads, pair fav with over or dog with under.
4. Round robins add nothing per dollar; they only trade a bigger cash rate for smaller hits.

## Caveats
- 1H/2H lines are proxies (k x full-game line), not posted lines; posted 1H lines also use team pace and 1H tendencies,
  so the mechanical 1H/FG correlations are upper bounds on what an SGP leaves on the table. Team-total lines are
  implied, not posted.
- SGP prices offered by books were not measured (no data); the "typical SGP" numbers are an assumption.
- Example tickets used DK pregame lines from the warehouse, not WH NV's line at bet time.
- Q2 bucket probabilities include each bucket's own leg biases (e.g. college 20+ dogs at +1 alt cover ~53-54%), which
  are a separate question (not tested here).
- Reusable pricing logic (`sgp_fair`, `ticket_dist`) lives in the research script; promoting it to
  `src/deepsports/analysis/` with tests was out of scope (no source edits in this brief).

## Next / data to get
1. **Free:** log SGP quotes the owner sees at WH NV (legs, lines, price, boost) for 20-30 tickets; compare with the
   fair prices above via `sgp_fair` to measure the book's correlation shading. That decides whether any combo is
   ever +EV without a boost.
2. **Odds API, live (owner key):** add `totals_h1`, `spreads_h1`, `team_totals` to the existing live job for NBA only,
   one capture at ~09:00 + one pre-tip. Event-odds endpoint: ~1 credit per market per event per call, so about
   3 x 2 x 8 ≈ 50 credits a night (~1.5K to Dec 23). College would be ~5x that.
3. **Odds API historical (owner key), optional:** NBA 1H totals + spreads for one season sample (500 games) at
   10 credits per market per event ≈ 10K credits; tests whether posted 1H lines differ from the proxy enough to
   change the 1H/FG numbers. Not worth it for college (~116K/season). Verify the per-call cost on the first request.
4. If kept: pre-register "college 20+ spread: P(fav covers & over) > 0.25" forward on 2026-27 (~350 games to
   Mar 15, power ~60%) before using it beyond pricing.
