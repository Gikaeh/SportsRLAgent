# Parlay legs: situational spots and injury-news timing (2026-11-29, exploratory)

**Question.** Is there a schedule, travel, altitude, letdown/lookahead or injury-timing spot that gives
the owner an edge on single parlay legs (NBA + college; spread, total, moneyline), measured at the
closing line and at the opener? This is one of seven parallel angles for the parlay study.

**Answer. One solid leg and one NBA lead. Everything else is noise or already priced.**
1. **Solid (already known): college overs at venues 1,200 m+.** 1,243 games, 56.0% over at the close, ROI
   +6.9% at -110 (95% CI +1.4 to +12.4), and 57.1% / +9.1% (+2.0 to +16.1) at the opener. Positive in all five
   seasons. Live 2026-27: 26-19. At 1,500 m+ it's 58.4% at the close. This is the 2026-11-22 altitude finding
   (`2026-11-22-situational-factors.md`, `2026-11-22-altitude-feature.md`), now graded as a bet. It's the
   only leg type here that clears -110 with a CI above zero.
2. **Lead: NBA rest edge of 2+ days (team rest - opponent rest >= 2, opponent on 0-1 or 2 days).** Back the
   rested team ATS: 547 bets, 56.3%, ROI +7.4% (-0.2 to +15.0) at the close. Positive in all five seasons
   (+11 / +6 / +6 / +10 / +4%). At the opener: 57.1%, +9.0% (n = 290). BH q = 0.14 in discovery and 0.055
   over all seasons. Live 2026-27 is 15-18. That's not enough to rule it in or out. The plain "rested team vs
   back-to-back" version (N01) is flat at the close (51.5%), so the edge sits in the bigger rest gaps.
3. **Injury-news timing (NBA): no edge.** When a rotation player is newly ruled Out, the spread has already
   moved about 0.9 pts toward the opponent by the first 30-minute snapshot after we see the report. It
   doesn't move after that (post to close -0.02, CI -0.26 to +0.21; n = 42). Betting the opponent right after
   the news goes 22-20. The market prices the news faster than our capture cadence can act on it.

Nothing else held: back-to-back, 3-in-4, 4-in-6, long road trips, first home game back, time zones / body
clock, cross-country travel, OT the night before, letdown after an upset, bounce-back, lookahead, exam weeks,
neutral-event game 2+, travel distance. A few spots point the "wrong" way (listed below). Those are recent-form
or favorite-longshot effects that the other investigators cover.

## Data and method
- **Warehouse snapshot**, read-only: `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb`. NBA
  regular season and college (regular + postseason), 2021-22 through 2025-26 (`season_year` 2022-2026), plus
  live 2026-27 to date (described only). Closing lines from `odds_snapshots source='closing'` (all seasons) and
  openers from `source='opening'` (2023-24 on). The Odds API historical files and live captures weren't needed:
  the warehouse open and close cover every spot. No network and no Odds API credits used.
- **Features** (all known before tip): rest days, 3-in-4 / 4-in-6 / 3-in-7 from local game dates, true-road
  trip position, away streak before a home game, km from the previous venue and from home, time-zone offset of
  venue vs home (`venues.tz`, `team_home_venues`), body-clock tip hour, venue elevation, previous game's margin,
  OT (team minutes > regulation), ATS result and closing ML, season-to-date win %, the next scheduled opponent's
  win %, neutral-event game number, and exam weeks (Dec 8-21).
- **Bets.** Each spot was written down as a one-direction bet before looking, from the usual betting folklore
  (e.g. "fade the team on a B2B"). If both teams have the spot, the game is dropped. ATS and totals are graded at
  -110 with pushes dropped. ML is graded at the real closing or opening price. The test statistic is the win rate
  minus the fair rate (0.5 for ATS/totals, de-vigged implied probability for ML), with a day-clustered SE.
  ROI CIs are day-clustered.
- **Find / confirm:** discovery = 2021-22 to 2023-24 at the close, holdout = 2024-25 and 2025-26. Openers:
  2023-24 to 2025-26. **Comparisons:** 34 side spots x 2 markets + 13 totals spots = 79 tests in each of 3
  BH families (discovery close, all-seasons close, all-seasons open) = 237 BH-tested, plus about 45 descriptive
  follow-up splits (`robust.out`) and about 15 injury-timing looks. **About 300 looks in all.**
- **Labels:** *solid* = BH q < 0.10 in discovery, same sign with p < 0.05 in holdout, same sign at the opener.
  *Lead* = BH survivor (any family) with the same sign in holdout and at the opener, or every season positive
  without passing BH. *Noise* = everything else.

## Results (side backed; win % / ROI at the close unless noted; seasons = ROI 21-22 / 22-23 / 23-24 / 24-25 / 25-26)
| spot | n | win % | ROI (95% CI) | per season | open: n, win %, ROI | q (disc / all close / all open) | live 26-27 | label |
|---|---|---|---|---|---|---|---|---|
| CT4 NCAAB over, venue 1,200 m+ | 1,243 | 56.0 | +6.9 (+1.4, +12.4) | +1 / +9 / +8 / +4 / +11 | 758, 57.1, +9.1 (+2.0, +16.1) | 0.078 / 0.002 / 0.006 | 26-19 | **solid** (known) |
| CT3 NCAAB over, venue 1,500 m+ | 603 | 58.4 | +11.3 | +1 / +20 / +22 / +3 / +10 | 358, 59.7, +13.9 (+4.7, +23.0) | 0.012 / 0.002 / 0.006 | 14-6 | lead (holdout p 0.056) |
| N05 NBA rest edge >= 2 days, ATS | 547 | 56.3 | +7.4 (-0.2, +15.0) | +11 / +6 / +6 / +10 / +4 | 290, 57.1, +9.0 (-1.5, +19.4) | 0.143 / 0.055 / 0.129 | 15-18 | **lead** |
| N05 same, ML | 547 | 59.8 (fair 55.0) | +5.3 | +4 / +12 / -9 / +5 / +16 | 290, 57.9, +7.3 | 0.158 / 0.089 / 0.234 | 17-16 | lead |
| NT3 NBA over at DEN/UTA | 415 | 55.1 | +5.1 | +7 / -11 / -2 / +15 / +17 | 248, 58.5, +11.6 | 0.93 / 0.26 / 0.088 | 8-12 | noise (only 2024-26) |
| C01 NCAAB back rested vs 0-1 days rest, ATS | 673 | 55.1 | +5.2 (-3.3, +13.6) | +2 / +10 / +9 / +13 / -6 | 445, 56.5, +7.7 | 0.29 / 0.18 / 0.21 | 10-6 | noise (lean) |
| C07 NCAAB back home vs altitude school at < 800 m, ML | 668 | 64.1 (fair 61.3) | +2.9 | 0 / +4 / -5 / +2 / +12 | 408, 65.7, +3.5 | 0.88 / 0.30 / 0.23 | 21-0 | noise |
| N01 NBA rested vs B2B, ATS | 1,541 | 51.7 | -1.2 | -0 / -6 / +1 / +5 / -7 | 917, 53.9, +2.9 | 0.81 / - / 0.19 | 26-32 | noise |
| N02 home vs road B2B, ATS | 565 | 49.3 | -5.9 | | 311, 52.9, +1.0 | 0.88 | | noise |
| N03 / N04 vs opp 3-in-4 / 4-in-6, ATS | 2,109 / 2,302 | 51.7 / 51.5 | -1.4 / -1.7 | | 52.1 / 51.9 | 0.57 / 0.71 | | noise |
| N06 / N07 road trip 4+ / first home game back | 899 / 520 | 50.2 / 51.5 | | | | 0.88 / 0.94 | | noise |
| N08 / N09 west team early ET tip / east team late body clock | 59 / 285 | | | | | 0.88 / 0.94 | | noise (thin) |
| N10 2,500 km trip on 0-1 days rest | 1 | | | | | | | no sample |
| N11 / N12 altitude home ATS / vs visitor on B2B | 411 / 65 | 50.0 / 53.8 | | | | 0.94 / 0.76 | | noise |
| N13 fade team after OT last night, ATS | 105 | 55.9 | | +25 / +1 / +48 / -1 / -40 | | 0.20 | | noise (reversed in holdout) |
| N14 letdown after +200 upset win | 598 | 50.1 | | | | 0.88 | | noise |
| N16 / N17 bounce-back / lookahead | 1,056 / 375 | 51.8 / 46.4 | | | | 0.74 / 0.86 | | noise |
| NT1 / NT2 / NT5 / NT6 NBA unders (B2B, both B2B, OT last night, 3-in-4) | | 48-53 | | | | all > 0.2 | | noise |
| C02-C06, C08-C13, C15-C17, CT1, CT2, CT5, CT6 (college schedule / travel / letdown / exams / neutral events) | | | | | | all >= 0.08 disc, none confirmed | | noise |

Full numbers for all 79 spots by period and line: `analyze.out` / `results.csv`.

### Spots that point the other way (not situational edges; for the other lanes)
- **N15, fading an NBA team after it covered by 15+, loses:** 46.8% at the close, 44.5% at the opener (n = 831,
  open-family q = 0.018; 2024-26 all negative). Read the other way it's *back the team that just covered big*:
  53.2% close / 55.5% open. That's a post-hoc reversal, and it's recent form, not a letdown. Handing it to the
  recent-form investigator.
- **C14 / N17, backing a weak team vs an opponent "looking ahead" to a top team, loses** (college ML at the opener
  25.5% vs fair 32.0%, q = 0.073). This is the favorite-longshot pattern on big dogs, not a lookahead effect.
- **CT1 (under in neutral-event game 2+):** +3.0% at the opener 2023-26, but live 2026-27 is 35-59. The
  open-to-close drift-down found on 2026-11-22 doesn't turn into wins for unders.

### Follow-ups on the two keepers (`robust.out`, descriptive)
- **N05:** holds at home (57.1%, n = 326) and on the road (55.1%, n = 221), as favorite (55.5%) and as dog
  (57.6%), and Oct-Dec (54.7%) and Jan-Apr (57.6%). It's concentrated in rest gap exactly 2 (56.7%, n = 487; gap 3 is
  53.4%, n = 60). The market moves 0.59 pts toward the rested team from open to close, yet the close still covers
  56%. So bet it early, but the close is still fine.
- **CT4:** strongest when both teams are altitude schools (Mountain West / Big Sky / WAC conference games): 59.7%,
  +13.8% (n = 360, every season positive). Weaker vs low-altitude visitors: 53.1%, +1.4%. It's also stronger on
  lower totals (< 140: 58.6%). Greeley, Laramie, Denver, Pocatello, Colorado Springs and Ogden run highest.
  Provo, Bozeman and Salt Lake City are flat or negative (n ~ 60-110 each, noisy).

## Injury-news timing (NBA, 2026-27 only; `injury_timing.py` / `.out`)
- **Data:** point-in-time injury captures exist only from 2026-11-03 (189 games, about 7 captures per game), with
  `pregame` odds snapshots every 30 min (193 games). The 2026-11-11 player-impact ratings were dropped, so
  "key" here is just last-10-game minutes >= 20 for a player who didn't play.
- **Events:** 173 fresh-Out player events, i.e. listed Out after an earlier capture of that team-game that didn't
  list him Out (mostly Day-To-Day turning Out). That leaves 42 team-games once we require snapshots around the news
  and only one side with news.
- **Moves:** pre-news to first snapshot after our capture: +0.88 pts toward the opponent (+0.50 to +1.26). After that
  to close: -0.02 (-0.26 to +0.21). Totals: -0.62 by our capture, then +0.14. The typical noise from T-3h to close
  in every game is |0.59| pts.
- **Bets:** opponent ATS at the post-news line 22-20 (52.4%). At the close 21-21. At the pre-news line (not
  bettable, you didn't know yet) 23-19. Unders after news 21-21. The >= 28 mpg subset (n = 29) is worse: 13-16.
- **Verdict: noise / no edge.** The line has adjusted by the time our report capture sees the news. A timing edge
  would need captures faster than the book, which is a latency game, and the owner bets by hand.

## Referees (NBA): no data in the warehouse
Not tested. To test ref-crew tendencies on totals and ATS, without fetching anything yet:
- **History:** stats.nba.com `boxscoresummaryv2` (Officials table), 1 request per game, about 6,150 for 2021-22 to
  2025-26. At >= 1 s per request with caching, that's about 2 h on the LAN Pi (`ssh rpi`). Free, no Odds API credits.
- **Live:** official.nba.com posts referee assignments around 09:00 ET on game days: 1 page per day, on the Pi.
- Expect a small effect. Crew totals tendencies are well known and likely priced by the close. Run it only if the
  owner wants the NBA totals lane widened.

## Caveats
- Spots, cutoffs and directions are folklore picks fixed before looking, but cutoffs (2+ days, 15+ cover, 1,200 m)
  are one choice each. N05 is one of 34 side spots and passes BH only in the all-seasons close family (q 0.055).
- Openers are ESPN's (2023-24 on). Their timestamps are synthetic in the warehouse, so "opener" means ESPN's first
  listed line, not a timed capture.
- ROI is graded at -110 for ATS/totals. Real prices at WH/Circa vary, and every 5 cents of extra juice costs about
  2.5 ROI points.
- Parlays multiply leg edges only if legs are independent. Same-day altitude overs are separate games, but a
  correlated-leg check belongs to the correlation lane.
- College 2021-22 has no openers. NBA ML opener coverage is 1,248 of 1,340 rows in 2023-24.

## Suggested next steps
1. **Pre-register N05 as a forward test** (watch-only paper rule, e.g. `nba-rest-edge`), graded at the opener
   and the close for at least 1 season (about 110 bets). No staking change before it passes.
2. **CT4/CT3 is the one +EV leg type today** (college over at 1,200 m+, best at 1,500 m+ and in altitude-vs-altitude
   games). It's consistent with the `ncaab-v1.1alt` proposal. If the owner wants parlay legs, this is the only
   situational leg with a CI above break-even, and it fires on about 250 games a season.
3. Hand N15 ("back after a 15+ cover") to the recent-form lane and C14 (big-dog ML) to the market-bias lane.
4. Optional data, owner's call: NBA referee history (about 6,150 free requests, about 2 h on the Pi). A historical
   timed-injury test would need NBA official injury-report PDFs plus intraday odds (Odds API historical: about 10
   credits per snapshot per market per region). That's roughly 16K credits for 3 snapshots a day x 3 seasons of NBA
   spreads, most of the owner's remaining ~22K. **Not recommended:** the live sample shows the market moves within
   one 30-minute snapshot.

## Re-run
```bash
cd DeepSports
S=/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/situational
uv run --with pandas --with pyarrow python -W ignore $S/build.py          # teamgames.parquet
uv run --with pandas --with pyarrow python -W ignore $S/analyze.py > $S/analyze.out
uv run --with pandas --with pyarrow python -W ignore $S/robust.py > $S/robust.out
uv run --with pandas --with pyarrow python -W ignore $S/injury_timing.py > $S/injury_timing.out
```
Scripts only read the snapshot (`read_only=True`). BH comes from `deepsports.analysis.factor_slices.bh`.
