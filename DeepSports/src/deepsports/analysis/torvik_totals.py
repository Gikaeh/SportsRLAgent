"""Torvik T-Rank night-before totals test.

Pre-registration: `docs/results/2026-12-02-torvik-totals-preregistration.md`. Pure functions: the
leak-free Torvik lookup, the Torvik-implied total, the five Torvik rules (T1-T5) and their fits, and
the day-clustered OLS used by the information test. Grading, bootstrap and Holm come from
`et_v2_score`, unchanged.

A *game* is the et-v2 mapping (season, day, ds, mb, lines {book: (point, over_price, under_price)})
plus `tvc`: the bias-corrected Torvik total (or None).
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np

from deepsports.analysis import et_v2_score as S

THRESHOLD = 4.0  # T1 / T3 edge
STACK_MIN = 1.5  # T4 / T5 shrunk edge
LAG_DAYS = 2  # primary join: latest row with date <= D - 2 (available at T = 21:00 PT on D-1)
RULES = ("T1", "T2", "T3", "T4", "T5")


# ---------------------------------------------------------------- Torvik lookup


def implied_total(
    home: Mapping[str, float], away: Mapping[str, float], t_avg: float, o_avg: float
) -> float:
    """KenPom/Torvik matchup total without a home-court term. Rows hold adj_o, adj_d, adj_tempo."""
    poss = home["adj_tempo"] * away["adj_tempo"] / t_avg
    eff = home["adj_o"] * away["adj_d"] + away["adj_o"] * home["adj_d"]
    return poss / 100.0 * eff / o_avg


class TorvikIndex:
    """Daily Torvik rows keyed by (ESPN team id, season end year), with per-day league averages.

    rows: dicts with espn_team_id, year, date, adj_o, adj_d, adj_tempo (rows without a mapped id are
    skipped)."""

    def __init__(self, rows: Iterable[Mapping[str, Any]]):
        by_team: dict[tuple[str, int], list[tuple[date, dict[str, float]]]] = defaultdict(list)
        sums: dict[tuple[int, date], list[float]] = defaultdict(lambda: [0.0, 0.0, 0])
        for r in rows:
            vals = {k: r[k] for k in ("adj_o", "adj_d", "adj_tempo")}
            if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in vals.values()):
                continue
            s = sums[(r["year"], r["date"])]
            s[0] += vals["adj_o"]
            s[1] += vals["adj_tempo"]
            s[2] += 1
            if r.get("espn_team_id"):
                by_team[(str(r["espn_team_id"]), int(r["year"]))].append((r["date"], vals))
        self.avg = {k: (v[0] / v[2], v[1] / v[2]) for k, v in sums.items()}  # (o_avg, t_avg)
        self.rows: dict[tuple[str, int], list[tuple[date, dict[str, float]]]] = {}
        self.dates: dict[tuple[str, int], list[date]] = {}
        for k, v in by_team.items():
            v.sort(key=lambda x: x[0])
            self.rows[k] = v
            self.dates[k] = [d for d, _ in v]

    def row(
        self, team: str, season: int, day: date, lag_days: int = LAG_DAYS
    ) -> tuple[date, dict[str, float]] | None:
        """Latest row of `season` with date <= day - lag_days, else None."""
        key = (str(team), int(season))
        ds = self.dates.get(key)
        if not ds:
            return None
        i = bisect.bisect_right(ds, day - timedelta(days=lag_days))
        return self.rows[key][i - 1] if i else None

    def total(
        self, home: str, away: str, season: int, day: date, lag_days: int = LAG_DAYS
    ) -> float | None:
        """TV for a game on `day`; None if either team has no row by day - lag_days."""
        h = self.row(home, season, day, lag_days)
        a = self.row(away, season, day, lag_days)
        if h is None or a is None:
            return None
        o_avg, t_avg = self.avg[(int(season), h[0])]
        return implied_total(h[1], a[1], t_avg, o_avg)


# ---------------------------------------------------------------- fits


def fit_bias(rows: Iterable[tuple[float, float]]) -> float | None:
    """mean(final - TV) over (tv, final) rows."""
    d = [f - t for t, f in rows]
    return float(np.mean(d)) if d else None


def fit_stack(rows: Iterable[Sequence[float]]) -> tuple[float, ...] | None:
    """OLS without intercept of (final - L) on (x_i - L); each b clipped to [0, 1].
    rows: (x_1, ..., x_k, line, final)."""
    x, y = [], []
    for r in rows:
        *xs, line, final = r
        x.append([v - line for v in xs])
        y.append(final - line)
    if not y or len(y) <= len(x[0]):
        return None
    b = np.linalg.lstsq(np.array(x, float), np.array(y, float), rcond=None)[0]
    return tuple(float(v) for v in np.clip(b, 0, 1))


# ---------------------------------------------------------------- rules


def _edge(side: str, x: float, line: float) -> float:
    return x - line if side == "over" else line - x


def _valid(*xs: Any) -> bool:
    return not any(S._nan(x) for x in xs)


def pick(
    rule: str,
    g: Mapping[str, Any],
    book: str,
    fits: Mapping[str, tuple[float, ...] | None] | None = None,
) -> str | None:
    """The side rule T1-T5 (or C0) bets on game g graded at `book`, else None.
    fits: {"T4": (b_DS, b_MB, b_TV), "T5": (b_TV,)} for the game's season."""
    lt = g["lines"].get(book)
    if lt is None:
        return None
    line = lt[0]
    ds, mb, tv = g.get("ds"), g.get("mb"), g.get("tvc")
    if rule == "C0":
        return S.base_side(ds, mb, line)
    if rule == "T1":
        if not _valid(tv):
            return None
        if tv - line >= THRESHOLD:
            return "over"
        if line - tv >= THRESHOLD:
            return "under"
        return None
    if rule == "T2":
        side = S.base_side(ds, mb, line)
        if side is None or not _valid(tv):
            return None
        return side if _edge(side, tv, line) > 0 else None
    if rule == "T3":
        if not _valid(ds, mb, tv):
            return None
        for side in ("over", "under"):
            e = [_edge(side, x, line) for x in (ds, mb, tv)]
            if all(v > 0 for v in e) and sum(e) / 3 >= THRESHOLD:
                return side
        return None
    if rule in ("T4", "T5"):
        b = (fits or {}).get(rule)
        xs = (ds, mb, tv) if rule == "T4" else (tv,)
        if b is None or not _valid(*xs):
            return None
        for side in ("over", "under"):
            if sum(bi * _edge(side, x, line) for bi, x in zip(b, xs, strict=True)) >= STACK_MIN:
                return side
        return None
    raise ValueError(rule)


# ---------------------------------------------------------------- information test


def clustered_ols(
    x: np.ndarray, y: np.ndarray, days: Sequence[Any], reps: int = 2_000, seed: int = 0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """OLS without intercept and a day-clustered bootstrap 95% CI per coefficient.
    Returns (b, lo, hi)."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    b = np.linalg.lstsq(x, y, rcond=None)[0]
    w, idx = S.day_weights(days, reps, seed)
    k = w.shape[1]
    p = x.shape[1]
    xtx = np.zeros((k, p, p))
    xty = np.zeros((k, p))
    np.add.at(xtx, idx, x[:, :, None] * x[:, None, :])
    np.add.at(xty, idx, x * y[:, None])
    a = np.einsum("rk,kij->rij", w, xtx)
    c = w @ xty
    bs = np.linalg.solve(a, c[:, :, None])[:, :, 0]
    lo, hi = np.percentile(bs, [2.5, 97.5], axis=0)
    return b, lo, hi
