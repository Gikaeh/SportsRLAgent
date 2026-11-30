# Pre-registration: forward test of the parlay-leg leads (F1-F4)

Written 2026-11-29 (about 20:30 PT), **before any game of the counted period (D >= 2026-12-01) has a line or
outcome**. Every rule below is fixed now. Changes go in dated "Amendment" sections at the end (what, why, and
whether any outcome had been seen), never by editing the text above. Watch-only research: nothing here places,
sizes or automates a bet (root AGENTS.md rule 1). et-v1, the momentum test and lotto-v2 are not changed.

## Why
The 2026-11-29 parlay investigation (seven studies, ~1,500 tests; `2026-11-29-parlay-*.md`) found one solid
leg type and three leads. Each was found on the same seasons it was checked on, so it must be tested on games
that had not been played when it was found.

| id | rule (from) | history |
|---|---|---|
| F1 | college over at a venue >= 1,200 m (`-situational.md`, CT4) | 1,243 games, 56.0%, +6.9% at the close, + in 5/5 seasons; 26-19 live |
| F2 | NBA: back the team with a rest edge >= 2 days ATS (`-situational.md`, N05) | 547, 56.3%, +7.4% at the close, + in 5/5; 15-18 live |
| F3 | college total where Circa's number is >= 1 point better than Pinnacle's (`-softline.md`) | 14 bets, 10-4 (5 days only) |
| F4 | et-v1 legs where shooting luck disagrees lose (`-form.md`, item 2) | disagree 624, -5.1%, - in 4/4; agree 589, +2.8% |

## Counted period and data
- **Games:** D (ESPN game date, Eastern) from **2026-12-01** to **2027-03-08** (college, end of the regular
  season's last full week) and **2027-04-11** (NBA regular season). Postseason games are excluded.
- All inputs below are history that is kept (warehouse, ESPN closing snapshots, book files, Odds API captures),
  so the grading code may be built later, but it must implement this text and may not look at outcomes to do so.
- **Close** = the latest `odds_snapshots` row with `source='closing'` for the game (warehouse, read-only); its
  price if present, else -110. **Opener** = the `source='opening'` row (secondary only).
- **Finals:** `STATUS_FINAL`, home + away points. Pushes count 0 and stay in n.

## Rules (all inputs known before the bet)
- **F1:** both teams D1; venue elevation (`venues` via `games.venue_id`) >= 1,200 m; bet the **over** at the
  close. No other filter. Secondary (reported, not tested): >= 1,500 m; both teams' home venues >= 1,200 m; at
  the opener; at WH (`williamhill_us` 21:00 D-1 Odds API capture while it exists).
- **F2:** NBA; rest = days since the team's previous game minus 1 (0 = back-to-back), from the warehouse
  schedule; rest gap = rested team's rest minus opponent's rest >= 2 and the opponent's rest <= 2. Bet the
  rested team ATS at the close. Secondary: at the opener; gap exactly 2.
- **F3:** college totals. Circa line = the OddsPapi Circa grab file for D
  (`/Volumes/ExFATStorag/DeepSports/books/circa/<D>.json`, the grab used by the daily model-picks run);
  Pinnacle = `pinnacle` in the latest Odds API live capture at or before that grab's time. Bet the side where
  Circa is >= 1.0 point better (over: Circa total <= Pinnacle - 1; under: Circa >= Pinnacle + 1), graded at
  Circa's line and price (missing price -> -110). One side at most. F3 stops on the last day both sources exist
  (the Odds API live job ends about 2026-12-23 unless renewed); a short F3 is reported as inconclusive.
- **F4:** et-v1's logged bets (`reports/early-totals/bets.jsonl`, first row per game, its line and price).
  Luck = `shoot_luck_tot` of home + away at bet time, computed exactly as in
  `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/form/form_lib.py`
  (sha256 `ba7eb9c7f7af349b01fb8ddee4bd45b043504dabec0ff15cef2f3a8f86edd32c`; last 5 games vs a shrunk
  season-to-date norm, only games final before D). **Disagrees** = an over with luck >= +5.95, or an under with
  luck <= -4.20 (the discovery p80/p20); a team with < 5 games makes luck undefined (not disagree).
  Hypothesis: et-v1 legs **without** the disagreeing ones beat the disagreeing ones (ROI difference > 0).

## Test (one look)
- **Metric:** ROI = units / bets, 1 unit at the graded price. 95% CI by day-clustered bootstrap (10,000
  resamples, seed 0). One-sided p = share of resamples with ROI <= 0 (F4: with the difference <= 0).
- **Family:** Holm across F1-F4, family-wise alpha 0.05.
- **PASS:** Holm p < alpha AND the effect > 0 in both date halves (split at the night closest to n/2) AND
  n >= 100 (F4: >= 40 disagreeing legs). Otherwise FAIL, or "inconclusive (underpowered)" below those n.
- **Verdict date:** after the NBA regular season (D = 2027-04-11) for all four, using the periods above. No
  interim ROI; an interim status may show counts and coverage only.
- **Expected n:** F1 ~180, F2 ~80-110 (likely inconclusive), F3 ~40-60 if the live job stops Dec 23
  (inconclusive), F4 ~1,000 et-v1 legs with ~150 disagreeing. A realistic +5% edge needs thousands of bets; this
  test can only confirm a large one, and a fail below ~400 does not rule a small one out.

## What each outcome means
- **F1 passes:** propose altitude overs as a watch-only rule with its own log, then the owner decides.
- **F2 passes:** same for an NBA rest-edge rule.
- **F3 passes:** Circa vs Pinnacle is a line-shopping signal; a Pinnacle feed would be worth paying for.
- **F4 passes:** propose a "skip when luck disagrees" filter for et-v1 legs (and a luck feature for DS/MB).
- **Fail:** the lead is dropped; the same games are never re-tested with a changed rule.
- Until a verdict, the owner may use these as parlay preferences at their own discretion; that is not evidence.

## Build (data-analyst, before the verdict)
An importable grading module with tests (`analysis/parlay_forward.py`), `status` = counts and coverage only.

## Commit record
Pre-registration commit: `204b9f0531707f725ff00b641da732c556994829` (branch `research/parlay-edge-scan`, 2026-11-29 ~20:40 PT, before any D >= 2026-12-01 line or outcome existed).

## Amendment 1 (2026-11-29 ~22:00 PT): F2 and F3 aligned with the rules the studies tested
**Written before** any game of the counted period (D >= 2026-12-01) had a line or outcome; no F1-F4 result exists.
The grading build showed that two rules above, as worded, differ from the rules the studies actually tested, so
the forward test would have tested something else. Changed to match the studies exactly:
- **F2 (= study rule N05):** rest = days between the team's regular-season games on venue-local dates
  (back-to-back = 1). Bet the rested team ATS when min(rest, 4) - min(opponent rest, 4) >= 2 AND opponent
  rest <= 2. Replaces "days since the previous game minus 1" and "opponent's rest <= 2" (which allowed up to 3
  days between games and had no cap). One stated difference from N05's code: postponed or cancelled games do not
  count as games played (N05 counted them, about 4 a season).
- **F3 (= the soft-line study's Circa cell):** one Circa grab file per D (`books/circa/<D>.json`); its
  `grabbed_at` floored to the 30-minute UTC grid gives a slot, and Pinnacle's quote comes only from the Odds API
  live capture of that slot, used if its timestamp is within 30 min of the slot (it may be a few minutes after
  the grab). No fallback to an earlier capture: a day without that capture (e.g. weekend 08:05 grabs, no 08:00
  capture) has no F3 legs. Circa: over and under points equal, missing price -> -110. Pinnacle: game not started
  at the capture, total 100-220, both prices present, first event per game. College totals only. This method
  reproduces the study's 14 legs on 2026-11-23..27 (counts only).
Everything else, including the counted period, family, PASS rule and verdict date, is unchanged.

Amendment 1 commit: `6117c0e4f6370aee9522993153a48230da8bcf1a` (branch `research/parlay-forward-grading`, 2026-11-29 ~22:00 PT).
