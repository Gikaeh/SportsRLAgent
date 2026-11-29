"""Grading logic of the pre-registered momentum forward test (pure functions only).

Contract: docs/results/2026-11-23-momentum-forward-preregistration.md, including Amendment 1
(arms H4 "strict move" and H5 "skip against", nights D >= 2026-11-30). Watch-only research: nothing
here places, sizes or automates a bet. I/O (capture files, frozen inputs, the warehouse, the
append-only jsonl files, the CLI) is in `momentum_forward_cli.py`.

Steps, in spec order:
1. T per night D: the 19:00 PT capture on D-1 (request 19:00-19:10), else 18:30, else 19:30
   (flagged), else the night is out (`pick_t`).
2. Quote validity (`valid_quotes`): commence_time after the capture time, total in 100-220, over
   and under points equal, the book's last_update <= the capture time; only the 10 job books.
3. Base cell at T (et-v1 at T): WH total L, both model edges > 0, average edge >= 4.0
   (`et_v2_score.base_side`); DS from the frozen rows (`pick_ds`), MB fresh (`mb_totals`).
4. Opener O and book b (`opener`), momentum m (`momentum`), arms (`arms_for`), best line for H3
   (`best_line`).
5. Grading at the arm's line and price, missing price -> -110 (`grade_bet`); CLV to the ESPN close
   and to WH at 0@09:00.
6. The test (`run_test`): day-clustered bootstrap (10,000, seed 0), one-sided p = share of
   resamples with ROI <= 0, Holm (H1-H3; separately H4-H5), PASS rule. Only behind the verdict
   condition (`verdict_ready`); before it, nothing here that reports ROI or win % is called.

Readings of the text where it is not explicit (closest reading chosen; not amendments):
- Capture time = the envelope `timestamp` (the request/fetch time); file names are the slot. A
  capture "is" slot HH:MM when its time is in [HH:MM, HH:MM + 10 min] PT on D-1 (the spec's
  19:00-19:10 window, applied to the 18:30/19:30 fallbacks too).
- "The book's last_update": the bookmaker's `last_update` and, when present, the totals market's
  own `last_update` must both be <= the capture time.
- Opener: "b's total in the earliest capture on D-1 (09:00 PT on) that quotes the game" is read
  per book: O_b = b's total in the earliest window capture where b itself quotes the game (window =
  D-1 from 09:00 PT to T - 60 min; any capture file, not only scheduled slots). This matches "b = WH
  when it has such an O" and the spec's ~65% m >= 0 planning figure. The other reading (the first
  capture with ANY book, b required in it) left m undefined on 82 of the first 101 base bets
  (BetOnline/LowVig post hours before WH/DK), so it would empty H1 by construction.
- Game day D = the US/Eastern date of the tip (ESPN date). Games: ncaab, season type 2/3, both teams
  `listed` (D1), tip (the frozen start at T when present, else the warehouse start) >= T + 60 min.
- DS: per game the frozen row of ncaab-v1 if its created_at <= T, else ncaab-v1-early if its
  created_at <= T (rows are upserted, so a row created after T means that version's value at T is
  lost). A missing frozen DS file -> the warehouse rows with created_at <= T (the allowed fallback,
  flagged `ds_source=warehouse`). A missing frozen MB copy -> the night is excluded (MB at T is not
  recoverable). Frozen inputs are read from the T slot's own folder only.
- An event matched to the same ESPN game as another event in one capture -> both dropped there.
- Best line ties: "best price" = the higher payout, a missing price counted as -110.
- Close: the latest `closing` row among those with a total in 100-220.
- n for PASS and for the 400 count = graded bets (pushes included). A bet without a final 48 h
  after tip is "no result" (postponed/cancelled) and is left out; before that it is pending, and
  the verdict waits for every pending bet on nights up to the cutoff.
- Date halves: the arm's own bets split at the night boundary that makes the two halves closest to
  n/2 (ties -> the earlier boundary); fewer than 2 nights -> the half rule fails.
- "Inconclusive (underpowered)": a non-pass with n < 400 (H1-H3) or n < 150 (H4-H5).
- Not built (no data yet / owner's call): continuation segment (b) and the et-v1 21:00 cross-check.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import numpy as np

from deepsports.analysis.early_totals import MB_MAX_AGE
from deepsports.analysis.et_v2_lines import ET, PT, match_event, ts
from deepsports.analysis.et_v2_score import (
    DEFAULT_PRICE,
    THRESHOLD,
    avg_edge,
    base_side,
    day_weights,
    grade,
    payout,
    toward,
)

TEST_ID = "momentum-forward-2026-11-23"
SEGMENT = "oddsapi"  # continuation segment (b) is not built
# The live job's `bookmakers` list at its first run (ledger scope, 2026-11-23 14:00 PT).
BOOKS = (
    "betmgm",
    "betonlineag",
    "betrivers",
    "bovada",
    "draftkings",
    "espnbet",
    "fanduel",
    "lowvig",
    "pinnacle",
    "williamhill_us",
)
WH, DK = "williamhill_us", "draftkings"
T_SLOTS = ((time(19, 0), False), (time(18, 30), True), (time(19, 30), True))
SLOT_WINDOW = timedelta(minutes=10)
OPENER_FROM = time(9, 0)
OPENER_GAP = timedelta(minutes=60)
MIN_LEAD = timedelta(minutes=60)
TOTAL_LO, TOTAL_HI = 100.0, 220.0
DS_ORDER = ("ncaab-v1", "ncaab-v1-early")
AMENDMENT_FROM = date(2026, 11, 30)  # H4/H5 count only nights D >= this
ARMS = ("REF", "H1", "H2", "H3", "H4", "H5")
FAMILIES = {"H1-H3": ("H1", "H2", "H3"), "H4-H5": ("H4", "H5")}
ALPHA = 0.05
MIN_N = 150
VERDICT_N = 400
VERDICT_CAP = date(2027, 3, 7)
REPS, SEED = 10_000, 0
NO_RESULT_AFTER = timedelta(hours=48)
SCHEDULED = (time(9, 0),) + tuple(time(h, m) for h in range(12, 22) for m in (0, 30))


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    return v.astimezone(UTC).isoformat() if isinstance(v, datetime) else str(v)


# ---------------------------------------------------------------- time + captures


def at_pt(day: date, t: time) -> datetime:
    """UTC instant of Pacific wall time `t` on `day` (DST-aware)."""
    return datetime.combine(day, t, tzinfo=PT).astimezone(UTC)


def espn_day(start: datetime) -> date:
    return start.astimezone(ET).date()


def capture(resp: Mapping[str, Any], slot: datetime | None = None) -> dict[str, Any]:
    """A capture envelope -> {ts (request time), slot, scope, data}. Without a timestamp the
    file's slot stands in."""
    return {
        "ts": ts(resp.get("timestamp")) or slot,
        "slot": slot,
        "scope": resp.get("scope"),
        "data": resp.get("data") or [],
    }


def in_slot(c: Mapping[str, Any], day: date, t: time) -> bool:
    start = at_pt(day, t)
    return c["ts"] is not None and start <= c["ts"] <= start + SLOT_WINDOW


def pick_t(caps: Sequence[Mapping[str, Any]], d: date) -> tuple[Mapping, str, bool] | None:
    """(capture, 'HHMM', fallback) on night D-1: 19:00, else 18:30, else 19:30; None = out."""
    night = d - timedelta(days=1)
    for t, fallback in T_SLOTS:
        hits = sorted((c for c in caps if in_slot(c, night, t)), key=lambda c: c["ts"])
        if hits:
            return hits[0], f"{t.hour:02d}{t.minute:02d}", fallback
    return None


def opener_window(caps: Sequence[Mapping[str, Any]], d: date, t_ts: datetime) -> list[Mapping]:
    """Captures on D-1 (PT) from 09:00 on and at or before T - 60 min, earliest first."""
    lo = at_pt(d - timedelta(days=1), OPENER_FROM)
    hi = t_ts - OPENER_GAP
    return sorted((c for c in caps if c["ts"] and lo <= c["ts"] <= hi), key=lambda c: c["ts"])


def missing_slots(
    caps: Sequence[Mapping[str, Any]], night: date, now: datetime | None = None
) -> list[str]:
    """Scheduled slots (09:00, 12:00-21:30 PT) on `night` with no capture file (slots after
    `now` - 10 min are not due yet)."""
    have = {c["slot"] for c in caps if c.get("slot") is not None}
    due = [t for t in SCHEDULED if now is None or at_pt(night, t) + SLOT_WINDOW <= now]
    return [f"{t:%H:%M}" for t in due if at_pt(night, t) not in have]


def t_due(d: date, now: datetime) -> bool:
    """True once the last T fallback (19:30 PT on D-1, + 10 min) has passed."""
    return now >= at_pt(d - timedelta(days=1), time(19, 30)) + SLOT_WINDOW


# ---------------------------------------------------------------- quotes


def valid_quotes(c: Mapping[str, Any], books: Sequence[str] = BOOKS) -> list[dict[str, Any]]:
    """Valid pre-game totals quotes of a capture (spec "A capture"), one per event x book."""
    snap = c["ts"]
    out = []
    for ev in c["data"]:
        start = ts(ev.get("commence_time"))
        if snap is None or start is None or start <= snap:
            continue
        for bk in ev.get("bookmakers") or []:
            if bk.get("key") not in books:
                continue
            bk_upd = ts(bk.get("last_update"))
            for mk in bk.get("markets") or []:
                if mk.get("key") != "totals":
                    continue
                mk_upd = ts(mk.get("last_update"))
                if bk_upd is None or bk_upd > snap or (mk_upd is not None and mk_upd > snap):
                    continue
                by = {(o.get("name") or "").lower(): o for o in mk.get("outcomes") or []}
                ov, un = by.get("over"), by.get("under")
                if ov is None or un is None:
                    continue
                po, pu = ov.get("point"), un.get("point")
                if po is None or po != pu or not TOTAL_LO <= float(po) <= TOTAL_HI:
                    continue
                out.append(
                    {
                        "event_id": ev.get("id"),
                        "commence_time": start,
                        "home_team": ev.get("home_team"),
                        "away_team": ev.get("away_team"),
                        "book": bk["key"],
                        "point": float(po),
                        "over_price": ov.get("price"),
                        "under_price": un.get("price"),
                    }
                )
    return out


def game_quotes(
    c: Mapping[str, Any],
    games: Sequence[Mapping[str, Any]],
    match: Callable[[Mapping, Sequence[Mapping]], tuple[str | None, bool]] = match_event,
) -> dict[str, dict[str, tuple[float, Any, Any]]]:
    """game_id -> {book: (point, over_price, under_price)} for one capture. Events map to ESPN
    games with `et_v2_lines.match_event`; two events on one game -> that game is dropped."""
    by_event: dict[str, dict[str, tuple]] = defaultdict(dict)
    meta: dict[str, Mapping] = {}
    for q in valid_quotes(c):
        by_event[q["event_id"]][q["book"]] = (q["point"], q["over_price"], q["under_price"])
        meta[q["event_id"]] = q
    out: dict[str, dict[str, tuple]] = {}
    seen: dict[str, int] = defaultdict(int)
    for eid, books in by_event.items():
        gid, _ = match(meta[eid], games)
        if gid is None:
            continue
        seen[gid] += 1
        out[gid] = books
    return {g: b for g, b in out.items() if seen[g] == 1}


# ---------------------------------------------------------------- model inputs at T


def pick_ds(rows: Iterable[Mapping[str, Any]], t: datetime) -> dict[str, Any] | None:
    """ncaab-v1 if its row was created at or before T, else ncaab-v1-early likewise."""
    by: dict[str, Mapping] = {}
    for r in rows:
        v = r.get("model_version")
        made = ts(r.get("created_at"))
        if v not in DS_ORDER or r.get("pred_total") is None or made is None or made > t:
            continue
        if v not in by or made > ts(by[v]["created_at"]):
            by[v] = r
    for v in DS_ORDER:
        if v in by:
            r = by[v]
            return {
                "version": v,
                "total": float(r["pred_total"]),
                "created_at": _iso(ts(r["created_at"])),
            }
    return None


def mb_totals(export: Mapping[str, Any] | None, t: datetime) -> dict[str, float] | None:
    """game_id -> MB total when the export is fresh at T (created_at <= T, age <= 36 h)."""
    if not export:
        return None
    made = ts(export.get("created_at"))
    if made is None or made > t or t - made > MB_MAX_AGE:
        return None
    out = {}
    for g in (export.get("ncaab") or {}).get("games") or []:
        tot = (g.get("model") or {}).get("total")
        if g.get("game_id") is not None and tot is not None:
            out[str(g["game_id"])] = float(tot)
    return out


# ---------------------------------------------------------------- momentum + arms


def opener(
    gid: str,
    window: Sequence[dict[str, dict[str, tuple]]],
    window_ts: Sequence[datetime],
    t_quotes: Mapping[str, tuple],
) -> tuple[str, float, datetime] | None:
    """(b, O_b, capture time): b = WH if it quotes the game in some window capture (its earliest
    one is O), else DK if it does and also quotes at T; else None (m undefined)."""

    def first(book: str):
        for gq, cts in zip(window, window_ts, strict=True):
            q = (gq.get(gid) or {}).get(book)
            if q is not None:
                return book, q[0], cts
        return None

    wh = first(WH)
    if wh is not None:
        return wh
    dk = first(DK)
    return dk if dk is not None and DK in t_quotes else None


def momentum(side: str, o: float, at_t: float) -> float:
    """m = s x (b's total at T - O), s = +1 over / -1 under: + = the market moved toward the pick
    (over: line went up; under: line went down; root AGENTS.md "Reading line moves")."""
    return toward(side, o, at_t)


def arms_for(d: date, side: str, m: float | None) -> list[str]:
    out = ["REF"]
    if m is not None and m >= 0:
        out += ["H1"] + (["H2"] if side == "over" else []) + ["H3"]
    if d >= AMENDMENT_FROM:
        if m is not None and m > 0:
            out.append("H4")
        if not (m is not None and m < 0):
            out.append("H5")
    return out


def _price_value(p: Any) -> float:
    return payout(DEFAULT_PRICE if p is None else p)


def best_line(side: str, t_quotes: Mapping[str, tuple]) -> tuple[str, float, Any] | None:
    """(book, line, price): over -> lowest total, under -> highest; ties -> best price (missing
    = -110), then book name."""
    k = 1 if side == "over" else 2
    cands = [
        (b, q[0], q[k])
        for b, q in t_quotes.items()
        if b in BOOKS  # the 10 books only
    ]
    if not cands:
        return None
    sign = 1 if side == "over" else -1
    cands.sort(key=lambda x: (sign * x[1], -_price_value(x[2]), x[0]))
    return cands[0]


# ---------------------------------------------------------------- one night


def evaluate_night(
    d: date,
    t_cap: Mapping[str, Any],
    t_slot: str,
    t_fallback: bool,
    t_quotes: Mapping[str, dict[str, tuple]],
    window: Sequence[dict[str, dict[str, tuple]]],
    window_ts: Sequence[datetime],
    games: Sequence[Mapping[str, Any]],
    ds_rows: Mapping[str, Sequence[Mapping]],
    mb: Mapping[str, float] | None,
    ds_source: str = "frozen",
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Base-cell bets of night D with their arms. `games`: D's games {game_id, tip, home, away}
    (home/away = abbreviations or team dicts); `ds_rows`: game_id -> prediction rows; `mb`:
    fresh MB totals or None. Pure."""
    t = t_cap["ts"]
    counts = {k: 0 for k in ("games", "too_soon", "wh", "ds", "mb", "all_inputs", "base")}
    bets = []
    for g in games:
        gid = str(g["game_id"])
        counts["games"] += 1
        if g["tip"] - t < MIN_LEAD:
            counts["too_soon"] += 1
            continue
        tq = t_quotes.get(gid) or {}
        wh = tq.get(WH)
        ds = pick_ds(ds_rows.get(gid) or [], t)
        mbt = None if mb is None else mb.get(gid)
        counts["wh"] += wh is not None
        counts["ds"] += ds is not None
        counts["mb"] += mbt is not None
        if wh is None or ds is None or mbt is None:
            continue
        counts["all_inputs"] += 1
        line = wh[0]
        side = base_side(ds["total"], mbt, line, THRESHOLD)
        if side is None:
            continue
        price = wh[1] if side == "over" else wh[2]
        op = opener(gid, window, window_ts, tq)
        b = o = o_ts = b_t = m = None
        if op is not None:
            b, o, o_ts = op
            b_t = tq[b][0]
            m = momentum(side, o, b_t)
        best = best_line(side, tq)
        bets.append(
            {
                "test": TEST_ID,
                "segment": SEGMENT,
                "day": d.isoformat(),
                "game_id": gid,
                "away": _abbr(g.get("away")),
                "home": _abbr(g.get("home")),
                "tip_utc": _iso(g["tip"]),
                "t_ts": _iso(t),
                "t_slot": t_slot,
                "t_fallback": t_fallback,
                "side": side,
                "line": line,
                "price": price,
                "ds_total": round(ds["total"], 2),
                "ds_version": ds["version"],
                "ds_created_at": ds["created_at"],
                "ds_source": ds_source,
                "mb_total": round(mbt, 2),
                "avg_edge": round(avg_edge(side, ds["total"], mbt, line), 2),
                "o_book": b,
                "o_line": o,
                "o_ts": _iso(o_ts),
                "b_at_t": b_t,
                "m": m,
                "best_book": best[0] if best else None,
                "best_line": best[1] if best else None,
                "best_price": best[2] if best else None,
                "n_books_t": len(tq),
                "arms": arms_for(d, side, m),
            }
        )
    counts["base"] = len(bets)
    return bets, counts


def _abbr(team: Any) -> Any:
    return team.get("abbr") if isinstance(team, Mapping) else team


# ---------------------------------------------------------------- grading


def _graded_at(side: str, line: float, price: Any, final: float, close, wh0900) -> dict:
    pnl, win, be = grade(side, line, price, final)
    return {
        "line": line,
        "price": DEFAULT_PRICE if price is None else price,
        "pnl": round(pnl, 6),
        "win": win,
        "be": round(be, 6),
        "clv_close": None if close is None else toward(side, line, close),
        "clv_0900": None if wh0900 is None else toward(side, line, wh0900),
    }


def grade_bet(
    bet: Mapping[str, Any],
    final_total: float,
    close: float | None,
    wh0900: float | None,
    graded_at: datetime,
) -> dict[str, Any]:
    """Grade row: at WH L, P (REF, H1, H2, H4, H5) and at the best line (H3). Pushes pay 0."""
    side = bet["side"]
    row = {
        "test": TEST_ID,
        "day": bet["day"],
        "game_id": bet["game_id"],
        "graded_at": _iso(graded_at),
        "final_total": final_total,
        "close": close,
        "wh0900": wh0900,
        "wh": _graded_at(side, bet["line"], bet["price"], final_total, close, wh0900),
        "best": None,
    }
    if bet.get("best_line") is not None:
        row["best"] = _graded_at(
            side, bet["best_line"], bet["best_price"], final_total, close, wh0900
        )
    return row


def bet_state(bet: Mapping[str, Any], graded: bool, now: datetime) -> str:
    """graded | pending | no_result (no final 48 h after tip)."""
    if graded:
        return "graded"
    tip = ts(bet["tip_utc"])
    return "pending" if tip is None or now - tip < NO_RESULT_AFTER else "no_result"


def first_by_key(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[str, str], Mapping]:
    """Append-only files: the first row per (day, game_id) wins."""
    out: dict[tuple[str, str], Mapping] = {}
    for r in rows:
        out.setdefault((str(r["day"]), str(r["game_id"])), r)
    return out


def arm_rows(
    bets: Iterable[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    arm: str,
    cutoff: date | None = None,
) -> list[dict[str, Any]]:
    """Graded rows of one arm (H3 at the best line, the rest at WH), nights <= cutoff and, for
    H4/H5, nights >= 2026-11-30."""
    out = []
    for b in bets:
        d = date.fromisoformat(b["day"])
        if arm not in b["arms"] or (cutoff is not None and d > cutoff):
            continue
        if arm in ("H4", "H5") and d < AMENDMENT_FROM:
            continue
        g = grades.get((b["day"], str(b["game_id"])))
        if g is None:
            continue
        at = g["best"] if arm == "H3" else g["wh"]
        if at is None:
            continue
        out.append({**at, "day": b["day"], "bet": b})
    return out


# ---------------------------------------------------------------- statistics


def boot_roi(
    days: Sequence[str], pnl: Sequence[float], reps: int = REPS, seed: int = SEED
) -> dict[str, float]:
    """Day-clustered bootstrap of ROI: 95% CI and p = share of resamples with ROI <= 0."""
    x = np.asarray(pnl, float)
    if len(x) == 0:
        return {"roi_lo": math.nan, "roi_hi": math.nan, "p": math.nan}
    w, idx = day_weights(days, reps, seed)
    k = w.shape[1]
    roi = (w @ np.bincount(idx, weights=x, minlength=k)) / np.maximum(
        w @ np.bincount(idx, minlength=k).astype(float), 1
    )
    lo, hi = np.percentile(roi, [2.5, 97.5])
    return {"roi_lo": float(lo), "roi_hi": float(hi), "p": float(np.mean(roi <= 0))}


def boot_mean(
    days: Sequence[str], x: Sequence[float], reps: int = REPS, seed: int = SEED
) -> tuple[float, float]:
    r = boot_roi(days, x, reps, seed)
    return r["roi_lo"], r["roi_hi"]


def holm_adjusted(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1). NaN -> 1."""
    clean = {k: (1.0 if v is None or math.isnan(v) else v) for k, v in pvals.items()}
    order = sorted(clean, key=lambda k: clean[k])
    m = len(order)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * clean[k]))
        out[k] = run
    return out


def date_halves(rows: Sequence[Mapping[str, Any]]) -> tuple[list, list] | None:
    """Split rows by night into two halves as close to n/2 as possible (ties -> earlier cut)."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r["day"]].append(r)
    days = sorted(by)
    if len(days) < 2:
        return None
    n = len(rows)
    best_k, best_gap, cum = 1, math.inf, 0
    for k in range(1, len(days)):
        cum += len(by[days[k - 1]])
        gap = abs(cum - n / 2)
        if gap < best_gap:
            best_k, best_gap = k, gap
    first = [r for d in days[:best_k] for r in by[d]]
    second = [r for d in days[best_k:] for r in by[d]]
    return first, second


def roi(rows: Sequence[Mapping[str, Any]]) -> float:
    return sum(r["pnl"] for r in rows) / len(rows) if rows else math.nan


def record(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """n, W-L-P, win % (decided), break-even (mean implied prob of decided bets), ROI."""
    w = sum(r["win"] == 1 for r in rows)
    lo = sum(r["win"] == 0 for r in rows)
    dec = [r for r in rows if r["win"] is not None]
    return {
        "n": len(rows),
        "w": w,
        "l": lo,
        "p": len(rows) - w - lo,
        "win": w / (w + lo) if w + lo else math.nan,
        "be": statistics.fmean(r["be"] for r in dec) if dec else math.nan,
        "roi": roi(rows),
        "nights": len({r["day"] for r in rows}),
    }


def clv_summary(rows: Sequence[Mapping[str, Any]], key: str = "clv_close", reps: int = REPS):
    """Mean, 95% day-clustered CI and share > 0 of a CLV field (rows with a value)."""
    xs = [(r["day"], r[key]) for r in rows if r.get(key) is not None]
    if not xs:
        return {"n": 0, "mean": None, "lo": None, "hi": None, "pos": None}
    lo, hi = boot_mean([d for d, _ in xs], [v for _, v in xs], reps)
    vals = [v for _, v in xs]
    return {
        "n": len(vals),
        "mean": statistics.fmean(vals),
        "lo": lo,
        "hi": hi,
        "pos": sum(v > 0 for v in vals) / len(vals),
    }


# ---------------------------------------------------------------- verdict


def verdict_ready(
    bets: Sequence[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    now: datetime,
    final: bool = False,
) -> tuple[bool, date | None, str]:
    """(ready, cutoff night, reason). Ready at the first D where H1 reaches >= 400 graded bets
    (that whole night included), or at D = 2027-03-07, or (final=True: collection stopped for
    good) at the last night with data; never while a bet on a night <= cutoff is pending."""
    if not bets:
        return False, None, "no bets"
    by_day: dict[str, list] = defaultdict(list)
    for b in bets:
        by_day[b["day"]].append(b)
    days = sorted(by_day)

    def state(b):
        return bet_state(b, (b["day"], str(b["game_id"])) in grades, now)

    cutoff, why, cum = None, "", 0
    for d in days:
        cum += sum("H1" in b["arms"] and state(b) == "graded" for b in by_day[d])
        if cum >= VERDICT_N:
            cutoff, why = date.fromisoformat(d), f"H1 reached {cum} graded bets"
            break
    today = now.astimezone(PT).date()
    if cutoff is None and (date.fromisoformat(days[-1]) >= VERDICT_CAP or today > VERDICT_CAP):
        cutoff, why = VERDICT_CAP, f"D = {VERDICT_CAP}"
    if cutoff is None and final:
        cutoff, why = date.fromisoformat(days[-1]), "collection stopped for good (--final)"
    if cutoff is None:
        return False, None, f"H1 {cum}/{VERDICT_N} graded, D {days[-1]} < {VERDICT_CAP}"
    pend = [b for d in days if date.fromisoformat(d) <= cutoff for b in by_day[d]]
    pend = [b for b in pend if state(b) == "pending"]
    if pend:
        return False, cutoff, f"{why}, but {len(pend)} bets on nights <= {cutoff} are pending"
    return True, cutoff, why


def run_test(
    bets: Sequence[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    cutoff: date,
    reps: int = REPS,
    seed: int = SEED,
) -> dict[str, Any]:
    """The pre-registered test on nights <= cutoff: per arm record, ROI CI, p, Holm, halves,
    CLV, PASS / FAIL / inconclusive. Call only once `verdict_ready` holds."""
    arms: dict[str, dict] = {}
    rows_by: dict[str, list] = {}
    for a in ARMS:
        rows = arm_rows(bets, grades, a, cutoff)
        rows_by[a] = rows
        s = record(rows)
        s |= boot_roi([r["day"] for r in rows], [r["pnl"] for r in rows], reps, seed)
        halves = date_halves(rows)
        s["half_roi"] = None if halves is None else [roi(halves[0]), roi(halves[1])]
        s["clv_close"] = clv_summary(rows, "clv_close", reps)
        s["clv_0900"] = clv_summary(rows, "clv_0900", reps)
        arms[a] = s
    for fam, members in FAMILIES.items():
        adj = holm_adjusted({a: arms[a]["p"] for a in members})
        floor = VERDICT_N if fam == "H1-H3" else MIN_N
        for a in members:
            s = arms[a]
            s["family"] = fam
            s["p_holm"] = adj[a]
            halves_ok = s["half_roi"] is not None and all(h > 0 for h in s["half_roi"])
            ok = adj[a] < ALPHA and halves_ok and s["n"] >= MIN_N
            if a == "H3":
                ok = ok and arms["H1"]["roi"] > 0
            s["halves_ok"] = halves_ok
            s["pass"] = bool(ok)
            s["verdict"] = (
                "PASS" if ok else ("inconclusive (underpowered)" if s["n"] < floor else "FAIL")
            )
    return {
        "test": TEST_ID,
        "cutoff": cutoff.isoformat(),
        "arms": arms,
        "secondary": secondary(rows_by, bets, grades, cutoff),
    }


def secondary(rows_by, bets, grades, cutoff) -> dict[str, dict]:
    """Reported, not tested (spec "Secondary" + Amendment 1)."""
    ref, h1 = rows_by["REF"], rows_by["H1"]
    out = {
        "momentum<0 (REF, complement of H1's m >= 0)": [
            r for r in ref if r["bet"]["m"] is not None and r["bet"]["m"] < 0
        ],
        "m undefined (REF)": [r for r in ref if r["bet"]["m"] is None],
        "REF over": [r for r in ref if r["bet"]["side"] == "over"],
        "REF under": [r for r in ref if r["bet"]["side"] == "under"],
        "H1 O from WH": [r for r in h1 if r["bet"]["o_book"] == WH],
        "H1 O from DK": [r for r in h1 if r["bet"]["o_book"] == DK],
        "H1 m = 0": [r for r in h1 if r["bet"]["m"] == 0],
        "H1 m > 0": [r for r in h1 if r["bet"]["m"] > 0],
        "H1 edge 4-6": [r for r in h1 if r["bet"]["avg_edge"] < 6],
        "H1 edge 6+": [r for r in h1 if r["bet"]["avg_edge"] >= 6],
        "REF nights >= 2026-11-30 (vs H5)": [
            r for r in ref if date.fromisoformat(r["day"]) >= AMENDMENT_FROM
        ],
        "H1 m = 0, nights >= 2026-11-30 (vs H4)": [
            r for r in h1 if r["bet"]["m"] == 0 and date.fromisoformat(r["day"]) >= AMENDMENT_FROM
        ],
    }
    res = {k: record(v) for k, v in out.items()}
    h5, refa = rows_by["H5"], out["REF nights >= 2026-11-30 (vs H5)"]
    res["H5 minus REF (ROI, same nights)"] = {"diff": roi(h5) - roi(refa) if h5 and refa else None}
    return res


# ---------------------------------------------------------------- rendering


def _f(v, fmt):
    return "-" if v is None or (isinstance(v, float) and math.isnan(v)) else format(v, fmt)


def render_verdict(res: Mapping[str, Any]) -> str:
    lines = [f"Momentum forward test verdict (nights D <= {res['cutoff']}; watch-only)"]
    for a in ARMS:
        s = res["arms"][a]
        c = s["clv_close"]
        head = f"{a}: n {s['n']} ({s['w']}-{s['l']}-{s['p']}), {s['nights']} nights"
        lines.append(
            head
            + f"; win {_f(s['win'], '.1%')} vs BE {_f(s['be'], '.1%')}; ROI {_f(s['roi'], '+.1%')}"
            f" [{_f(s['roi_lo'], '+.1%')}, {_f(s['roi_hi'], '+.1%')}] p {_f(s['p'], '.4f')}"
            + (
                f" Holm {_f(s['p_holm'], '.4f')}; halves "
                + (
                    "-"
                    if s["half_roi"] is None
                    else f"{s['half_roi'][0]:+.1%}/{s['half_roi'][1]:+.1%}"
                )
                + f" -> {s['verdict']}"
                if a != "REF"
                else " (reference)"
            )
        )
        lines.append(
            f"    CLV close {_f(c['mean'], '+.2f')} [{_f(c['lo'], '+.2f')}, {_f(c['hi'], '+.2f')}]"
            f" pos {_f(c['pos'], '.0%')} (n {c['n']}); CLV WH 0@09:00"
            f" {_f(s['clv_0900']['mean'], '+.2f')} (n {s['clv_0900']['n']})"
        )
    lines.append("Secondary (not tested):")
    for k, s in res["secondary"].items():
        if "diff" in s:
            lines.append(f"  {k}: {_f(s['diff'], '+.1%')}")
        else:
            lines.append(
                f"  {k}: n {s['n']} ({s['w']}-{s['l']}-{s['p']}) ROI {_f(s['roi'], '+.1%')}"
            )
    return "\n".join(lines)
