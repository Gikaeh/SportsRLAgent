# Parlay legs from soft lines: William Hill and Circa against Pinnacle and consensus (2026-11-29, exploratory)

**Question.** Is there a per-leg edge to put into parlays from betting William Hill NV (`williamhill_us`) or
Circa when their number differs from the sharp market (Pinnacle, or the median of the other books) at
the owner's bet times? How often does that happen, can it be predicted, and what ticket shape fits?
This is one of three parallel parlay studies; correlated legs are covered by another one.

**Answer.** No. In 5 college seasons and 3 NBA seasons, **a WH number that is 0.5 to 2 points better than
Pinnacle's, or than the consensus, wins at the usual coin-flip rate and loses about the vig**. Of 255
history tests, none survives Benjamini-Hochberg (smallest q = 1.00). In college, **WH is not the stale book.
Pinnacle is the outlier**: when the two differ by 1 point or more at 21:00, the ESPN close ends up nearer WH
(38-40% of games nearer Pinnacle, 7-14% tied, the rest nearer WH), and overnight Pinnacle moves toward WH
more often than WH moves toward Pinnacle (54-60% vs 47-48%). No leg type is +EV at WH. Circa has 5 graded
days: college totals with Circa 1 point or more better than Pinnacle went 10-4, which is noise at that size.
**Singles beat parlays** at any edge this data could plausibly hold.

## Data and method
- **Lines:** The Odds API snapshots, 10 books including Pinnacle and `williamhill_us`. College totals and
  spreads at -1@15:00, -1@18:00, -1@21:00 and 0@09:00 PT, 2021-22 to 2025-26. -1@15:00 exists only for
  some seasons (277 days). NBA has totals only, at -1@21:00, 0@09:00 and 0@15:00, 2023-24 to 2025-26.
  Live 30-minute captures since 2026-11-23 cover college and NBA totals and spreads. Circa and WH (Caesars
  feed) come from OddsPapi `books/` (daily grab at about 14:04 or 08:06 PT, 2026-11-15 to 11-28).
  Screenshot lines are under `circa/lines`, `williamhill/lines`. Games, scores and the ESPN close come from
  the warehouse snapshot `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb`, opened read-only.
  Matching uses `et_v2_lines.match_event` for college and exact names for NBA, the same as et-v2 and nt-v1.
- **Rules** (inputs known at the bet time; graded at WH's line and price):
  - `gap/pin/t`: bet the side where WH is at least t points better than Pinnacle.
  - `gap/cons/t`: the same against the median of the other books, with at least 4 books quoting.
  - Thresholds are t = 0.5, 1, 1.5 and 2.
  - `ev/e`: Pinnacle's no-vig probability, shifted by the empirical density at the line. The density comes
    from earlier seasons only: college totals 0.030 per point, college spreads 0.046, NBA totals 0.021 to
    0.028. Bet when the estimated EV at WH's price exceeds e = 0, 2 or 4%.
  - Baselines: `base` takes one side per game, picked by game-id parity. `wrong/pin/1` is a placebo: the
    side where WH is 1 point or more worse.
- **Stats:** ROI 95% CIs come from a day-clustered bootstrap (4,000 resamples). p is one-sided: the share of
  resamples where win % is at or below break-even. BH runs over all history tests with n >= 30.
- **CLV** is measured in points against the ESPN close. That close is a US book (ESPN BET or DraftKings),
  so it is not a sharp close.

## Q1. When WH is better than the sharp number: history (college)
Pooled over 2021-22 to 2025-26. ROI by season is in `s2_analyze.out`. Break-even is 52.4%.

| leg | n | win % | ROI [95% CI] | CLV pts | legs/day |
|---|---|---|---|---|---|
| totals -1@21:00, base | 19,478 | 50.3 | -4.0 [-5.3, -2.7] | -0.01 | 27.8 |
| totals -1@21:00, gap/pin >= 0.5 | 8,272 | 49.5 | -5.6 [-7.6, -3.5] | +0.15 | 12.6 |
| totals -1@21:00, gap/pin >= 1 | 2,574 | 50.6 | -3.3 [-6.9, +0.3] | +0.30 | 4.9 |
| totals -1@21:00, gap/pin >= 1.5 | 612 | 51.5 | -1.7 [-8.7, +5.5] | +0.18 | 2.2 |
| totals -1@21:00, gap/pin >= 2 | 128 | 39.8 | -23.8 [-39.3, -7.5] | +0.00 | 1.4 |
| totals -1@21:00, gap/cons >= 1 | 1,043 | 50.0 | -4.4 [-10.2, +1.2] | +0.43 | 2.9 |
| totals -1@21:00, ev > 2% | 517 | 49.3 | -5.8 [-13.6, +2.3] | +0.42 | 2.3 |
| totals 0@09:00, gap/pin >= 1 | 5,701 | 50.4 | -3.7 [-6.0, -1.3] | +0.28 | 8.8 |
| totals 0@09:00, gap/pin >= 2 | 322 | 55.5 | +5.9 [-4.3, +16.0] | +0.52 | 1.6 |
| totals 0@09:00, ev > 4% | 444 | 55.1 | +5.4 [-2.8, +13.6] | +0.51 | 1.9 |
| spreads -1@21:00, gap/pin >= 1 | 951 | 51.1 | -2.5 [-8.2, +3.0] | +0.45 | 2.5 |
| spreads -1@21:00, ev > 2% | 698 | 53.8 | +2.7 [-4.1, +9.0] | +0.59 | 2.2 |
| spreads 0@09:00, gap/pin >= 1 | 1,625 | 52.7 | +0.5 [-3.6, +4.8] | +0.39 | 3.3 |
| spreads 0@09:00, ev > 2% | 1,246 | 53.7 | +2.6 [-2.7, +8.0] | +0.48 | 2.9 |
| spreads -1@15:00, gap/cons >= 1 | 199 | 60.2 | +14.7 [+2.4, +27.6] | +0.65 | 2.0 |

- The best rows carry the labels **noise / weak lead**:
  - Game-day totals with WH 2 points or more better (+5.9%) changes sign by season:
    +12.5 / +9.3 / -1.0 / +19.4 / -0.2.
  - `ev > 4%` at 09:00 (+5.4%): +4.0 / +30.8 / +3.0 / +8.5 / -3.9, p 0.10, q 1.0.
  - Spreads -1@15:00 `gap/cons >= 1` is the one CI above zero: 199 bets, p 0.012, q 1.0, and it sits next
    to -4.4% at 18:00 and +3.3% at 21:00. **Noise**, from many comparisons.
- The `ev > 2%` spread rules at 21:00 and 09:00 are both about +2.7% and both have a losing season. That is
  the closest thing to a lead. They would need a forward test, not a filter.
- The placebo loses about as much as the gap side. At gap >= 1 the two are the same games, so the gap side
  only makes back roughly the vig on the placebo (for example -3.3% vs -5.7% at 21:00). The extra point
  buys about 0.3 pts of CLV and about 0.5 to 1 point of win %. That is not enough.
- **NBA totals** at -1@21:00, 0@09:00 and 0@15:00: `gap/pin >= 1` returns -3.7%, -5.5% and -3.4%
  (n 330 / 449 / 458). The only positive rows have n <= 63, for example 0@15:00 gap >= 1.5: 63 bets,
  +7.0%. **Noise.** NBA spreads have no history.

## Q2. Is the gap predictable or persistent?
- **Who is right** (`persist` in results.json):

  | market and window | close nearer Pinnacle | close tied | Pinnacle moves toward WH | WH moves toward Pinnacle | gap >= 1 still there |
  |---|---|---|---|---|---|
  | college totals, 21:00 -> 09:00 | 39.6% | 8.4% | 53.8% | 48.2% | 27% |
  | college spreads, 21:00 -> 09:00 | 38.6% | 14.1% | 60.0% | 46.9% | 19% |
  | NBA totals | 48% (about even) | | | | 14-17% |

  At night-before times Pinnacle's college number is a low-limit early line, not the sharp reference.
- **Slices** of `gap/pin >= 1`: month, WH quote age (3 h or more since its last update), number of books
  quoting, gap size, side or favorite, conference tier. 168 slice tests in all; none is close after BH.
  Raw p < 0.05 shows up only in spreads -1@15:00 in January (n 46) and NBA 21:00 with 7-8 books (n 25),
  which is what chance alone would give.
- **WH stale-quote slice** (`wh_stale`): there is no edge when WH's quote is hours old.
- **How many legs:** at 21:00, WH is 1 point or more better than Pinnacle on 3.7 college totals and 1.4
  college spreads a night, out of about 24 games quoted by both. At 09:00 those counts are 8.1 and 2.3. At
  1.5 points or more there are 0.9 and 0.2 a night. NBA has about 0.7 a day at 1 point or more.

## Q3. Circa and the WH proxy (live weeks only)
- **The proxy holds:**
  - The owner's real WH NV screenshot lines match Odds API `williamhill_us` at the latest slot before the
    read: 93% identical on spreads, 90% on totals (about 210 lines each).
  - The OddsPapi Caesars feed matches 97% on both.
- **Circa vs Pinnacle**, at the live slot at or before the grab, 2026-11-23 to 11-27 (5 days, college and
  NBA):
  - Circa's total equals Pinnacle's 39% of the time and is 1 point or more off 23% of the time (college).
  - College totals with Circa 1 point or more better: 14 bets, 10-4, +36% [-9, +91]. With 0.5 or more:
    38 bets, +16%. Best of Circa and WH, 1 point or more better: 15 bets, 11-4.
  - College spreads with 0.5 or more: 35 bets, -7.5%. NBA with 0.5 or more: -44% on totals (n 17) and
    +3.8% on spreads (n 11).
  - **Noise** (5 days, about 20 tests), but this is the only cell worth watching forward.
- **Data bug, for data-engineer:** OddsPapi spreads sometimes come out with the home and away sign flipped.
  This is mostly neutral-site games, where participant 1 is not ESPN's home team. Seen in the Circa grabs (9)
  and the Caesars grabs (10 day, 24 early). The 17 flips in the WH screenshots are probably the same
  neutral-site issue in screenshot matching.
  - Example: 11-26 SMU at LSU, Circa -7 against Pinnacle and WH +7.5 / +7.0.
  - This study repairs the sign against the Odds API line (`orient()` in `s2_analyze.py`).
  - Anything that reads `books/*/` spreads (moon `--circa auto`, the panels) may be showing a mis-signed
    Circa or WH spread.

## Q4. Parlays: what to do with legs that win at rate p
Independent -110 legs, parlay paid at the product of the prices (`results.json` → `parlay`). Growth is
expected log growth at full Kelly, in basis points of bankroll per ticket (one ticket against the same legs
as singles).

| p | 1 leg EV | 3-leg EV / P(cash) | 6-leg EV / P(cash) | growth: 3-leg ticket vs the 3 legs as singles |
|---|---|---|---|---|
| 0.500 | -4.5% | -13.0% / 12.5% | -24.4% / 1.6% | 0 vs 0 (don't bet) |
| 0.524 | 0.0% | +0.1% / 14.4% | +0.2% / 2.1% | about 0 vs 0 |
| 0.53 | +1.2% | +3.6% / 14.9% | +7.3% / 2.2% | 1.1 vs 2.3 bp |
| 0.55 | +5.0% | +15.8% / 16.6% | +34.0% / 2.8% | 20 vs 41 bp |
| 0.57 | +8.8% | +28.9% / 18.5% | +66.0% / 3.4% | 65 vs 128 bp |

- A parlay multiplies the per-leg edge, positive or negative. With the legs found here, about 50-51% at
  -110, every extra leg adds about -4.5% of EV: a 3-leg ticket of these legs is about -12%.
- If a leg type ever proves 53-55%, the parlay's EV % rises with each leg. But at Kelly sizing, the same legs
  bet as singles grow the bankroll about 2x faster for 3 legs and about 7x faster for 6. A 6-leg ticket cashes
  2-3% of the time.
- **Singles beat parlays unless the legs are correlated.** Correlation is the other study. A parlay can
  only be justified as a small capped lotto stake for fun, or by correlation, not by soft lines.

## Caveats
- The reference books are not a true sharp close. There is no Pinnacle close in the history: the last
  college snapshot is 09:00 PT. The ESPN close is a US book, which partly explains why it sits nearer WH.
  A CLV against Pinnacle's close could change the "who is right" reading, though the results by themselves
  already show no edge.
- The `williamhill_us` feed is the Caesars US line. The screenshot check says it matches WH NV about 90% of
  the time on the few days available. Prices are WH's own: no -110 fallback was used.
- Live (6 days) and Circa (5 days) are tiny and early-season.
- Thresholds are nested, so tests are correlated. BH is valid under that positive dependence, but the
  effective number of tests is smaller than 255. It makes no difference: the smallest raw p is 0.011.

## Suggested next steps
1. **Don't build parlays from soft-line legs.** If the owner plays parlays anyway, size them as lotto money
   and use singles for any leg he believes in.
2. **Forward test (pre-register, cost 0):** "college totals where the better of Circa and WH is at least
   1 point better than Pinnacle at the 14:00 grab" (about 3 legs a day). Check at 150 and 300 legs. It uses
   only the existing live capture and the OddsPapi grab.
3. **Data-engineer:** fix the OddsPapi spread orientation for neutral-site games in `deepsports books`
   (repair against the Odds API line or ESPN's home/away), and check the screenshot matcher the same way.
4. **Optional Odds API pull (owner's key, about 22K credits left):**
   - A college snapshot close to tip, for a Pinnacle close: 0@15:30 PT on about 700 days x 20 credits =
     **about 14K credits**. That is most of the remaining quota, and only worth it if step 2 shows promise.
   - NBA spreads at -1@21:00 and 0@09:00 for 3 seasons: about 1,000 snapshots x 10 = **about 10K credits**.
     That is low priority, since NBA totals showed nothing.

Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/softline/`. Re-run
end to end with `run.sh`: tests, then `s1_build.py` (about 9 min), then `s2_analyze.py` (about 25 s). The
outputs are `results.json`, `s2_analyze.out` and `build_stats.json`. The pure helpers are in `lib.py`,
tested by `test_lib.py`.
