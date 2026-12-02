# College 1H totals vs the spread at real book lines: results (2026-11-30)

Pre-registration: `2026-11-30-ncaab-1h-preregistration.md` (committed before the pull; one amendment on the
stopping rule, no threshold changed). Watch-only research.

**Question.** The 1H share of the college closing total rises with |spread| (0.468 at |s| < 4, 0.481 at
|s| >= 15; `2026-11-29-parlay-markets.md`). Do books already set the 1H total that way (Q1), and do big-spread
1H overs and close-game 1H unders win at the real 1H line and price (Q2)?

**Answer. Books price only about a quarter of the pattern, but the leftover does not beat William Hill's 1H
vig. Per the decision rule: stop. Don't buy the ~10K follow-up.**

## Data
- 340 college 2024-25 regular-season games (170 with ESPN closing |spread| < 4, 170 with >= 15), seeded random
  within strata, Odds API historical event odds `totals_h1` at 10 books, snapshot at tip - 60 min.
  Every snapshot was pre-tip and within 5 min of the request.
- WH 1H totals on 145/170 close (85%) and 125/170 big (74%) games; at least one book on all 340.
- Credits: 3,400 spent (probe 10 + 3,390), owner's key 22,031 → 18,631 remaining.
- Files: `data/raw/oddsapi/historical/events/basketball_ncaab/totals_h1/...` (340 events),
  ledger `historical/events/ledger.jsonl`. Scripts and outputs:
  `/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-30-ncaab-1h/` (`build_manifest.py`,
  `candidates.csv`, `analyze.py`, `rows.csv`, `results.json`). Helpers: `analysis/h1_lines.py`.

## Q1: book 1H total / full-game total by stratum
| Ratio | close (n) | big (n) | Δ big - close [95% CI] |
|---|---|---|---|
| **WH 1H / ESPN close (primary)** | 0.4702 (145) | 0.4739 (125) | **+0.0037 [+0.0026, +0.0048]** |
| WH 1H / WH FG at 09:00 PT | 0.4708 (137) | 0.4742 (117) | +0.0034 [+0.0024, +0.0043] |
| 10-book median 1H / ESPN close | 0.4703 (170) | 0.4745 (170) | +0.0042 [+0.0033, +0.0051] |
| DK 1H / ESPN close | 0.4700 (167) | 0.4743 (164) | +0.0042 [+0.0032, +0.0052] |
| Actual 1H / ESPN close, same WH games | 0.4686 | 0.4797 | +0.0111 [-0.0055, +0.0278] |
| Actual, all seasons (benchmark) | 0.468 | 0.481 | +0.013 |

Books do move the 1H line with the spread (slope +0.0002 per spread point, highly significant), but by about
0.004, a quarter to a third of the 0.013 actual gap. The un-priced part is about 1.3 1H points at a 145 total.

## Q2: graded at the real 1H line and price
| Leg | Line | n | Win % | Break-even | ROI [95% CI] | Mean actual - line |
|---|---|---|---|---|---|---|
| Big-spread 1H over | WH | 125 | 48.8% | 53.5% | -8.7% [-25.0, +7.6] | +0.91 |
| Close-game 1H under | WH | 145 | 54.5% | 53.4% | +2.1% [-13.1, +17.2] | -0.22 |
| **Pooled** | WH | 270 | 51.9% | | **-2.9% [-14.0, +8.2]** | |
| Pooled | DK | 331 | 51.2% | | -4.1% [-14.1, +5.9] | |
| Pooled | median line at -110 | 340 | 51.2% | | -2.3% [-12.4, +7.9] | |

The residual points the expected way (actual minus line is 1.1 points higher in big games than close ones, about
the 1.3 points Q1 leaves unpriced), but WH deals 1H totals mostly at -115 / -115 (53.5% break-even), and the
leftover is too small to clear it.

## Decision rule
1. Δbook <= 0.0065: **pass** (0.0037).
2. Pooled WH ROI > 0 and residual higher in big games: **fail** (ROI -2.9%; the residual part passes).
3. WH quotes >= 60% per stratum: **pass** (85% / 74%).
Not all three hold, so **stop**: the 1H idea is "partly priced, not bettable at WH's 1H vig".

## Caveats
- n = 270 at WH. The ROI CIs are about ±11%, so this can't rule out a small edge. It does rule out a large one at
  WH's price, which is what the follow-up would have needed.
- One season, one snapshot (tip - 60 min). Opening 1H lines might be flatter. Not tested.
- Strata are on the ESPN (DK) closing spread, about an hour after the 1H quote.
- The close-game under (+2.1%) looks better than the big-game over (-8.7%), but that split wasn't
  pre-registered and both CIs straddle zero. Read it as noise.

## Next
- Stop data-plan item 2 (the ~10-12K follow-up pull). Item 3 (live 1H capture, about 2 credits a game) is still
  an option if the owner wants a CLV reference for his `spread_1h` bets, but not for this edge.
- Any re-look would need a cheaper 1H price than WH's -115 (e.g. a -110 book) as a new pre-registration, not this one.
