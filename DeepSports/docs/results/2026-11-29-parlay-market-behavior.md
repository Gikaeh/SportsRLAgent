# Parlay legs: market behavior and bettor biases (2026-11-29, exploratory)

Part of the 2026-11-29 parlay investigation (owner's ask: anything that gives an edge on parlay legs, college +
NBA, spreads/totals/moneylines). This angle: how the market prices games and whether recreational-bettor biases
(public teams, favorite-longshot, steam, key numbers, totals level, early season) leave a beatable leg.
Read-only; no Odds API credits. Scripts and outputs:
`/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/market-behavior/` (`s1`-`s5`, `*.out`).

## Bottom line
**No leg type is +EV at the price a bettor can get.** Of 141 counted tests (plus 54 half-point tests), none has
an ROI whose 95% CI is above zero at a price known before the bet; the best BH q for "ROI > 0" among
actionable rules is 1.0. The market does have biases, but they only decide **which legs lose the least**:
- **Favorite-longshot bias is solid (college).** Heavy college moneyline favorites win more often than their
  de-vigged price says (+1.9 to +2.8 pp at -500 and shorter), so they carry almost none of the vig: ROI -1.0%
  (<= -1000) to -2.2% (-500..-1000), vs about -4.5% for any spread or total side. Big college ML dogs are the
  worst legs in the book (-13% to -41%). NBA: same at <= -1000 (lead, n=391), flat elsewhere.
- **Steam is real but already priced by the time you can see it.** Betting the side the line moved to *at the
  opener* wins 57-66% for moves >= 1.5 pts (hindsight upper bound). Following a move once it shows in the
  15:00/21:00/09:00 snapshots is -1% to -7% (college spreads and totals, NBA totals), and fading it at
  the close is -2% to -10%. There is no overreaction to fade either.
- Public teams, national TV, key numbers, total level and early season: noise or vig-sized effects only.

**For a parlay builder:** if a leg is going in anyway, a heavy college ML favorite costs about 1-2% per leg,
a spread or total about 4.5%, a dog ML 5-41%. That lowers the house edge of a ticket; it does not create one.

## Data and method
- **Lines:** warehouse snapshot (read-only) `odds_snapshots`, ESPN `closing` (DraftKings/ESPN BET) for
  2021-22..2026-27 to date, `opening` for 2023-24 on (posting time unknown); real closing prices
  (spread/total/ML). Intraday: Odds API history at -1@15:00, -1@18:00, -1@21:00, 0@09:00 PT (college,
  10 books; totals from et-v2's `scoring/lines.json`, spreads newly extracted by `s1_spreads.py` with the same
  event matcher), NBA totals at -1@21:00, 0@09:00, 0@15:00 (nt-v1's `scoring/lines.json`, 2023-24 on).
- **Games:** completed regular season + postseason (NBA play-in included, preseason out). College n ~ 5,500-5,800
  per season, NBA ~1,320.
- **Grading:** 1 unit at the real price (missing -> -110), pushes refunded; intraday rules bet at
  `williamhill_us`'s line and price at the later snapshot. ROI and win% CIs are day-clustered (ratio estimator).
- **Two tests per slice:** *bias* = win% (pushes out) vs 50% (spreads/totals) or vs the de-vigged fair
  probability (moneylines); *+EV* = ROI > 0 one-sided. BH over all 141 counted tests for each (the "any >= 0.5"
  intraday pools and baselines are not counted).
- **Labels:** solid = bias q < 0.05 and the same direction (ROI vs the -4.5% average vig) in every season with
  n >= 100, at least 3 such seasons; lead = q < 0.10, or p < 0.05 with >= 75% of seasons agreeing; else noise.
  Find seasons 2021-22..2023-24, confirm 2024-25..2026-27 to date, both shown.
- **Definitions fixed before any result was looked at** (`mb_lib.py`): NBA public = Lakers, Warriors, Celtics,
  Knicks; college public4 = Duke, Kentucky, Kansas, North Carolina; public10 adds UCLA, Indiana, Villanova,
  Michigan State, Gonzaga, Arizona. National TV: NBA ESPN/ABC/TNT/NBC/Prime Video/truTV/HBO Max (2023-24 on;
  earlier seasons have broadcasts only for some games); college ESPN/ESPN2/ABC/CBS/Fox/FS1/TBS/TNT/truTV.
  Preseason AP rank isn't in the warehouse, so "public" is the fixed brand list, not a ranking.

**Baseline (every side at the ESPN close):** NBA ATS -4.3%/-4.7%, overs -4.1%, unders -4.9%; college ATS
-3.8% (away) / -5.2% (home), overs -3.5%, unders -5.6% (n = 6,887 NBA, 29,755 college). Average hold 4.1-4.6%.

## 1. Favorite-longshot bias (moneylines at the close)

| league | fav price | n | fav win | fair (de-vigged) | fav ROI (95% CI) | dog ROI (95% CI) | label |
|---|---|---|---|---|---|---|---|
| college | -101..-150 | 5,856 | 54.1% | 54.0% | -4.0% (-6.2, -1.9) | -4.5% (-7.0, -2.0) | noise (fair) |
| college | -150..-250 | 7,682 | 63.1% | 62.8% | -3.5% (-5.2, -1.8) | -4.9% (-7.7, -2.1) | noise (fair) |
| college | -250..-500 | 6,770 | 76.0% | 73.7% | -1.1% (-2.4, +0.3) | -13.0% (-16.8, -9.1) | lead (q<0.001; 26-27 flips) |
| college | -500..-1000 | 3,519 | 85.0% | 83.1% | -2.2% (-3.6, -0.9) | -14.8% (-21.4, -8.1) | lead (q 0.010) |
| college | <= -1000 | 5,058 | 94.4% | 91.7% | **-1.0%** (-1.7, -0.4) | **-41.4%** (-48.6, -34.2) | **solid** (q 1e-15, all 6 seasons) |
| NBA | -101..-150 | 1,558 | 54.4% | 54.0% | -3.4% | -5.0% | noise |
| NBA | -150..-250 | 2,258 | 63.0% | 62.8% | -3.6% | -4.4% | noise |
| NBA | -250..-500 | 1,825 | 74.0% | 73.6% | -3.6% | -4.9% | noise |
| NBA | -500..-1000 | 852 | 82.5% | 83.1% | -4.9% | -0.9% | noise |
| NBA | <= -1000 | 391 | 93.4% | 89.5% | +0.1% (-2.6, +2.8) | -40.3% (-63.9, -16.7) | lead (q 0.017, thin) |

Per season, college <= -1000 favorites: -1.4 / -1.4 / -1.2 / -1.1 / -0.7 / +0.2%; their dogs lose 28-67% every
season. In college the book loads almost the whole hold onto the long dog from about -250 out; near pick'em both
sides pay the hold evenly. **No favorite bucket is +EV** (best: NBA <= -1000 at +0.1%, CI to -2.6%).

## 2. Line moves (steam)

**Open -> close (ESPN, 2023-24 on).** "Steam side" = the side the line moved toward.

| league, market | move | n | steam side at OPEN (hindsight) | steam side at close | fade at close |
|---|---|---|---|---|---|
| college spread | 0.5-1 | 7,660 | 52.7%, +0.4% | -6.1% | -2.9% |
| college spread | 1.5-2.5 | 3,455 | 57.0%, +8.3% | -3.6% | -5.4% |
| college spread | >= 3 | 2,015 | 60.8%, +14.4% | -7.2% | -1.8% |
| college total | 1-2.5 | 9,509 | 54.4%, +3.7% | -2.9% | -6.2% |
| college total | 3-4.5 | 3,575 | 59.2%, +12.5% | -2.8% | -6.3% |
| college total | >= 5 | 1,196 | 65.6%, +22.7% | -2.2% | -6.9% |
| NBA spread | >= 3 | 813 | 63.2%, +16.6% | -3.9% | -5.2% |
| NBA total | 3-4.5 | 1,077 | 61.1%, +16.2% | +1.5% | -10.5% |
| NBA total | >= 5 | 816 | 64.0%, +18.2% | -4.0% | -5.2% |

The opener columns are solid in every season but are hindsight: they assume you knew at the open where the
line would close. They say the close is much sharper than the opener (CLV is what pays), not that a rule works.
At the close neither side of a moved line beats the vig: no overreaction.

**Intraday: following the move once it is visible** (move = WH's own if quoted both times, else the median
book; bet at WH's later line and price).

| league, market | signal window -> bet | move | n | follow ROI (95% CI) | fade ROI | label |
|---|---|---|---|---|---|---|
| college total | 15:00 -> 21:00 D-1 | 0.5 | 2,489 | -1.3% (-5.0, +2.3) | -7.7% | noise |
| college total | 15:00 -> 21:00 D-1 | 1-1.5 | 3,151 | -4.2% | -4.8% | noise |
| college total | 15:00 -> 21:00 D-1 | >= 2 | 1,377 | -3.2% | -5.8% | noise |
| college total | 21:00 D-1 -> 09:00 D | any >= 0.5 | 17,334 | -3.0% (-4.5, -1.5) | -6.0% | noise |
| NBA total | 21:00 D-1 -> 09:00 D | any >= 0.5 | 3,277 | -4.0% | -5.0% | noise |
| NBA total | 09:00 -> 15:00 D | any >= 0.5 | 2,681 | -5.3% | -3.7% | noise |
| college spread | 15:00 -> 21:00 D-1 | 0.5 | 3,183 | -3.6% (-6.8, -0.4) | -5.4% | noise |
| college spread | 15:00 -> 21:00 D-1 | 1-1.5 | 2,799 | -4.1% | -4.9% | noise |
| college spread | 15:00 -> 21:00 D-1 | >= 2 | 578 | -2.5% (-10.0, +5.0) | -6.4% | noise |
| college spread | 21:00 D-1 -> 09:00 D | any >= 0.5 | 15,364 | -5.1% (-6.5, -3.6) | -3.8% | noise |

For totals, following beats fading by about 1-3 pp of win rate (the move partly continues); for college
spreads the overnight (21:00 -> 09:00) follow is slightly worse than the fade, i.e. a little overreaction, but
neither side clears the vig, which is why et-v1's
"move with us 15:00 -> 21:00" lead (+5.7%, `2026-11-28-et-v1-factors-history.md`) looked good: market-wide the
same 0.5-pt follow is -1.3%, so whatever is there needs et-v1's own edge on top. The momentum forward test
stays the right place to settle it.

## 3. Public teams and national TV (ATS and totals at the close)

| slice | n | win | ROI (95% CI) | find / confirm | label |
|---|---|---|---|---|---|
| NBA public4 side ATS | 1,742 | 51.9% | -0.9% (-5.2, +3.5) | -1.0% / -0.7% | noise |
| NBA fade public4 ATS | 1,742 | 48.1% | -8.1% | | noise |
| college public4 side ATS | 694 | 51.0% | -2.7% | | noise |
| college public10 side ATS | 1,649 | 52.1% | -0.7% (-5.0, +3.5) | -2.2% / +1.3% | noise |
| college fade public10 ATS | 1,649 | 47.9% | -8.3% | | noise |
| NBA national-TV favorites ATS | 837 | 48.1% | -8.2% | | noise (q 0.36) |
| NBA national-TV overs | 837 | 47.7% | -9.0% (unders -0.2%) | -14.7 / -0.9 / -6.4 / -45 | noise |
| college national-TV favorites ATS | 3,966 | 50.2% | -4.1% | | noise |
| college non-national favorites ATS | 25,728 | 48.8% | -6.8% (-8.1, -5.6) | all 6 seasons < 50% | solid bias, not +EV |

Fading public teams is the *wrong* way round: public sides covered slightly more than 50% in both leagues,
and the line drifted toward the college brand teams only +0.25-0.29 pts open -> close (42% moved toward,
33-36% away). The one solid spread bias is the mirror of section 1: **college favorites cover only 48.8% of
non-national games**, but the dogs' 51.2% is still below the 52.4% needed (dog buckets -2% to -4%; home dogs
-3.4%). College dogs +13..+20 cover 53.0% (n 3,493, ROI +1.2%, CI -1.8 to +4.2) but mostly from 2021-22's
+12.7%; 2024-25 on it's -2.2%. The rule labels the bias solid; as a bet it is fading and not +EV.

## 4. Key numbers and buying half points
Basketball has no strong key numbers. The favorite wins by exactly k about 2-4% of the time for every k from 1
to 14 (college 3: 3.6%, 7: 3.4%; NBA flat ~3%). Buying a half point at -110 -> -120 needs about 3.7% landing
to break even. Of 54 half-point cases (each league, fav/dog, k = 1..14), the best gains are college fav
-7.5 -> -7 (+1.1%, n 1,435, q 0.53) and -5.5 -> -5 (+1.0%), all noise; NBA dog +1.5 -> +2 is a solid **loss**
(-2.5%, lands 1.6%). Don't pay to buy points in basketball. College totals land on an integer close 2.2%, NBA
3.1%: no total key numbers.

## 5. Totals level and early season
- **Level vs the trailing 30-day league mean** (past games only): overs at the close lose 2-7% in every bucket,
  both leagues; nothing is near +EV (best NBA within ±2 pts of the mean: 52.8%, +0.8%, noise).
- **Early season (first 21 days):** college overs at the close 50.2%, -4.1% (n 5,948; 2026-27 to date: -5.6%,
  n 906); NBA 48.4%, -7.7%. The open -> close drift in the first 21 days is ~0 (college -0.02 pts, NBA -0.36).
  The 57-64%-a-night overs in early November 2026 (`2026-11-23-lotto-investigation.md`) were et-v1's slates
  on a few nights, not a market-wide over drift: across all 906 college games so far this season the close went
  under slightly more often.

## Caveats
- ESPN's closing line is one book's (DraftKings/ESPN BET) number at an unknown time near tip, not WH's; WH and
  Circa may shade heavy favorites differently. ESPN openers have no timestamp.
- Moneyline history is only at the ESPN close (the Odds API history pulled has no h2h market), so the FLB
  can't be checked at WH or at the night-before time the owner bets.
- Per-leg ROI multiplies across a parlay only if legs are independent and the book prices the parlay as the
  product of leg prices; same-game and correlated legs are another investigator's angle.
- 26-27 to date is small (NBA 281 games, college 1,211) and early-season.

## Next
1. If the owner wants ML legs: pull Odds API **historical h2h** for college at -1@21:00 and 0@09:00 (WH, Circa
   isn't in the API) for 2023-24..2025-26 to check the FLB at WH's price and time. Cost: h2h for 1 region is 10
   credits per snapshot -> 2 snapshots x ~150 game days x 3 seasons ~ 9K credits (owner's own key; ~22K
   left before ~Dec 23). A cheaper first step: 1 snapshot (21:00) for 2025-26 only, ~1.5K.
2. Log heavy-favorite ML legs (<= -500) in the moon ledger as a tracked leg type and compare forward ROI to
   the -1% to -2% expected here; no stake change.
3. Nothing here justifies a new betting rule. If anything is pre-registered, it is "college ML favorites
   <= -500 at WH lose less than 2.5% per leg" as a pricing check, not an edge.
