# Parlay legs: per-leg edges in untested markets and situations (2026-11-29, exploratory)

**Question (owner).** Is there any leg type (college or NBA; spreads, totals, first halves, team totals) that is
+EV on its own, so it's worth putting in parlays? This study covers markets and situations not tested before.
Parallel studies cover soft vs sharp books, same-game correlation, schedule/rest/injuries, market behavior
(public teams, key numbers, opener overreaction, moneyline favorite-longshot), form, and a new combined model.

**Answer. No leg type is +EV after correction.** None of 184 real-line tests is "solid". Two are leads worth a
free forward test. The most promising new idea is college **first-half totals**, but we hold no 1H lines at all,
so it can only be tested with purchased data (plan below, 3K credits for a first check).

1. **College DS+MB spread agreement in neutral-site games** (both models on one side, average edge >= 5 vs the
   ESPN close): 337 bets, 66.5%, ROI +26.4% [+14.6, +38.2] in 2021-22 to 2023-24 (BH q = 0.001). It did not hold
   up after that: 2024-25 / 2025-26 gave 54.8%, +4.4% [-8.8, +17.6], n = 199. Season ROIs: +20 / +46 / -1 / -4 / +14.
   At the opener: 2023-24 -3, 2024-25 +16, 2025-26 +29 (n = 111). Label: **lead** (unstable; one great season carries it).
2. **Dog of +15 or more when the favorite is a low-major team** (ESPN close): 736 bets, 55.9%, +6.8% [-0.3, +13.8],
   then 56.6%, +7.5% [-9.1, +24.2] (n = 152) in 2025-26 and 2026-27. Season ROIs: +10 / -9 / +20 / -0 / +7 / +12. Not
   significant after BH (q = 1.0). Label: **lead** (weak).
3. **College first halves follow the spread** (from line scores, every season): the 1H share of the closing total is
   0.468 when |spread| < 4 and 0.481 when |spread| >= 15. That is about 1.9 points of 1H line at a 145 total. Against a
   derived line (a constant share fitted on earlier seasons), 1H overs in big-spread games won 53.9% (n = 3,542,
   4 of 5 seasons positive), and 1H unders in close games won 53.0% (n = 7,404, every season). Whether real books
   already price this is unknown. Sharp books very likely do. Label: **lead, needs data**.

Everything else is noise. Some sides lose much more than the vig, for example college favorites of 12-18 (47.0%,
-10.1%, every season negative). Losing sides like these are what to keep out of parlays (see Caveats).

## Data and method
- Warehouse snapshot `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb` (read-only): completed regular
  and postseason games, the ESPN `opening` and `closing` rows (the latest row per game), with real prices where stored
  (else -110). College is D1 vs D1 only (both teams have an ESPN conference).
- Half and quarter scores and conference ids come from the cached ESPN summaries (`data/raw/espn/*/summary`,
  39,865 files, no network): `extract_halves.py` writes `halves.csv`. Conference tiers (ESPN group ids):
  power = ACC, Big East, Big Ten, Big 12, Pac-12, SEC; mid = A10, MWC, AAC, WCC, MVC; everything else is low-major.
- Models: no refits. The NBA DS v1.1 walk-forward is `work/lotto-investigation-2026-11-23/nba-injuries/wf_v1.1.json`
  (2023-24 on). The college DS + MB walk-forward margins are `work/lotto-investigation-2026-11-23/spreads-ml/models.json`
  (live DS arm, MB monthly refits; 2021-22 to 2025-26).
- Splits by season. Closing lines: discovery 2021-22 to 2024-25, confirmation 2025-26 and 2026-27 to date. Openers
  (2023-24 on): discovery 2023-24 and 2024-25, confirmation after that. College model rows end with 2025-26, so their
  confirmation is 2024-25 and 2025-26 at the close, 2025-26 at the opener.
- Stats: ROI per bet with a 95% CI clustered by game day. One-sided p for ROI > 0 on discovery only. Benjamini-Hochberg
  across all 184 section A+B tests, then a separate BH across the 82 derived-line tests. Labels: **solid** = q < 0.10
  and confirmation positive with p < 0.10. **lead** = q < 0.10, or discovery p < 0.05 with a positive confirmation.
  **noise** = everything else.
- Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/markets/`
  (`extract_halves.py`, `lib.py`, `study.py`, `study.out`, `results.json`, `half_structure.py`, `half_structure.out`).

## A. Full-game spreads and totals in situations (no model), 152 tests
College at the close and the opener: spread-size buckets (0-3, 3-7, 7-12, 12-18, 18-25, 25+), conference game by
tier, power vs low-major non-conference, neutral site, first 21 days of the season, postseason, and +15 dogs against
low-major favorites. Each slice was tested on the favorite, the dog, the over and the under. NBA: spread buckets and
the first 21 days of the season.
- Only lead: the low-major big-spread dog (above). At the opener: 56.8%, +8.5% (n = 354), but season ROIs +19 / -6.
- Big-spread dogs in general are about break-even, not +EV. College dogs of 12-18: 53.0%, +1.1% [-2.3, +4.6],
  confirmation +2.6%. Dogs of 18-25: +1.5%, confirmation -4.5%. Dogs of 25+: -3.7%.
- Neutral sites: favorites lose (47.7%, -9.0%, confirmation -12.4%), and dogs are about break-even. Early season,
  postseason, conference tiers: nothing above break-even.
- Totals: no bucket of total size or conference tier beats -110 on either side in both periods.

## B. Existing models in regimes, 32 tests
| Rule | Line | Discovery | Confirmation |
|---|---|---|---|
| NBA v1.1 total edge >= 4, all | opener | 55.5%, +3.6% (1,238) | 50.9%, -2.8% (642) |
| NBA v1.1 total edge >= 4, all | close | 49.1%, -6.2% | 45.5%, -13.2% |
| NBA v1.1 spread edge >= 3, all | opener | 51.3%, -5.5% | 51.9%, -1.1% |
| NBA v1.1 spread edge >= 3, early season | close | 56.2%, +7.1% (98) | 49.2%, -6.1% (130) |
| College DS+MB spread agree >= 5, all | close | 54.4%, +3.8% (2,197) | 50.5%, -3.7% (1,606) |
| College DS+MB agree >= 5, neutral site | close | 66.5%, +26.4% (337) | 54.8%, +4.4% (199) |
| College DS+MB agree >= 5, neutral site | opener | 56.6%, +7.5% (226) | 67.6%, +29.2% (111) |
| College DS+MB agree >= 5, low-major conf game | close | 46.8%, -10.8% | 47.6%, -9.9% |

- The 2026-11-23 NBA v1.1 opener-totals edge (53.6%) keeps fading. 2026-27 so far: -6%.
- NBA early season, big or small spreads: no regime rescues v1.1.
- College agreement is about break-even overall and loses in low-major conference games. That is the opposite of a
  "models know small conferences better" story.

## C. First halves and team totals (derived lines, lead only), 82 tests
We hold **no real 1H or team-total lines**: no Odds API period markets, no ESPN 1H odds, and only one owner
`spread_1h` bet in `logs/`. Derived 1H total = round-half(k × closing total). Derived 1H spread = round-half(r ×
closing spread). k and r are fitted on earlier seasons only. Derived team total = (total ± |spread|)/2. All graded at -110.
- Structure (`half_structure.out`): college 1H share by |spread| bucket 0-4 / 4-9 / 9-15 / 15+ is 0.468 / 0.470 /
  0.474 / 0.481, in the same order every season. Overtime explains about a quarter of the gap (8.0% vs 1.6% OT rate).
  The rest is that close games score more in the 2nd half (fouling). NBA: 0.501 to 0.505, too small to matter.
- College 1H spread ratio: 0.52-0.56 of the full-game spread. NBA: 0.53-0.62 (noisy).
- Derived-line grades: college 1H over with |s| >= 15 won 53.9% (+2.8%, seasons +4 / +6 / +0 / +5 / -4). College 1H
  over with |s| < 4 won 47.0% (every season), so the 1H under won 53%. Team totals: nothing (all within ±2% of -110).
- These grades are only as good as the derived line. A book that sets 1H totals from its own spread already captures
  this. We need the real lines to know.

## Caveats
- About 270 comparisons in all. The one BH survivor (neutral-site agreement) failed its confirmation period.
- ESPN `closing` is a DraftKings/ESPN BET close, and `opening` posting times are unknown. Neither is the owner's WH or
  Circa number at bet time.
- Parlays multiply the vig. A leg at 50% vs 52.4% break-even makes a 3-leg ticket about -14% at fair parlay odds.
  Leaving out the sides that lose clearly (college favorites of 12-25, neutral-site favorites, NBA v1.1 totals at the
  close) only cuts losses. It doesn't create an edge.
- Neutral-site legs cluster on a few November nights (tournaments), so they are correlated on any one ticket.

## Data plan (ranked)
Costs from The Odds API v4 docs (read 2026-11-29). Historical event odds = 10 × markets returned × regions per event
snapshot. Period and alternate markets are only on the event endpoint, with history from 2023-05-03. The historical
events list costs 1 credit per call. Live event odds = markets × regions. Up to 10 named bookmakers count as one region.
The owner's key has about 22K credits, to use by about Dec 23.
1. **College 1H total "does the book already price it" check: about 3.1K credits.** `totals_h1` for 150 games with
   |closing spread| < 4 and 150 with >= 15 in 2024-25 (we already know which games qualify), one snapshot about 1 h
   before tip, 10 books: 300 × 10 + about 60 event-list calls. Compare the book's 1H/FG ratio by bucket. If WH/Caesars
   uses a flat ratio (about 0.47), buy step 2. If the ratio already moves 0.468 → 0.481, drop the idea. First call
   `/events/{id}/markets` on one game (about 1 credit) to confirm `basketball_ncaab` has `totals_h1` at our books.
2. **If step 1 shows a flat ratio: 1H grading backtest, about 10-12K credits.** `totals_h1` for about 1,100 more
   qualifying games across 2024-25 and 2025-26, graded on line scores we already have. 80% power for 53% vs 50% needs
   about 2,000 legs, so this gets partway. Live forward logging covers the rest.
3. **Forward 1H and team-total capture (live, cheap): about 2 credits a game.** `totals_h1,spreads_h1` (plus
   `team_totals` if wanted, +1) for college games on the slate, one capture about 1 h before tip. About 40-60 credits
   a night, about 1.5K to Dec 23. This needs a data-engineer fetcher (a new collection job), so propose and log it
   first. It also gives the owner's `spread_1h` bets a CLV reference.
4. **Free forward tests, no credits:** log (a) college DS+MB neutral-site agreement >= 5 and (b) +15 dogs vs low-major
   favorites as watch-only and grade them. Neutral-site volume peaks in November and at conference tournaments
   (about 110 legs a season), so (a) needs about 2 seasons to say anything.
5. **Team totals: about 2K credits, low priority.** `team_totals` for 200 games, to check whether book team totals
   differ from (T ± s)/2. Derived team totals show nothing, so only do this if (1) succeeds.
6. Not worth credits now: NBA 1H (the share hardly varies), alternate spreads and totals (priced off the main line).

## Next
- Owner: decide on data-plan items 1 and 3 (about 4.6K credits together). Item 4 is free.
- Re-run: `cd DeepSports && python3 -I <dir>/extract_halves.py && uv run python <dir>/study.py && uv run python
  <dir>/half_structure.py`, where `<dir>` = `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/markets`.
