# Parlay legs: a combined walk-forward meta-model vs the market (2026-11-29, exploratory)

**Question.** Does a model that combines every pre-bet signal (DS + MB numbers, line and price, book dispersion,
pre-bet line move, team to-date form, rest, early season) pick parlay legs (college + NBA, spreads + totals) better
than the market's no-vig probability, out of sample? Does a "top-3 most confident legs" ticket beat random legs?

**Answer. No model beats the market out of sample.** Pooled over the seasons where the config was chosen on
training data, the model's log loss is equal to or worse than the no-vig market in all 7 bet sets (differences
+0.00007 to +0.0019 nats; one CI excludes zero, on the bad side). Training-season validation agreed: the best of
6 configs beat the market's inner log loss in only 4 of 15 selections. The chosen margin rule mostly places no
bets, and where it bets it loses at the night-before line. **The one lead:** top-2/3 college legs per night win
slightly more often than random legs on the same nights (pooled p 0.01-0.06, 51-53% legs), but it fails in 2025-26
at the 21:00 line, the ROI CIs cover zero, and it doesn't survive correction for 12 parlay tests. **Label: noise
for the meta-model and +EV selection; lead (weak) for top-k college legs vs random.**

## Data (all read-only; nothing fetched, no Odds API credits)
One row per game x market, oriented over / home; y = 1 if that side wins, pushes excluded from log loss.

| set | bet time and line | seasons (rows) |
|---|---|---|
| `cbb_tot_21` | WH (`williamhill_us`) totals, D-1 21:00 PT, tip >= T + 60 min | 2021-22..2025-26 (18,796; 16,293 in 2022-26 = et-v2 universe exactly) |
| `cbb_spr_21` | WH spreads, D-1 21:00 PT | same (18,817) |
| `nba_tot_21` | WH totals, D-1 21:00 PT (nt-v1 lines) | 2023-24..2025-26 (3,421) |
| `cbb_tot_c`, `cbb_spr_c` | ESPN closing line + price (warehouse snapshot), bet at tip | 2021-22..2025-26 (~26,700 each) |
| `nba_tot_c`, `nba_spr_c` | ESPN close | 2023-24..2025-26 (~3,940 each) |

- **Model numbers:** walk-forward reconstructions, the same as et-v2 / lotto studies (DS weekly refits, MB monthly;
  `predictions` holds only live 2026-27 rows, so no `created_at` cut is possible for history). College: DS + MB
  total and margin; NBA: DS v1.1 walk-forward (`wf_v1.1.json`) only; no MB NBA history.
- **Features (all known at T):** logit no-vig market p, line, DS/MB/avg edge, DS win-prob gap (spreads), team
  to-date total/margin edge and pace, to-date over / cover rates vs ESPN closes, games played, early (< 5 gp),
  rest (schedule), neutral, postseason, days into season, other books' median minus WH, book std, books quoting,
  pre-bet move (college totals 15:00 -> 21:00 median; close sets: ESPN opener -> close, 2023-24 on). Team stats use
  only games with tip + 4 h < T. Features are winsorized to training 1st-99th percentiles (a first run without this
  extrapolated a near-constant market feature and was discarded before any selection).

## Method
- **6 configs** per set: logistic regression C in {0.003, 0.03, 0.3}; HistGradientBoosting depth 2, lr 0.03, leaf
  300, l2 10, 100 or 300 iterations; and E = LR on [market, avg edge] only.
- **Walk-forward by season.** For test season S, train on all seasons < S. Config = lowest pooled inner walk-forward
  log loss inside the training seasons; margin over break-even from {0, .01, .02, .03, .05, .08} = best inner ROI
  with >= 150 bets, else no bets. That needs >= 2 training seasons: **selected** seasons are college 2023-24..2025-26
  and NBA 2025-26. College 2022-23 and NBA 2024-25 use a fixed default (LR C=0.03, margin .03), labeled "default".
- ROI at the side's own price; 95% CIs are night-clustered bootstrap (2,000). Parlays: per night, one leg per game
  (the model's more likely side), top-k by model p, k in {2, 3, 4}; pushes drop a leg; compared with 500 random
  same-night tickets (random games, random side). 12 parlay tests (4 groups x 3 k) + 7 log-loss tests.

## Results: log loss vs the market (model - market, nats; < 0 = model better)
| set | season | config | ll model | ll market | diff [95% CI] | chosen-margin bets |
|---|---|---|---|---|---|---|
| cbb_tot_21 | 22-23 (default) | lr 0.03 | 0.6957 | 0.6932 | +0.0026 [-0.0004, +0.0057] | 1,124, 52.9%, +1.1% [-4.9, +6.9] |
| cbb_tot_21 | 23-24 | E | 0.6945 | 0.6931 | +0.0013 [-0.0007, +0.0032] | m .03: 407, 49.8%, -4.8% [-15.1, +5.8] |
| cbb_tot_21 | 24-25 | E | 0.6942 | 0.6932 | +0.0010 [-0.0002, +0.0023] | none |
| cbb_tot_21 | 25-26 | E | 0.6930 | 0.6931 | -0.0002 [-0.0010, +0.0006] | none |
| cbb_spr_21 | 22-23 (default) | lr 0.03 | 0.6968 | 0.6931 | +0.0037 [+0.0018, +0.0056] | 387, 47.9%, -8.4% |
| cbb_spr_21 | 23-24 / 24-25 / 25-26 | E | 0.6932 x3 | 0.6931 x3 | +0.0001 each | none |
| cbb_tot_c | 22-23 (default) | lr 0.03 | 0.6918 | 0.6931 | -0.0012 [-0.0031, +0.0006] | 482, 55.9%, +6.8% [-0.4, +14.4] |
| cbb_tot_c | 23-24 | lr 0.003 | 0.6944 | 0.6928 | +0.0016 [-0.0001, +0.0034] | m .03: 569, 46.0%, -11.1% [-18.3, -3.6] |
| cbb_tot_c | 24-25 / 25-26 | E | 0.6933 / 0.6936 | 0.6929 / 0.6932 | +0.0004 / +0.0005 | none |
| cbb_spr_c | 22-23 (default) | lr 0.03 | 0.6936 | 0.6932 | +0.0004 | 673, 55.3%, +5.4% [-2.2, +12.3] |
| cbb_spr_c | 23-24 | lr 0.003 | 0.6929 | 0.6930 | -0.0001 [-0.0016, +0.0013] | m .02: 517, 54.3%, +4.2% [-5.4, +13.6] |
| cbb_spr_c | 24-25 | lr 0.003 | 0.6939 | 0.6929 | +0.0011 [-0.0001, +0.0023] | m .03: 189, 54.0%, +3.8% [-7.3, +15.7] |
| cbb_spr_c | 25-26 | E | 0.6932 | 0.6932 | -0.0000 | m .02: 0 bets |
| nba_tot_21 | 24-25 (default) | lr 0.03 | 0.6978 | 0.6930 | +0.0047 [-0.0005, +0.0097] | 288, 50.7%, -3.3% |
| nba_tot_21 | 25-26 | lr 0.003 | 0.6953 | 0.6934 | +0.0019 [-0.0012, +0.0050] | none |
| nba_tot_c | 24-25 (default) / 25-26 | lr 0.03 / E | 0.6958 / 0.6929 | 0.6927 / 0.6928 | +0.0032 / +0.0001 | 187, -3.0% / none |
| nba_spr_c | 24-25 (default) / 25-26 | lr 0.03 / E | 0.6952 / 0.6931 | 0.6923 / 0.6927 | +0.0029 / +0.0003 | 254, -7.4% / none |

**Pooled, selected seasons:** cbb_tot_21 +0.0008 [-0.0001, +0.0017], bets 407 at -4.8%; cbb_spr_21 +0.0001, no
bets; cbb_tot_c +0.0008 [+0.0001, +0.0015] (worse than market), 569 bets at -11.1%; cbb_spr_c +0.0003
[-0.0004, +0.0010], **706 bets, 378-319-9, 54.2%, +4.1% [-3.7, +11.3]**; NBA (2025-26 only) no bets.

**Calibration:** the model is overconfident where it leans. Legs with model p >= 0.55 won 48-55% (e.g. cbb_tot_21
2023-24: 540 legs, p 0.560, won 50.7%; cbb_tot_c 2023-24: 631, 0.560, 51.3%). Inner selection kept falling back to
E, whose p sits within ~0.01 of the market: the data reward staying at the market.

## Results: top-k parlays (all test seasons pooled; default seasons included)
| group | k | tickets | hits | market exp | model exp | random (p) | ROI | random ROI (95% band) |
|---|---|---|---|---|---|---|---|---|
| college 21:00 (tot + spr) | 2 | 556 | 162 | 143.7 | 174.8 | 142.3 (0.022) | +3.5% | -9.3% (-22, +3) |
| college 21:00 | 3 | 535 | 82 | 69.8 | 93.0 | 69.6 (0.064) | +2.7% | -13.4% (-34, +5) |
| college 21:00 | 4 | 526 | 43 | 34.8 | 50.5 | 34.3 (0.092) | +0.4% | -18.2% (-45, +10) |
| college close | 2 | 578 | 170 | 150.4 | 180.9 | 146.0 (0.014) | +3.4% | -9.9% (-23, +3) |
| college close | 3 | 559 | 87 | 73.8 | 96.6 | 71.1 (0.034) | +4.4% | -14.5% (-33, +6) |
| college close | 4 | 555 | 45 | 37.4 | 52.9 | 35.8 (0.060) | +2.4% | -18.0% (-42, +9) |
| NBA 21:00 (totals) | 3 | 314 | 32 | 40.7 | 51.9 | 40.4 (0.94) | -31.6% | -12.7% |
| NBA close (tot + spr) | 3 | 333 | 49 | 44.3 | 55.2 | 41.8 (0.14) | -3.4% | -14.7% |
| NBA close | 4 | 305 | 28 | 20.6 | 27.4 | 19.0 (0.026) | +13.4% | -20.0% |

- **College 21:00 top-3 by season** (hits vs random): 2022-23 18 vs 17.0; 2023-24 25 vs 17.6; 2024-25 24 vs 17.3;
  **2025-26 15 vs 17.7** (ROI -4%, +23%, +21%, -29%). Close top-3: 28/17.5, 22/17.9, **15/18.2**, 22/17.4.
- Top legs win 51-53% (vs 50% random), which is why tickets beat random; the model's own "expected hits" overshoot
  observed by 10-15% (overconfidence again). No group's ROI CI excludes the random band's upper end.
- With 12 parlay tests the smallest p (0.014) is 0.17 after Bonferroni. NBA 21:00 top-k is clearly worse than random.

## Caveats
- One bet-time per set; the close sets assume betting at ESPN's closing number and price, which is optimistic
  (moves after the bet are not available to us anyway). ESPN opener posting time is unknown, so the opener is used
  only in the close sets.
- NBA has 3 seasons, so only 2025-26 is a selected test season (1,315 games); NBA totals at 21:00 lack a pre-bet
  move (no 15:00 D-1 snapshot) and NBA has no MB history.
- DS/MB are walk-forward reconstructions, not the live daily refits; the live models may be slightly sharper.
- Top-k overlaps with et-v1's biggest-edge legs (et-v2 C2: 55.6%, n 226, failed) and the 2026-11-23 lotto study;
  this is not independent evidence.
- 6 configs x 7 sets x up to 4 seasons were fit; selection used training seasons only, but the feature list and the
  winsorizing fix were set by me before any test-season number, not pre-registered.

## Next
1. Don't build a meta-model pick list; the market's no-vig number is the better leg probability for these sets.
2. If the owner wants the top-k idea tested properly: pre-register "college top-3 by |avg edge| per night at the
   WH 21:00 line beats random same-night legs" (leg win > 50%, one-sided) on forward data; ~1 season for power.
3. Data that would help most: (a) NBA D-1 15:00 totals + spreads and 21:00 spreads, 3 seasons (~636 game days,
   as in the nt-v1 pull; historical costs 10 credits per market per snapshot): 21:00 spreads ~6.4K credits, adding
   15:00 totals + spreads ~19K more; the owner's key has ~22K left, so the 21:00 spreads first. (b) ManualBets NBA
   walk-forward predictions (free, compute only; ManualBets is read-only, so run on copies outside it, with the
   owner's OK).

## Files
- Module: `src/deepsports/analysis/leg_meta.py` (prices, no-vig, grading, `TeamToDate`, `Clip`, walk-forward with
  inner selection, margin choice, clustered CIs, top-k tickets); tests `tests/test_leg_meta.py`.
- Scripts and outputs: `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/meta-model/`
  (`run.sh` -> `m1_build.py` -> `legs.json`; `m2_model.py` -> `results.json`, `preds.json`, `m2_model.out`;
  `m3_pool.py` -> `m3_pool.out`). Inputs: the warehouse snapshot (read-only), et-v2 / lotto / nt-v1 line and model
  files under `/Volumes/ExFATStorag/DeepSports/work/`.
