"""Extended ratings-edge test: Torvik vs earlier/softer lines, spreads, season phase, line moves.

Pre-registration: `docs/results/2026-12-02-ratings-edge-extended-preregistration.md`.
Pure functions: spread rows from an Odds API snapshot, the Torvik-implied home margin,
the eight rules R1-R8 with
their baselines, and the move regression (Q4). Grading, bootstrap and Holm come from `et_v2_score`;
the Torvik lookup and implied total from `torvik_totals`; matching from `et_v2_lines`.

Spreads are handled in "totals form": the market's expected home margin M = -spread_home; home =
"over" M, away = "under" M, so `et_v2_score.grade` / `toward` apply unchanged.

A *game* is a mapping with (all known at bet time except the outcome keys used only for grading):
  season, day (ISO), ds, mb, tvc (bias-corrected Torvik total or None),
  tm (Torvik home margin or None), tot: {key: {book: (point, over_price, under_price)}},
  spr: {key: {book: (M, home_price, away_price)}},
  opener (ESPN opening total or None).
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from deepsports.analysis import et_v2_lines as L
from deepsports.analysis import et_v2_score as S
from deepsports.analysis import torvik_totals as TT

E, T, N = "-1@15:00", "-1@21:00", "0@09:00"
WH = "williamhill_us"
TOT_THR = 4.0  # R1-R3, R6, R7
SPR_THR = 3.0  # R4, R5
R7_MODEL = 2.0  # models' mean edge on the other side
R8_THR, R8_MOVE = 2.0, 1.0
MIN_BOOKS = 3  # R2
# Amendment 1: the -1@15:00 book (WH, else DraftKings, else FanDuel); WH quotes only 257
# games at 15:00
# in 2024-25, so WH-only rules at 15:00 could not reach 100 bets a season.
E_BOOKS = (WH, "draftkings", "fanduel")
SPREAD_LIMIT = 60.0
RULES = ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8")
BASELINE = {
    "R1": "C0@E",
    "R2": "C0@shop",
    "R3": "C0@open",
    "R4": "HOME@T",
    "R5": "HOME@E",
    "R6": "C0@T:novdec",
    "R7": "C0@T",
    "R8": "C0@T",
}


# ---------------------------------------------------------------- spreads from a snapshot


def book_spreads(resp: Mapping[str, Any], pregame_only: bool = True) -> list[dict[str, Any]]:
    """One row per event x book with a spreads market: the vendor-home team's point and both prices.
    `point` is None unless the two points are equal and opposite (and |point| <= 60).
    In-play events (commence_time <= snapshot) are dropped when `pregame_only`."""
    snap = L.ts(resp.get("timestamp"))
    out = []
    for ev in resp.get("data") or []:
        start = L.ts(ev.get("commence_time"))
        if pregame_only and (start is None or snap is None or start <= snap):
            continue
        home, away = ev.get("home_team"), ev.get("away_team")
        for bk in ev.get("bookmakers") or []:
            for mk in bk.get("markets") or []:
                if mk.get("key") != "spreads":
                    continue
                by = {o.get("name"): o for o in mk.get("outcomes") or []}
                h, a = by.get(home), by.get(away)
                ph = h.get("point") if h else None
                pa = a.get("point") if a else None
                ok = ph is not None and pa is not None and ph == -pa and abs(ph) <= SPREAD_LIMIT
                out.append(
                    {
                        "snapshot_ts": snap,
                        "event_id": ev.get("id"),
                        "commence_time": start,
                        "home_team": home,
                        "away_team": away,
                        "book": bk.get("key"),
                        "point": float(ph) if ok else None,
                        "home_price": h.get("price") if h else None,
                        "away_price": a.get("price") if a else None,
                    }
                )
    return out


def espn_oriented(row: Mapping[str, Any], swapped: bool) -> tuple[float, Any, Any]:
    """(M, ESPN-home price, ESPN-away price) for a `book_spreads` row; M = ESPN home's expected
    margin = -(ESPN home's spread). `swapped`: the vendor's home team is ESPN's away team."""
    if swapped:
        return row["point"], row["away_price"], row["home_price"]
    return -row["point"], row["home_price"], row["away_price"]


# ---------------------------------------------------------------- Torvik margin


def implied_margin0(
    home: Mapping[str, float], away: Mapping[str, float], t_avg: float, o_avg: float
) -> float:
    """KenPom/Torvik tempo-free matchup margin (home - away) without home court."""
    poss = home["adj_tempo"] * away["adj_tempo"] / t_avg
    return poss / 100.0 * (home["adj_o"] * away["adj_d"] - away["adj_o"] * home["adj_d"]) / o_avg


def margin0(
    idx: TT.TorvikIndex, home: str, away: str, season: int, day, lag_days: int = TT.LAG_DAYS
) -> float | None:
    """TM0 for a game on `day` from rows dated <= day - lag_days (home row's date averages)."""
    h = idx.row(home, season, day, lag_days)
    a = idx.row(away, season, day, lag_days)
    if h is None or a is None:
        return None
    o_avg, t_avg = idx.avg[(int(season), h[0])]
    return implied_margin0(h[1], a[1], t_avg, o_avg)


def fit_hca(rows: Sequence[tuple[float, float]]) -> float | None:
    """Home court = mean(final margin - TM0) over (tm0, margin) rows of non-neutral games."""
    return float(np.mean([m - t for t, m in rows])) if rows else None


# ---------------------------------------------------------------- rule helpers


def torvik_side(x: float | None, line: float | None, thr: float) -> str | None:
    """'over' if x - line >= thr, 'under' if line - x >= thr, else None."""
    if x is None or line is None:
        return None
    if x - line >= thr:
        return "over"
    if line - x >= thr:
        return "under"
    return None


def best_line(quotes: Mapping[str, Sequence], side: str) -> tuple[str, tuple] | None:
    """The book with the best line for `side` (over: lowest point, under: highest), ties broken by
    the better price, then book key. quotes: {book: (point, over_price, under_price)}."""
    if not quotes:
        return None

    def key(item):
        book, (pt, op, up) = item
        price = op if side == "over" else up
        pay = S.payout(S.DEFAULT_PRICE if price is None else price)
        return (pt if side == "over" else -pt, -pay, book)

    book, q = min(quotes.items(), key=key)
    return book, tuple(q)


def bet(side: str, line: float, price: Any, book: str | None) -> dict[str, Any]:
    return {"side": side, "line": line, "price": price, "book": book}


def _at(quotes: Mapping[str, Sequence], book: str, side: str) -> dict[str, Any]:
    pt, op, up = quotes[book]
    return bet(side, pt, op if side == "over" else up, book)


def e_book(lines: Mapping[str, Mapping[str, Sequence]], keys: Sequence[str] = (E,)) -> str | None:
    """The first book of E_BOOKS quoting at every key in `keys` (Amendment 1), else None."""
    for b in E_BOOKS:
        if all(b in lines.get(k, {}) for k in keys):
            return b
    return None


def novdec(day: str) -> bool:
    return day[5:7] in ("11", "12")


def pick(rule: str, g: Mapping[str, Any]) -> dict[str, Any] | None:
    """The bet (side, line, price, book) rule R1-R8 or a baseline makes on game g, else None."""
    tot = g.get("tot") or {}
    spr = g.get("spr") or {}
    tvc, tm = g.get("tvc"), g.get("tm")
    if rule in ("R1", "C0@E"):
        q = tot.get(E, {})
        bk = e_book(tot)
        if bk is None:
            return None
        line = q[bk][0]
        side = (
            torvik_side(tvc, line, TOT_THR) if rule == "R1" else S.base_side(g["ds"], g["mb"], line)
        )
        return _at(q, bk, side) if side else None
    if rule in ("R2", "C0@shop"):
        q = tot.get(E, {})
        if len(q) < MIN_BOOKS:
            return None
        for side in ("over", "under"):
            book, (pt, op, up) = best_line(q, side)
            if rule == "R2":
                ok = torvik_side(tvc, pt, TOT_THR) == side
            else:
                ok = S.base_side(g["ds"], g["mb"], pt) == side
            if ok:
                return bet(side, pt, op if side == "over" else up, book)
        return None
    if rule in ("R3", "C0@open"):
        o = g.get("opener")
        if o is None:
            return None
        side = torvik_side(tvc, o, TOT_THR) if rule == "R3" else S.base_side(g["ds"], g["mb"], o)
        return bet(side, o, None, None) if side else None
    if rule in ("R4", "R5", "HOME@T", "HOME@E"):
        key = T if rule in ("R4", "HOME@T") else E
        q = spr.get(key, {})
        bk = WH if key == T else e_book(spr)
        if bk not in q:
            return None
        side = "over" if rule.startswith("HOME") else torvik_side(tm, q[bk][0], SPR_THR)
        return _at(q, bk, side) if side else None
    q = tot.get(T, {})
    if WH not in q:
        return None
    line = q[WH][0]
    if rule == "R6":
        side = torvik_side(tvc, line, TOT_THR) if novdec(g["day"]) else None
    elif rule == "C0@T:novdec":
        side = S.base_side(g["ds"], g["mb"], line) if novdec(g["day"]) else None
    elif rule == "C0@T":
        side = S.base_side(g["ds"], g["mb"], line)
    elif rule == "R7":
        side = torvik_side(tvc, line, TOT_THR)
        if side and not S._nan(g["ds"]) and not S._nan(g["mb"]):
            m = (S.toward(side, line, g["ds"]) + S.toward(side, line, g["mb"])) / 2
            side = side if m <= -R7_MODEL else None
        else:
            side = None
    elif rule == "R8":
        side = torvik_side(tvc, line, R8_THR)
        mb = e_book(tot, (E, T))  # the move is measured within one book
        if side is None or mb is None or S.toward(side, tot[E][mb][0], tot[T][mb][0]) < R8_MOVE:
            side = None
    elif rule == "T1":  # the first test's rule, for the Q3 split
        side = torvik_side(tvc, line, TOT_THR)
    else:
        raise ValueError(rule)
    return _at(q, WH, side) if side else None


# ---------------------------------------------------------------- Q4: move regression


def move_slope(
    x: Sequence[float], y: Sequence[float], days: Sequence[Any], reps: int = 10_000, seed: int = 0
) -> dict[str, float]:
    """OLS y = a + b x with a day-clustered bootstrap: slope, 95% CI, one-sided p = share of
    resamples with slope <= 0."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if len(x) < 3:
        return {"n": len(x), "b": float("nan"), "lo": float("nan"), "hi": float("nan"), "p": 1.0}
    xm = np.column_stack([np.ones_like(x), x])
    b = np.linalg.lstsq(xm, y, rcond=None)[0]
    w, idx = S.day_weights(days, reps, seed)
    k = w.shape[1]
    xtx = np.zeros((k, 2, 2))
    xty = np.zeros((k, 2))
    np.add.at(xtx, idx, xm[:, :, None] * xm[:, None, :])
    np.add.at(xty, idx, xm * y[:, None])
    a = np.einsum("rk,kij->rij", w, xtx)
    c = w @ xty
    bs = np.linalg.solve(a, c[:, :, None])[:, 1, 0]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return {
        "n": len(x),
        "b": float(b[1]),
        "lo": float(lo),
        "hi": float(hi),
        "p": float(np.mean(bs <= 0)),
    }


def direction_share(x: Sequence[float], y: Sequence[float], thr: float) -> tuple[int, float | None]:
    """Among |x| >= thr and y != 0: (n, share with sign(y) == sign(x))."""
    pairs = [(a, b) for a, b in zip(x, y, strict=True) if abs(a) >= thr and b != 0]
    if not pairs:
        return 0, None
    return len(pairs), statistics.fmean(1.0 if (a > 0) == (b > 0) else 0.0 for a, b in pairs)
