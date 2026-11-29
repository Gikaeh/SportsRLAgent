# What goes with winning in live et-v1 bets? (2026-11-28, exploratory, live data only)

**Question (owner).** Do we win more often on some teams, when the line moves our way or against us,
and so on? Test as many factors as possible on the live night-before college totals (`et-v1`), plus
the owner's own straight bets and parlays. The 4-season historical version of this study is a separate,
parallel piece of work.

**Answer.** Nothing survives a multiple-comparison correction. We ran 98 tests, and the smallest
Benjamini-Hochberg adjusted p is 0.28. With 171 bets over 11 nights, a slice needs a gap of about 20
points of win % to reach raw p < 0.05, so every "hot" slice below is a lead to check, not a finding.
One signal is consistent enough to send to the historical check: **bets where the market had already
moved against our side before we bet lost**. It held in both weeks and on both sides, and it matches
et-v2's exploratory note that only the market-momentum rules were positive in history.

## Data and method
- **Bets:** et-v1 bets graded through game day 2026-11-27, the last night with every bet final at the
  2026-11-28 14:00 sync. That gives 171 bets over 11 nights: **88-82-1, 51.8% [42, 62], ROI -1.1% [-19, +18]**,
  break-even 52.3%. Our grading matches `early-totals grade` row for row on the 148 bets it covers.
  The earlier 148-bet summary (overs 42-37-1, unders 31-37) was before Nov 26-27. After those two nights,
  overs are 43-43-1 (-4.5%) and unders 45-39 (+2.4%), so the side gap reversed in two nights. It was noise.
- **Sources:** all read-only.
  - `bets.jsonl` and `context.jsonl`: DK opener, DK at bet time, Circa and WH screenshots.
  - The warehouse: finals, DK close and spread, neutral site, venue elevation, and team_game_stats for
    pre-game pace and games played (earlier games only).
  - Raw ESPN summaries: conference, OT and play-by-play scores.
  - Odds API live snapshots: the 10-book median at bet time and at the last pre-tip capture. These start
    2026-11-23, so they cover only the 74-83 bets from game day Nov 24 on.
  - The owner's `logs/` rows: night-before college totals at WH or Circa from Nov 15 on. VOID and CASHOUT
    rows are skipped, and blank results are graded from finals.
- **Stats:**
  - Win % excludes pushes. ROI is at the logged price, 1 unit.
  - 95% CIs are bootstraps over whole game days (4,000 resamples).
  - Each level is tested against the rest of the bets: a linear probability model with SEs clustered by
    game day and t with nights-1 df. A two-level factor counts as one test.
  - BH correction is applied within each family and across all 98 tests: 60 pre-bet, 17 diagnostic and
    21 conference tests.
- **Scripts:** `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-28-factors/live/`
  - `run.sh` runs `build.py`, then `analyze.py`.
  - `lib.py` has the stats helpers.
  - Full tables are in `analyze.out`, the per-bet table in `rows.json`.

## Pre-bet factors (knowable at 21:00 the night before): the leads, and the main nulls
| factor = level | n | W-L(-P) | win % [CI] | ROI [CI] | raw p | BH p (family / all) |
|---|---|---|---|---|---|---|
| DK move opener → bet time **against** us | 53 | 20-32-1 | 38.5% [25, 54] | -26.0% [-51, +3] | 0.028 | 0.57 / 0.42 |
| DK move opener → bet time **with** us | 29 | 19-10 | 65.5% [52, 80] | +25.1% [-0, +53] | 0.055 | 0.57 |
| Circa's number better than WH's (Circa leans against us) | 13 | 3-10 | 23.1% [17, 50] | -55.9% [-68, -5] | 0.033 | 0.57 / 0.42 |
| pre-game pace "mid" (69.5-73 poss) | 85 | 51-33-1 | 60.7% [52, 73] | +15.8% [-1, +38] | 0.005 | 0.32 / 0.28 |
| power vs power conference | 22 | 16-6 | 72.7% [52, 93] | +38.8% [-1, +78] | 0.046 | 0.57 |
| Big 12 team in the game | 22 | 16-6 | 72.7% [60, 88] | +39.0% [+15, +67] | 0.022 | 0.23 (conf family) |
| line < 140 | 27 | 10-17 | 37.0% [19, 59] | -29.4% [-63, +12] | 0.057 | 0.57 |
| slate of 20+ bets that night | 52 | 20-32 | 38.5% [27, 55] | -26.6% [-49, +4] | 0.104 | 0.71 |
| tip before 13:00 PT | 40 | 16-24 | 40.0% [27, 57] | -23.5% [-49, +8] | 0.213 | 0.78 |
| avg edge 4-5 / 5-6 / 6-8 / 8+ | 45/51/49/26 | 27-18 / 25-26 / 25-24 / 11-14-1 | 60 / 49 / 51 / 44% | +15 / -6 / -3 / -15% | ≥ 0.22 | ≥ 0.78 |
| bigger edge from DS / from MB | 91/80 | 50-40-1 / 38-42 | 55.6 / 47.5% | +6.0 / -9.2% | 0.41 | 0.95 |
| line source: feed / screenshot | 32/139 | 15-17 / 73-65-1 | 46.9 / 52.9% | -10.4 / +1.0% | 0.70 | 0.95 |
| over / under | 87/84 | 43-43-1 / 45-39 | 50.0 / 53.6% | -4.5 / +2.4% | 0.74 | 0.95 |

Flat (p > 0.25):
- the side x line cells
- \|DS-MB\| gap, DS model version, rest < 2 days, games played (4-7 this early)
- neutral site, low-major vs low-major, weekend, the night's top 5 by edge
- spread size at bet time, WH vs DK at bet time
- WH vs the 10-book median (WH equalled it on 49 of 74 bets)
- book disagreement at bet time

Could not be tested:
- **Conference vs non-conference:** every graded bet so far is non-conference (November).
- **Altitude:** only 3 bets were at 1,200 m or higher.
- **Teams:** the most any team appears is 4 bets, and 21 teams have 3 or more. Illinois unders went 0-4,
  and five teams went 3-0. With so few bets per team, team effects can't be told apart from chance.

**Follow-up on the market-against signal** (descriptive). "Market against" = the DK move from the
opener to bet time was against us, or Circa leaned the other way.

| subset | all | Nov 17-22 | Nov 23-27 | overs | unders |
|---|---|---|---|---|---|
| market against at bet time | 22-37-1 (-28%) | 12-17-1 (-20%) | 10-20 (-36%) | 13-20-1 (-24%) | 9-17 (-34%) |
| DK move with us | 19-10 (+25%) | 8-4 | 11-6 | 4-7 | 15-3 |

The negative side is consistent across both weeks and both sides. The positive side ("with us") is all
unders. The pace and power-conference leads don't hold together the same way:
- Pace is U-shaped (slow and fast both lose), and no mechanism would explain that.
- Power vs power went 2-2 in week 1 and 14-4 in week 2.

## Diagnostics (not knowable at bet time)
| factor = level | n | W-L(-P) | win % | ROI | raw p |
|---|---|---|---|---|---|
| CLV vs DK close > 0 / = 0 / < 0 | 71/35/65 | 45-26 / 17-18 / 26-38-1 | 63.4 / 48.6 / 40.6% | +21 / -7 / -22% | 0.023 (>0) |
| CLV ≥ +2 pts | 36 | 25-11 | 69.4% | +32.7% | 0.034 |
| 10-book median, bet → last pre-tip: with / same / against | 32/20/31 | 17-15 / 11-9 / 12-19 | 53 / 55 / 39% | +1 / +5 / -26% | ≥ 0.22 |
| final margin < 10 / 10-19 / 20+ | 82/44/45 | 42-40 / 29-14-1 / 17-28 | 51 / 67 / 38% | -2 / +28 / -28% | 0.026 (20+) |
| overtime | 12 | 8-4 | 66.7% | +27.3% | 0.17 |
| model closer to the final: DS / MB | 84/87 | 45-39 / 43-43-1 | 53.6 / 50.0% | | 0.64 |

- **Line moves.** We win when the close moves our way and lose when it moves against us. This is
  expected: the close is the better estimate. Mean CLV is still about 0, so we don't get the move on
  average. Movement after the bet can't be used as a filter. Movement before the bet can: see the
  signal above.
- **How we lose.** It isn't bad beats.
  - The final lands a mean +0.3 pts on our side, SD 16.8.
  - Losses miss by 13.1 pts on average, and only 31 of 171 bets finish within 3 pts of the line.
  - A late swing turned a likely win into a loss 10 times, and the other way 5 times. "Likely" is
    projected from the score with 2:00 left.
  - OT changed 6 results: 4 overs went from losing to winning, and 2 unders from winning to losing.
- **Blowouts.** Games decided by 20+ points lose on both sides: overs 8-13, unders 9-15. The pre-bet
  proxy, a spread of 12+ at bet time, is flat at 25-26.
- **Accuracy.** Mean absolute error vs the final total, on these games:
  - DS 14.24 and MB 14.00 pts.
  - The WH line at bet time 12.85, the DK close 12.54.
  - The models sit about 6.2 pts off the line on these bets, and finals land about 0.4-1.0 pts from it.
    The market is about 1.2 pts more accurate than either model.
- **Do losses cluster by night?** Somewhat. Nightly win counts vary more than independent bets would
  (dispersion 1.80, p 0.056), mostly because of Nov 24 (8 wins of 30 decided). This fits the lotto
  study: legs on the same night move together, which adds variance, not edge.

## Owner's own bets (Nov 15-27, records only)
- **Straight night-before totals:** 171 graded, **94-77, 55.0% [49, 62], ROI +4.9% [-6, +18]**.
  - William Hill 87-62 (+11.5%), Circa 7-15 (-39.3%); p 0.035, BH 0.35.
  - Side, placement time, and the owner's number vs the logged line (better, same or worse) are all flat.
- **Why the owner's record beats the log.** The et-v1 bets the owner also took went 77-63-1 (+5.0%).
  The 30 he skipped went 11-19 (-29.9%): 25 of those were Caesars-feed lines that weren't on his WH
  screenshots, and 13 were on Nov 24. The feed-line bets as a whole went 15-17.
- **Parlays (moon ledger):** 13 settled, 2-11. Legs went 48-56 (46.2%), and 2 parlays lost by exactly one leg.

## Caveats
- **Small sample:** 11 nights. Day-clustered CIs on 11 clusters are rough, and every ROI CI spans zero
  except a few cells of 13-22 bets.
- **Odds API coverage:** only 74-83 bets, all from game day Nov 24 on.
- **Rough pace:** pre-game pace averages only 3-7 games per team.
- **Conference tiers** (power 5, high-mid, low) are a hand-made grouping of ESPN slugs.
- **The momentum lead is post hoc:** it was 1 of 60 pre-bet tests.

## Suggested next steps
1. **The historical analyst checks pre-bet momentum on the 4-season backtest.** Momentum = the DK or
   consensus move from the opener to the 21:00 line, from the pick's side. The test: et-v1 cell, win %
   with the move against vs with or flat. If it holds there, pre-register `et-v1 skip when market
   against`:
   - Hypothesis: win % of momentum < 0 bets < win % of the rest, one-sided.
   - Graded forward on the same et-v1 log, with no change to et-v1 itself.
   - The live gap here (-20 pp) is surely inflated. A real gap of 5-8 pp would need about 1,500+ bets to
     show, so history has to carry the evidence, not this season.
2. **Not worth pre-registering:** pace, power conferences, Big 12, line < 140, slate size, tip time,
   edge size, side, teams. Each is noise-level or lacks a mechanism. Re-run `run.sh` with a later
   `CUTOFF` at 300 bets, as a check only.
3. **For the owner (no rule change):** et-v1's feed-line bets (no WH screenshot) are 15-17 so far, and
   Circa straights 7-15. Neither is significant. et-v1 stays frozen until its verdict at 300 bets.
