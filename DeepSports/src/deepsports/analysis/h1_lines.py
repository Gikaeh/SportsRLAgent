"""College first-half totals vs the spread at real book lines
(`docs/results/2026-11-30-ncaab-1h-preregistration.md`). Pure helpers: the strata, the seeded
sample order, each book's 1H total out of a historical event-odds response, grading at the real
price, and the two pre-registered statistics (Q1 ratio gap, Q2 win% / ROI).

Q1: does the book's 1H total / full-game total ratio rise with |spread| as much as the actual 1H
share does (0.468 at |s| < 4 vs 0.481 at |s| >= 15)? Q2: 1H overs in big-spread games and 1H
unders in close games, graded at the book's 1H line and price.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

CLOSE_MAX = 4.0  # |closing spread| < 4
BIG_MIN = 15.0  # |closing spread| >= 15
SEED = 20261130
H1_MARKET = "totals_h1"
PRIMARY_BOOK = "williamhill_us"


def stratum(abs_spread: float | None) -> str | None:
    """'close' (|s| < 4), 'big' (|s| >= 15) or None."""
    if abs_spread is None:
        return None
    s = abs(abs_spread)
    if s < CLOSE_MAX:
        return "close"
    if s >= BIG_MIN:
        return "big"
    return None


def sample_order(ids_by_stratum: Mapping[str, Sequence[str]], seed: int = SEED) -> list[str]:
    """Each stratum's ids sorted, shuffled with its own seeded RNG, then interleaved
    (close, big, close, big, ...; the longer list's tail at the end). Deterministic."""
    shuffled = []
    for name in sorted(ids_by_stratum):
        ids = sorted(ids_by_stratum[name])
        random.Random(f"{seed}:{name}").shuffle(ids)
        shuffled.append(ids)
    out: list[str] = []
    for i in range(max((len(s) for s in shuffled), default=0)):
        out.extend(s[i] for s in shuffled if i < len(s))
    return out


def h1_totals(resp: Mapping[str, Any], market: str = H1_MARKET) -> dict[str, dict[str, Any]]:
    """{book: {point, over_price, under_price, last_update}} from a historical event-odds
    response ({timestamp, data: event}). A book is left out when its over and under points
    disagree or a side is missing."""
    ev = resp.get("data") or {}
    out: dict[str, dict[str, Any]] = {}
    for bk in ev.get("bookmakers") or []:
        for m in bk.get("markets") or []:
            if m.get("key") != market:
                continue
            sides = {str(o.get("name", "")).lower(): o for o in m.get("outcomes") or []}
            o, u = sides.get("over"), sides.get("under")
            if not o or not u or o.get("point") is None or o.get("point") != u.get("point"):
                continue
            out[bk["key"]] = {
                "point": float(o["point"]),
                "over_price": o.get("price"),
                "under_price": u.get("price"),
                "last_update": m.get("last_update"),
            }
    return out


def consensus(lines: Mapping[str, Mapping[str, Any]]) -> float | None:
    """Median 1H point across books."""
    pts = [v["point"] for v in lines.values() if v.get("point") is not None]
    return statistics.median(pts) if pts else None


def profit(american: float) -> float:
    """Profit per 1 unit staked on a win at American odds."""
    return american / 100 if american > 0 else 100 / -american


def grade(actual: float, line: float, side: str, price: float) -> float | None:
    """Units won on a 1-unit bet: +profit, -1, or 0 on a push. side 'over'/'under'."""
    diff = actual - line if side == "over" else line - actual
    if diff == 0:
        return 0.0
    return profit(price) if diff > 0 else -1.0


def mean_ci(xs: Sequence[float], z: float = 1.96) -> tuple[float, float, float]:
    """(mean, lo, hi) with a normal 95% CI."""
    n = len(xs)
    m = statistics.fmean(xs)
    se = statistics.stdev(xs) / math.sqrt(n) if n > 1 else float("nan")
    return m, m - z * se, m + z * se


def diff_ci(a: Sequence[float], b: Sequence[float], z: float = 1.96) -> dict[str, float]:
    """mean(a) - mean(b), Welch SE, 95% CI, two-sided normal p."""
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    se = math.sqrt(statistics.variance(a) / len(a) + statistics.variance(b) / len(b))
    d = ma - mb
    p = math.erfc(abs(d / se) / math.sqrt(2)) if se > 0 else float("nan")
    return {"diff": d, "se": se, "lo": d - z * se, "hi": d + z * se, "p": p}


def ols_slope(xs: Sequence[float], ys: Sequence[float]) -> dict[str, float]:
    """Least-squares slope of y on x with its classical SE."""
    n = len(xs)
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sxx
    resid = [y - my - b * (x - mx) for x, y in zip(xs, ys, strict=True)]
    se = math.sqrt(sum(r * r for r in resid) / (n - 2) / sxx) if n > 2 else float("nan")
    return {"slope": b, "se": se, "n": n}


def bet_summary(units: Iterable[float | None]) -> dict[str, Any]:
    """n graded (pushes count as bets with 0), wins, losses, win% of decided, ROI with 95% CI."""
    us = [u for u in units if u is not None]
    if not us:
        return {"n": 0}
    wins = sum(u > 0 for u in us)
    losses = sum(u < 0 for u in us)
    roi, lo, hi = mean_ci(us)
    decided = wins + losses
    return {
        "n": len(us),
        "wins": wins,
        "losses": losses,
        "pushes": len(us) - decided,
        "win_pct": wins / decided if decided else None,
        "roi": roi,
        "roi_lo": lo,
        "roi_hi": hi,
    }
