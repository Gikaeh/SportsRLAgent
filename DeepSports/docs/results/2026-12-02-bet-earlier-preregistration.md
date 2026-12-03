# Pre-registration: does betting et-v1 earlier (18:00 PT at William Hill) beat betting it at 21:00?

Written 2026-12-02 (about 15:30 PT), **before** any outcome, ROI, CLV, win rate or line-move direction was computed
for this question on 2025-26 or 2026-27. Only counts (games, quotes, picks, overlaps) were computed to size the
test; they are in "Counts used for sizing" below. Every rule, threshold and pass test below is fixed now. Changes
go in dated "Amendment" sections at the end (what, why, and whether any outcome had been seen), never by editing
the text above them.

Watch-only research. Nothing here places, sizes or automates a bet; humans place every bet (root `AGENTS.md`
rule 1). **et-v1 is unchanged and frozen** (`2026-11-15-early-totals-preregistration.md` + its 2026-11-16
amendment): its 21:00 log, files and 300-bet verdict go on as before. ManualBets, `logs/**` and the frozen models
are not touched.

## Why
- **The lead (exploratory, found by looking):** et-v1's cell (C0 = DS and MB edges > 0 on one side, average
  >= 4.0) loses at the 21:00 PT WH line (-4.5% pooled 2022-23 to 2024-25, 2,510 bets) but does better on the
  same kind of picks at the 15:00 PT D-1 lines (`2026-12-02-ratings-edge-extended-results.md`, "Exploratory"):
  - 15:00 book (WH, else DraftKings, else FanDuel): +0.3% (n 1,910, p 0.46);
  - best of 10 books at 15:00: +1.3% (n 2,129, p 0.27; overs +5.9%, unders -7.6%).
- **The same story elsewhere:** et-v2 (`2026-11-23-et-v2-results.md`) found every rule has positive CLV from
  21:00 and still loses at 21:00. The momentum leads (C4/K2, and the factor scan's "move with us 15:00 to 21:00")
  say the market takes part of the models' edge before 21:00.
- **None of it is significant, and it was found post hoc.** A clean test needs fixed rules and data that did
  not exist when the lead was found.

## The question, in the owner's terms
If the owner bets the et-v1 picks **at William Hill as soon as WH's line is up (18:00 PT the night before)**
instead of at 21:00, does he get a better number, and does it turn into more units? And is et-v1 at the 18:00
line profitable on its own?

## What the owner can actually bet, and when (from the code and docs; nothing built)
**Books.** William Hill NV and Circa only (root docs and memory: a night-before pick must qualify at WH's line;
Circa only to improve a WH qualifier, small stakes). **Circa does not post tomorrow's college lines the night
before**: it posts them around 07:00 PT on game day (et-v1 pre-registration, caveats; `DECISIONS` 2026-11-14).
So the only book that can be bet earlier than 21:00 on D-1 is WH. DraftKings/FanDuel/offshore books (which
carried the 15:00 lead) cannot be bet from Nevada.

**(1) When tomorrow's et-v1 model numbers exist.**
- DS: the scheduled sync (`tools/scheduled-sync.sh`, launchd 08:00 and 14:00 every day) predicts
  `ncaab-v1` / `ncaab-v1-early` for the next 14 days. Nothing else writes college predictions until the next
  08:00 sync.
- MB: the ManualBets export (`.sync/manualbets-export.json`) is written by `tools/model-picks-daily.sh`, which
  runs after the 14:00 sync on weekdays and after the 08:00 sync on weekends.
- Live evidence (the 240 et-v1 bets in `reports/early-totals/bets.jsonl`, D = 2026-11-17 .. 12-02): every DS row
  has `ds_created_at` 14:01-14:02 PT on D-1; MB `mb_created_at` is 14:01-14:03 PT on weekdays and 08:03-08:05 PT on
  weekends.
- **So the exact inputs et-v1 uses at 21:00 exist by about 14:05 PT on D-1 every day.** The model side does not
  limit the bet time. (Before 14:00 the 08:00 numbers exist but are overwritten at 14:00, so any T before 14:05
  would need its own freeze.)
- `momentum-freeze` (`tools/oddsapi-live.sh` at the 18:30, 19:00 and 19:30 slots) copies the DS rows (with
  `created_at`) and the MB export into `reports/momentum-forward/frozen/<D>/<HHMM>/`. Rows with
  `created_at` <= 18:00 in those copies are provably the 18:00 inputs.

**(2) Which early WH/Circa lines we capture, and when.**
- **The Odds API live capture** (`odds-api-history live`, owner's key; launchd 09:00 and every 30 min
  12:00-21:30 PT): college totals from 10 books including `williamhill_us` (Caesars' out-of-state feed, the
  stand-in for WH NV), every upcoming event, so tomorrow's games are included. It stops after 2026-12-24 or under
  2,000 credits. It is the only timestamped WH source at arbitrary times.
- **OddsPapi `books grab`** (Caesars feed for WH, plus Circa): the day grab at about 14:04 weekdays / 08:06
  weekends covers today's games; `books grab --early` at 21:00 writes tomorrow's Caesars lines
  (`books/williamhill/early/<D>.json`). There is no OddsPapi grab of tomorrow's lines before 21:00. Free tier:
  250 requests a month, ~90 used.
- **The owner's WH screenshots** ("Tomorrow (opening)" on the `/circa` page): uploaded between about 15:20 and
  21:00 PT (`book_read_at` 15:58-21:00 on the live bets, mostly 18:00-20:30). They have no fixed time, so they
  cannot be the timed instrument.
- **Circa:** nothing for tomorrow's college games before 21:00 (posts ~07:00 on D).

**(3) When WH actually posts tomorrow's college totals.**

| source | 15:00 PT D-1 | 18:00 PT D-1 | 21:00 PT D-1 |
|---|---|---|---|
| History 2025-26, share of D1 games with a `williamhill_us` total (`2026-11-23-et-v2-sanity.md`) | 13.5% | 58.7% | 65.0% |
| History 2024-25 (ratings-edge Amendment 1: WH quoted only 257 games at 15:00) | 4.4% | 60.6% | 68.6% |
| Live 2026-27, D = 11-24 .. 12-02 (9 nights, 431 D1 games; counts below) | 31% | 70% | 89% |
| Live: et-v1's own 21:00 bets with a WH feed quote at that time (143 bets) | 30% | 75% | 94% |

WH posts most of tomorrow's totals between 15:00 and 18:00 PT. By 18:00 it quotes about 70% of games and three
quarters of what et-v1 bets at 21:00. At 15:00 it quotes about 30% live and 4-14% in the last two seasons.

### Chosen bet time and source
- **T = 18:00 PT on D-1, at William Hill**, measured by the `williamhill_us` total in The Odds API's 18:00 capture.
  This is the earliest time when WH quotes most games. It sits at the start of the owner's usual 18:00-20:00 WH
  window, and the history has a matching snapshot (-1@18:00) for Part A.
- **15:00 is reported, not tested.** At 15:00, WH covers too few games for a test that ends this season (about
  5 picks a night live, 195 in all of 2025-26). The 15:00 lead came mostly from DraftKings/FanDuel, which the
  owner cannot bet.
- **Caveat stated now:** WH at 18:00 is a weaker version of the 15:00 lead. If the market's move toward the
  models happens mostly before 18:00, this test can fail while the 15:00 lead is still real (for books the owner
  doesn't have).

## Part A: held-out retrospective (2025-26). Audit result: compromised
**Audit:** which 2025-26 outcomes have already been seen at a line earlier than 21:00, or that bear on the
T-vs-21:00 comparison? Docs checked: et-v2 pre-registration, sanity and results; ratings-edge pre-registration
and results; Torvik results; the factor scans (history and live); the momentum forward pre-registration; the
parlay studies (market-behavior, softline, meta-model); overs-vs-unders; lotto. Also the work outputs under
`/Volumes/ExFATStorag/DeepSports/work/` and `reports/research/`.
- **et-v1 was found and tuned on 2025-26 against an earlier line.** Its cell won 56.8% (ROI +8.3%, n 1,574)
  against the 2025-26 **ESPN opener** and 53.4% against the close (`2026-11-15-early-totals-preregistration.md`,
  "Why"; `work/improve-2026-11-14/timing_study`). "et-v1 does better at an earlier line in 2025-26" is the fact the
  rule was selected on.
- **et-v2 results, 2025-26 at 21:00:**
  - C0 at WH is -2.5% (960 bets), and C0 at DraftKings is +3.8%;
  - C4 (C0 + a 15:00 -> 21:00 move toward the pick, graded at 21:00) is -2.5% (288), K2 -0.8% (180);
  - C0's CLV from 21:00 is +0.72.
- **The factor scan** (`2026-11-28-et-v1-factors-history.md`) shows 2025-26 C0 at the 21:00 WH line split by the
  15:00 -> 21:00 move:
  - "with us" +8.2%;
  - "against" -8.2%;
  - "skip against, need a 15:00 line" +4.3%.

  How a pick's result depends on its pre-21:00 move is the main thing a T-vs-21:00 paired comparison measures.
- **Not computed anywhere:** C0 graded at the 2025-26 15:00 or 18:00 line. The ratings-edge exploratory table
  stops at 2024-25: `score.out` has seasons 2023-2025 only, since 2025-26 has no Torvik data. The parlay studies
  used 2025-26 15:00/18:00 lines only for market-wide rules, not for C0.

**Finding: the held-out part is compromised.** The exact statistic is new, but 2025-26 is et-v1's tuning season,
selected on an earlier line, and the season's move-by-outcome pattern for C0 has been seen. **Part A is
descriptive only. It has no pass/fail role, and the verdict rests on Part B.** It is still pre-specified here, so
it can't be tuned:
- **A1:** C0 picks at WH's -1@18:00 line (`base_side(DS, MB, L_18)`), paired with WH at -1@21:00 for the same
  side (853 paired picks).
- **A2:** C0 picks at the 15:00 book (WH, else DraftKings, else FanDuel; ratings-edge Amendment 1), paired with WH
  at -1@21:00 (669 paired picks). This pair mixes book and time.
- **A3:** C0 picks at WH's -1@15:00 line, paired with WH at -1@21:00 (194 paired picks).
- **Inputs:** the et-v2 inputs unchanged (`work/et-v2-2026-11-23/scoring/lines.json`, `models.json`, its
  universe filter with season = 2026). Outcomes come from the warehouse copy (final total, ESPN close). Part B's
  metrics follow.
- **Pre-stated reading:** if A1's mean line gain or mean paired units are <= 0, the Part B verdict note will
  flag a contradiction with the lead. A positive A1 adds nothing: it is what the selection would produce.
- **Timing:** Part A may be scored any time after this commit. Its result cannot change Part B, which is fixed
  here.

## Part B: forward watch-only test (2026-27)
### Nights and games
- **Night D-1, game day D** (ESPN date, US/Eastern). **First counted night: D = 2026-12-03**, the first whose T
  (18:00 PT on 2026-12-02) comes after this commit. Nights D <= 2026-12-02 are excluded: their et-v1 bets are
  already graded live.
- **Games:** D1 `ncaab`, both teams `listed`, season type 2 or 3, not postponed or canceled, tip >= 21:00 PT on
  D-1 + 60 min. With that cutoff, both T and 21:00 are bettable for every game.

### Lines (the instrument)
- **T line L_T, price P_T:** the `williamhill_us` total and that side's own price in the Odds API capture of
  18:00 PT on D-1, taken in the [18:00, 18:10] window; else the 17:30 capture (flagged); else the night is out.
  Quote validity is `momentum_forward.valid_quotes` (commence after the capture, total 100-220, equal over/under
  points, book `last_update` <= capture time). Event matching is `et_v2_lines.match_event`.
- **21:00 line L_21, price P_21:** the same book and side in the 21:00 capture ([21:00, 21:10]); else 21:30, else
  20:30 (flagged).
- **Same instrument at both ends.** A pair always uses one source at T and at 21:00, never one source at T and
  another at 21:00.
- **After the Odds API capture stops** (after 2026-12-24 or under 2,000 credits), Part B continues only if one
  of these exists. Each is the owner's call (build steps below):
  - (a) a renewed Odds API key, which keeps the same instrument;
  - (b) an 18:00 OddsPapi Caesars grab of tomorrow's lines, paired with the existing 21:00
    `books grab --early` file (segment "oddspapi", reported separately and pooled).
  Without either, Part B ends at the last Odds API night and is judged on what it has.
- Missing price -> -110.

### Model inputs at T
- **DS:** `momentum_forward.pick_ds` on the frozen DS rows for D: `ncaab-v1` if its row has `created_at` <= T,
  else `ncaab-v1-early` likewise. Folder order is 1830, then 1900, then 1930, else the T-time log (build step 2).
- **MB:** the frozen export, fresh at T (`created_at` <= T, age <= 36 h; `momentum_forward.mb_totals`).
- If no copy can show the input as of T, the night is out. This is the leak guard: the T decision uses nothing
  made after T.

### Which picks count, and the book rule
- **The et-v1 rule, exactly as frozen, applied at T:** bet the side where both the DS edge and the MB edge
  against L_T are > 0 and their average is >= 4.0 (`et_v2_score.base_side`), one side per game, at WH.
- **Qualification is at the T line, not at 21:00.** A bet placed at T can only use what is known at T.
  Qualifying at 21:00 would use the later line to pick the earlier bet (look-ahead), and it would drop exactly
  the picks whose line moved against us after T.
- **Book rule:** WH only, at both ends. Circa plays no part: it has no line for tomorrow before 21:00. The
  owner's standing rule (qualify at WH; Circa only to improve a WH qualifier, small stakes) is unchanged.

### Hypotheses (two decisions, kept apart; overs and unders are splits, not rules)
| id | claim | bets | primary statistic |
|---|---|---|---|
| **H1 (primary, paired timing)** | the same picks are worth more at T than at 21:00 | T picks with a WH quote for the same side at 21:00 | (i) line gain g = `toward(side, L_T, L_21)`, positive when the T line is better for the pick (over: L_21 - L_T; under: L_T - L_21); (ii) paired units d = u(L_T, P_T) - u(L_21, P_21), 1 unit each, push 0 |
| **H2 (standalone)** | et-v1 at the T line is profitable on its own | every T pick (with or without a 21:00 quote) | ROI at L_T, P_T |

### Pass bar (fixed now; day-clustered bootstrap, clusters = D, 10,000 resamples, seed 0)
- **H1 PASS** needs all three:
  1. n_paired >= 500;
  2. the mean line gain g has a 95% CI lower bound > 0;
  3. the mean paired units d is > 0.

  d's 95% CI and one-sided p (the share of resamples with mean d <= 0) are reported. If that p is < 0.05 as
  well, the result is labeled "units confirmed".
- **H1 REVERSED:** the 95% CI upper bound of g is < 0. Later is better.
- **H1 INCONCLUSIVE:** anything else, or n_paired < 500. The label is "inconclusive (underpowered)" when n is
  short.
- **H2 PASS** needs all three:
  1. n >= 500;
  2. one-sided p (the share of resamples with ROI <= 0) < 0.05;
  3. ROI > 0 in both date halves. The halves split at the night boundary closest to n/2, as in the momentum
     test.
- **Why these bars:** in 2022-23 to 2024-25 (lines only, absolute size, no direction), WH's line moved between
  18:00 and 21:00 on 45% of C0 picks, by 0.43 points on average. At ~0.030 of results per point, only ~1.3% of
  paired picks would grade differently. So d is noisy: SD about 0.22 units a pick, SE about 0.009 at n 700 with
  a cluster design effect of 1.2. That detects about +2% ROI-equivalent. g is far more precise, so it carries
  the sign test, and d must agree in sign. H2 at n 700 detects only a large edge (~+10% ROI). It is expected to
  be inconclusive unless something big is there.
- H1 and H2 answer different decisions (when to bet; whether to bet), so no correction is shared between them.

### Sample size, verdict date, no early stopping
- **Expected volume:**
  - Live, D = 11-24 .. 12-02: 104 T picks on 9 nights (11.6 a night, Thanksgiving events included).
  - 2025-26 history (C0 at WH 18:00 with a 21:00 quote): 95 picks for D = 12-04 .. 12-24 and 560 for D = 12-25
    .. 03-14.
  - The live models make more picks than the walk-forward ones did.
  - Expected n_paired: about 150-250 in the Odds API segment alone (to ~D = 12-24), and 650-1,100 by
    2027-03-14 if collection continues.
- **Verdict (one look):** on all nights D = 2026-12-03 .. **2027-03-14** (Selection Sunday), once every game is
  final or 48 h past tip ("no result").
  - If n_paired < 500 then, extend **once** to D <= 2027-04-05 (the national final) with the same rules, and
    judge there whatever n is.
  - If collection stops for good earlier, judge at the last night with data.
- **No interim results.** Before the verdict, only coverage is computed: nights, T capture and fallbacks,
  frozen inputs, pick counts, paired counts, overs/unders counts. No g, d, ROI, CLV or win rate is computed. No
  early stop, no rule changes.

### Reported with the verdict (not pass/fail)
- **Per hypothesis:** n, W-L-P at T and at 21:00, win % and break-even at each, ROI at each, mean g with 95% CI and
  the share of g > 0 / = 0 / < 0, mean d with 95% CI, price-only effects (the implied-probability difference), and
  CLV of each line to the ESPN close.
- **Splits:** over and under separately (the lead was overs-heavy; these are splits, not rules), Nov-Dec vs Jan
  on, segment (Odds API vs OddsPapi), and the T capture vs its fallbacks.
- **The policy comparison:**
  - "bet et-v1 at T" (H2's picks) vs "bet et-v1 at 21:00" (et-v1 at the 21:00 feed line on the same nights),
    units per night;
  - the T picks that would not qualify at 21:00, and the 21:00 picks with no WH quote at T (they would still be
    bet at 21:00).
- **The 15:00 subset:** T picks with a WH quote at the 15:00 capture, graded at 15:00 vs 21:00. Descriptive
  only.
- **The owner's real number:** et-v1's official 21:00 line (screenshot first, `line_source`) vs L_T on the
  shared games. Descriptive.
- **Cross-reference:** the momentum test's REF arm (et-v1 at 19:00 WH) covers the same nights and stays
  separate. Neither test's alpha or verdict depends on the other.

### What each result means for the owner's practice
- **H1 PASS:** WH's 18:00 number is better on average for the same picks. Recommend that, *if* the owner bets
  et-v1 picks, he places the ones that qualify at WH's 18:00 line at about 18:00. Games WH hasn't posted by then
  wait for 21:00 as now.
  - This does not make et-v1 profitable. Whether to bet et-v1 at all still follows its own 300-bet verdict and H2.
  - Any 18:00 pick message is a new, owner-approved, watch-only addition. et-v1's 21:00 log is not changed.
- **H1 PASS and H2 PASS:** the first evidence of a profitable cell the owner can bet. Propose a new
  pre-registered rule version (et-v1 at 18:00 WH) with its own forward verdict. Real money stays the owner's
  decision.
- **H1 REVERSED:** later is better. Keep betting at 21:00 or later, and drop the bet-earlier lead.
- **H1 INCONCLUSIVE:** no change in practice. The lead stays unproven, and the same nights are never re-tested
  with a changed rule.
- **H2 PASS without H1:** et-v1 looks profitable at 18:00 but timing adds nothing measurable. Report it next to
  et-v1's own verdict, with no timing change.
- **Never on any result:** a change to et-v1, its thresholds or its 21:00 log; a bet placed by software.

## Counts used for sizing (no outcomes)
Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/work/bet-earlier-2026-12-02/` (`c1_hist_counts`,
`c2_live_counts`, `c3_move_sizes`, `c4_window_counts`, `.py` + `.out`). They read lines, model numbers, the
schedule and `bets.jsonl`, which holds no results. No score, close, ROI, CLV, win rate or move direction was
computed.

**History, C0 picks (et-v2 universe; seasons by start year; 2025-26 is held out):**

| season | universe | WH quote at 21:00 | C0 at WH 21:00 | C0 at WH 18:00 (paired with a 21:00 quote; also C0 at 21:00) | C0 at WH 15:00 (paired) | C0 at the 15:00 book (paired) |
|---|---|---|---|---|---|---|
| 2022-23 | 5,549 | 3,940 | 669 | 519 (519; 448) | 226 (226) | 307 (284) |
| 2023-24 | 5,610 | 4,799 | 1,069 | 783 (779; 691) | 642 (641) | 909 (834) |
| 2024-25 | 5,642 | 3,881 | 772 | 704 (701; 625) | 47 (47) | 694 (505) |
| **2025-26** | 5,633 | 3,673 | 960 | **855 (853; 724)** | 195 (194) | 813 (669) |

- 2025-26 C0 at WH 18:00 by side: 390 over, 465 under.
- C0 at 21:00 reproduces et-v2's counts (960 in 2025-26), and C0 at the 15:00 book reproduces the ratings-edge
  counts (307 / 909 / 694).

**Live 2026-27, D = 2026-11-24 .. 12-02** (9 nights, Odds API `williamhill_us`, frozen 19:00 inputs whose
`created_at` is ~14:01, so valid from the 14:30 slot on):

| slot (PT, D-1) | games eligible | WH quoted | C0 picks at WH's slot line (over/under) | of which et-v1 bet the same side at 21:00 | et-v1 21:00 bets (143) with a WH quote at the slot |
|---|---|---|---|---|---|
| 15:00 | 431 | 135 | 46 (19/27) | 37 | 43 |
| 16:00 | 431 | 194 | 62 (28/34) | 57 | 67 |
| 17:00 | 431 | 246 | 77 (39/38) | 71 | 82 |
| **18:00** | 431 | **302** | **104 (54/50)** | 94 | **107** |
| 19:00 | 431 | 354 | 131 (71/60) | 119 | 127 |
| 21:00 | 428 | 382 | 136 (80/56) | 122 | 135 |

Before 14:30 no slot has picks, because the inputs are rewritten at 14:01. WH quotes 12 games at 09:00 and 93
at 14:00.

**Power inputs (2022-23 to 2024-25, lines only, absolute size):**
- 18:00 -> 21:00: the WH line differs on 44.5% of 1,999 paired C0 picks, mean |move| 0.43 pts.
- 15:00 -> 21:00: it differs on 58% of 914 picks, mean |move| 0.61 pts.

## Build steps (proposals for the owner; none done)
1. **Grading module + CLI** (data-analyst): `analysis/bet_earlier.py` holds the pairing, g, d, ROI, bootstrap and
   verdict as pure functions with tests. It reuses `momentum_forward` (captures, quotes, `pick_ds`, `mb_totals`)
   and `et_v2_score` (`base_side`, `toward`, grading). `deepsports bet-earlier status` prints counts only;
   `grade` appends results; `--verdict` refuses before the verdict condition. Part A is a script under `tools/`.
   Needed for the verdict, not for collection: the captures and freezes already hold everything for Odds API
   nights.
2. **A write-once T log** (data-engineer): at the 18:00 slot, after the capture, append the T picks (game, side,
   L_T, P_T, DS/MB numbers with `created_at`, capture time) to `reports/bet-earlier/picks.jsonl`, append-only,
   first row per game wins. This proves the picks existed before 21:00 and keeps the inputs if the momentum
   freeze stops. Optional: also add an `1800` slot to `momentum-freeze`. Watch-only: no Discord message unless the
   owner asks for one.
3. **Continuation after the Odds API credits run out** (owner's call; it fits the momentum test's continuation
   decision, due 2026-12-16):
   - (a) a renewed Odds API key, the same instrument; or
   - (b) an 18:00 OddsPapi Caesars grab of tomorrow's lines, written to its own file (e.g.
     `books/williamhill/early-1800/<D>.json`) so et-v1's 21:00 file is untouched. It costs ~30 requests a month,
     about ~150 of 250 with everything else.

   Without (a) or (b), Part B is likely "inconclusive (underpowered)" at about 150-250 paired picks.
4. **Optional, owner's habit:** WH screenshots at about 18:00 would let the descriptive "owner's real number" check
   cover WH NV itself, not only Caesars' feed.

## Caveats known now
- **`williamhill_us` is Caesars' out-of-state feed.** It stands in for WH NV. WH NV may post or move at
  different times. The owner's screenshots are the only WH NV evidence, and they have no fixed time.
- **18:00 is not where the lead was found** (15:00, mostly DraftKings/FanDuel/offshore). A fail at 18:00 does not
  rule out an edge at books the owner can't use.
- **Live picks overlap et-v1.** About 90% of the 18:00 picks are also et-v1 21:00 bets on the same side. H1 is
  about timing for nearly the same bets, so it cannot be read as a separate edge.
- **Part A is compromised** (audit above) and carries no evidence weight.
- **The inputs depend on the 14:00 sync and the export.** On nights when they run late, the night is out, never
  back-filled.

## Commit record
This document is committed before any outcome for this question was computed. The commit hash is recorded in
`docs/DECISIONS.md` (2026-12-02, bet-earlier entry) and in the first amendment, if any.
