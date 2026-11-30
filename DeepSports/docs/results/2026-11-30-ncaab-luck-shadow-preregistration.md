# Pre-registration: `ncaab-v1.1luck` / `et-v1-luck` live shadow test (2026-11-30)

Written and committed before any live `ncaab-v1.1luck` row or `et-v1-luck` bet exists. Watch-only: nothing here
is displayed, used for picks, or changes `ncaab-v1`, et-v1, et-v1-alt or their records. Owner approval:
2026-11-29 (shadow version, same pattern as `ncaab-v1.1alt`). Backtest: `2026-11-30-ncaab-luck-shadow-backtest.md`.

## What runs
- **Version `ncaab-v1.1luck`** (hidden, `config.HIDDEN_MODEL_VERSIONS`): `ncaab-v1` exactly (frozen
  `models/ncaab_v1/config.json`, pinned by SHA-256 in `models/ncaab_v1_1luck/config.json`; same rows, gate,
  win and margin models) with `luck_tot` (`analysis/luck_features.py`) appended to the total model only.
  Predicted by `tools/scheduled-sync.sh` (08:00, 14:00) after the altitude shadow, non-fatal.
- **Shadow rule `et-v1-luck`**: et-v1's rule with the `ncaab-v1.1luck` total where et-v1 uses `ncaab-v1`
  (`ncaab-v1-early` games unchanged; missing or > 1 h stale luck row -> the v1 number). Logged by the same
  21:00 `early-totals log` run after et-v1 and et-v1-alt, to `reports/early-totals/luck/`. Same MB export, WH
  lines, prices and timing as et-v1.

## Metrics (all on 2026-27 college games, game day <= 2027-03-08)
1. **Primary A, totals:** paired total MAE, `ncaab-v1.1luck` minus `ncaab-v1`, on every graded game with both
   versions (latest pre-tip row of each, `prediction_results`), day-clustered 95% CI. Pass: difference <= 0.
2. **Primary B, bets:** on paired nights (game days with an `et-v1-luck` run row that isn't busy/error), units
   of et-v1-luck minus et-v1 on the bets where the two differ (a bet in one log only, or opposite sides), at
   the logged WH price; plus each rule's record and ROI on those nights. Pass: difference >= 0 units.
3. **Secondary (reported, not in the pass rule):** slope of (actual - model total) on game luck for each version
   (target: closer to 0 than v1's; the backtest says it overshoots to about +0.04); CLV of both rules.

## Verdict
- **Date:** after game day 2027-03-08 (`early-totals grade --luck` shows "collecting" until then). No early stop
  and no peeking rule: interim `grade --luck` output is descriptive only.
- **PASS** = A and B both pass. A pass makes `ncaab-v1.1luck` a candidate for the next DS college version; that
  is an owner decision, taken only after et-v1's own 300-bet verdict. **FAIL** = anything else: drop the
  shadow (stop predicting it; the feature module and tests stay).
- Expected size: ~4,000-5,000 graded games with both versions (MAE CI about +-0.02, so A mostly tests "not
  worse") and ~1,000 et-v1 bets with ~10-15% differing (~100-150 differing bets: B can rule out a clear harm,
  not confirm a small gain).

## Choices fixed now
- `luck_tot` only (not the 3P/FT split), unshrunk, as backtested; the over-correction is not tuned away.
- Missing luck (a team with < 5 boxed games) -> imputed mean, as in the backtest; the v1 gate (>= 5 games)
  already excludes most of these.
- Deviations from this document go in an Amendment section below, dated, before the verdict.

## Amendments
(none)
