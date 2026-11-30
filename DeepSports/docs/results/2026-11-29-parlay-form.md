# Parlay legs: recent form, luck and regression to the mean (2026-11-29, exploratory)

**Question.** Does the market overreact to recent results (hot or cold shooting, ATS and over/under streaks,
close-game luck, last-game extremes, early-season form) in a way that gives an edge on college or NBA spread
or total legs?

**Answer.** Mostly no. **The closing line does not overreact to streaks, close-game records, Pythagorean luck,
overtime or blowouts.** One effect is real but small. In college totals, recent shooting luck (3P% and FT% above
or below a team's own norm, for and against) is under-corrected at the opener and at the D-1 21:00 line. Games
after hot shooting go under those lines slightly more often, and the market corrects part of the gap by the
close. The effect shows in every season, but it is too small to beat -110 on its own. Two leads are worth a
forward test: (1) use luck to filter et-v1 legs, and (2) an NBA fade of teams whose opponents shot cold. **No leg
type here is proven +EV.**

## Data and method
- Warehouse snapshot `reports/research/2026-11-29-parlay/warehouse-snapshot.duckdb` (opened read-only). Games:
  completed, preseason excluded, with box scores for both teams. 6,888 NBA and 32,540 college games, 2021-22
  through 2026-27 to date. Lines: `odds_snapshots` closing (all seasons) and opening (2023-24 on). For college
  totals, also the median of the Odds API books at **D-1 21:00 PT** (et-v1's bet time) from the et-v2 extract
  (`work/et-v2-2026-11-23/scoring/lines.json`, 25,068 games, 2021-22 to 2025-26).
- **Features use only earlier games of the same season** (team's prior games, in start-time order):
  - Shooting luck: points per game above norm over the last 5 games. Own 3s, opponents' 3s, own FTs, opponents'
    FTs. The norm is the season to date, shrunk toward last season's team rate (300 / 600 / 150 / 300 attempts).
  - `shoot_luck_net` (for minus against) for spreads; `shoot_luck_tot` (sum of all four, both teams) for totals.
  - Turnover luck.
  - ATS and O/U streaks, plus mean cover and total residual over the last 5 games and the season to date.
  - Close-game net (|margin| <= 3 NBA, <= 4 college, or OT) and Pythagorean wins above expectation (8+ games).
  - Last game's cover residual, total residual, margin and OT (team minutes).
  - First two weeks of the season.
  - Spread signals are home minus away; total signals are home plus away. Positive = the hot or lucky side.
- **Splits:** find in 2021-22 to 2023-24, confirm in 2024-25 and 2025-26, report 2026-27 to date.
- **Tests:**
  - Slope of (result - line) on the signal, with day-clustered standard errors. Benjamini-Hochberg over the 95
    discovery slope tests (2 leagues x 22 signals x lines).
  - A rule fixed in discovery: |signal| >= the discovery 80th percentile, betting in the direction of the
    discovery slope. ROI at -110, day-clustered 95% CI, by season.
  - Labels: **solid** = q < 0.10, same sign with p < 0.05 in confirmation, and positive rule ROI in
    confirmation. **Lead** = part of that. **Noise** = the rest.
  - Plus 44 open-to-close move diagnostics and about 40 follow-up looks. About 180 comparisons in all.
- Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/form/`
  (`form_lib.py` + `test_form_lib.py`, `build.py`, `analyze.py`/`.out`, `followup.py`/`.out`, `etv1_luck.py`/`.out`).

## Findings
**1. College totals: shooting luck is under-corrected before the close (effect confirmed, not betable alone).**

| line | discovery slope (p, q) | confirmation slope (p) | seasons 21-22..25-26 |
|---|---|---|---|
| D-1 21:00 median | -0.084 (0.0004, 0.014) | -0.068 (0.005) | all 5 negative |
| opener (23-24 on) | -0.069 (0.06) | -0.085 (0.0005) | all negative, 26-27 too |
| close | -0.072 (0.0014, 0.024) | -0.034 (0.16) | all 5 negative, smaller |

- The slope is points of (final - line) per point of luck. The top decile of luck (+8.7 or more) runs about 0.9
  points under the middle band at D-1 21:00. Over rate at 21:00: discovery 49.1% vs 51.8% in the middle band,
  confirmation 49.9% vs 49.9%.
- The market moves against luck after 21:00. Close minus 21:00 regressed on luck: -0.026 (discovery) and -0.040
  (confirmation), p < 1e-19. Top decile -0.33 pts, bottom decile +0.32 to +0.49. Open to close: -0.050, p ~ 1e-43.
- **Fade rule at 21:00 (top 20% of |luck|): discovery 52.4%, ROI 0.0%. Confirmation 50.6%, -3.5% [-7.6, +0.6].
  2026-27 to date: 34-39.** Tighter cuts (top 10% and top 5%) are positive in discovery and lose in confirmation.
  **Label: the effect is solid; the bet is noise.**
- **The models chase luck too.** Regressed on luck, the miss (final - average of DS and MB) has slope -0.061
  (p 0.013) in discovery and -0.066 (p 0.010) in confirmation. MB: -0.078 / -0.071. DS: -0.044 / -0.060. Both
  models treat recent shooting as skill. **Solid.** A shrunk-shooting feature is a model-improvement candidate.

**2. et-v1 legs filtered by luck (lead).** Exact C0 set (WH 21:00 line and price, 3,470 bets). "Agrees" means
luck says fade toward our side: an under after hot shooting (luck >= +5.95, the discovery p80) or an over after
cold shooting (luck <= -4.20, p20).

| et-v1 legs | n | W-L | ROI (95% CI) | by season 22-23 / 23-24 / 24-25 / 25-26 |
|---|---|---|---|---|
| luck agrees | 589 | 314-269 | +2.8% (-4.7, +10.3) | +10.6 / +0.4 / -2.4 / +3.9 |
| luck disagrees | 624 | 307-311 | -5.1% (-13.1, +2.9) | -6.8 / -7.6 / -4.5 / -1.8 |
| neutral | 1,678 | 832-827 | -4.2% (-9.1, +0.7) | |
| < 5 games played (no feature) | 579 | 273-299 | -8.8% (-17.5, -0.1) | unders -15.4%, all 4 seasons negative |

- Agrees minus disagrees: +7.9 pp, p = 0.18.
- The median-line version of the test gives agrees 54.4% in both discovery (n = 540) and confirmation
  (n = 432), against 49.3% and 50.2% for disagrees.
- Disagreeing legs lose in all four seasons. **Lead:** for parlays, drop et-v1 legs where luck disagrees.
- Very early-season et-v1 unders (before game 5) look bad, but that slice was chosen after seeing the data.

**3. NBA: fade the team whose opponents shot cold from 3 (lead).** Signal: the difference in opponents' 3P luck
is 6.6+ pts/game, and you bet against the team that got lucky on defense. At the close:

| split | W-L | win % | ROI (95% CI) | by season |
|---|---|---|---|---|
| discovery | 399-333 | 54.5% | +4.0% (-2.5, +10.5) | 21-22 +7.3, 22-23 +4.8, 23-24 +0.2 |
| confirmation | 285-229 | 55.4% | +5.9% (-2.1, +13.8) | 24-25 +7.7, 25-26 +3.9 |
| 2026-27 to date | 16-11 | | | |

- The discovery slope q is 0.049, but the confirmation slope is flat (p 0.59; 2025-26 has the wrong sign).
- At the opener the rule is weaker: +1.2% in confirmation.
- All five seasons are positive, but every CI crosses zero. **Lead** (about 250 bets a season).

**4. Noise (no overreaction at the close).** These all failed: ATS streaks (both leagues), O/U streaks,
season-to-date ATS, close-game net, Pythagorean luck, last game's cover or OT, own 3P luck for spreads, FT luck,
and the first two weeks of totals.
- Early-season totals: weeks 1-2 vs later at the college close, by season: -0.9, +8.1, +0.4, -0.2, +0.5, and
  -2.9 in 2026-27. No standing November over bias.
- NBA openers follow O/U streaks (open to close slope +0.12, p ~ 1e-8). The NBA opener-total "follow" rules were
  +6% to +13% in 2023-24 and lost in confirmation.
- College: teams coming off a big win keep covering against the opener (confirmed, p 0.005), but ROI is negative
  at -110 (lead: don't fade blowout winners).
- College turnover luck behaves like skill, not luck: it carries forward, but ROI is about 0.

## Caveats
- Prices: -110 everywhere except the exact et-v1 set, which uses real prices.
- The 21:00 line is a 10-book median, not WH (except in the exact et-v1 test).
- Openers exist only from 2023-24, so open-line discovery is one season.
- Parlay math: a leg still needs about 52.4% for a -110 parlay to break even. A 1-2 pt edge in win rate (finding
  1) doesn't get there.

## Next
1. **Pre-register** "et-v1 legs where luck disagrees win less than legs where it agrees" for the 2026-27 forward
   test. Cut points p20 -4.20 and p80 +5.95, one-sided, checked at 150 and 300 legs. Paper-filter the lotto and
   parlay legs; don't change et-v1.
2. Add a shrunk shooting-luck feature to the college totals models as a new version (DS) or as an owner-OK'd
   proposal (MB), and test it walk-forward.
3. Forward-test the NBA def3 fade (about 25 bets a month at the close) before treating it as anything more.
4. Free data: extract college **spreads** at D-1 21:00 from the Odds API files already on disk (`totals,spreads`)
   to test spread luck at bet time. Paid data: NBA spreads at D-1 21:00 for 2023-24 to 2025-26 cost about 500
   requests x 10 credits = **about 5,000 credits** from the owner's key; that is worth it only if lead 3 holds up
   for a month.
