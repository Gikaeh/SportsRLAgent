"""Grading logic of the pre-registered "bet earlier" test of et-v1 (pure functions only).

Contract: docs/results/2026-12-02-bet-earlier-preregistration.md (Part B, the forward test; Part A
is `tools/bet_earlier_part_a.py`). Watch-only research: nothing here places, sizes or automates a
bet. I/O (captures, frozen inputs, the T log, the warehouse, the append-only jsonl files, the CLI)
is in `bet_earlier_cli.py`.

Steps, in spec order:
1. Night D-1, game day D (ESPN/Eastern date), first counted D = 2026-12-03. Games: D1 ncaab, season
   type 2/3, not postponed or canceled, tip >= 21:00 PT on D-1 + 60 min (`eligible`).
2. T line L_T, P_T: WH (`williamhill_us`) in the 18:00 PT capture ([18:00, 18:10]), else 17:30
   (flagged), else the night is out (`t_capture`). 21:00 line L_21, P_21: the 21:00 capture, else
   21:30, else 20:30 (flagged) (`l21_capture`). Quotes: `momentum_forward.valid_quotes` /
   `game_quotes` (events matched with `et_v2_lines.match_event`). Missing price -> -110.
3. Inputs at T (`inputs_at_t`): DS = `momentum_forward.pick_ds` over the frozen folders 1830, 1900,
   1930, else the T log; MB = `momentum_forward.mb_totals` (created_at <= T, age <= 36 h) in the
   same order. Nothing made after T is used (leak guard); no input as of T -> the night is out.
4. The et-v1 rule at L_T (`et_v2_score.base_side`, avg edge >= 4.0): qualification at T, not 21:00.
5. H1 (paired timing): g = toward(side, L_T, L_21), d = u(L_T, P_T) - u(L_21, P_21). H2: ROI at
   L_T, P_T. Day-clustered bootstrap (clusters = D, 10,000, seed 0). Verdict gate `verdict_ready`.

Readings of the text where it is not explicit (closest reading chosen; not amendments):
- T is the T capture's envelope time (request time, a few seconds after 18:00 PT); "created_at
  <= T" compares against it, as in the momentum test.
- Slot fallbacks are capture-level (as for T and in the momentum test): the 21:00 capture of the
  night is chosen once; a game WH doesn't quote in it has no 21:00 quote (unpaired), even if the
  21:30 capture quotes it.
- Inputs: per game, the first source in the order 1830, 1900, 1930, T log that yields a DS value
  as of T (and likewise MB). A row created after T is skipped, so an upserted v1 row falls back
  to v1-early as `pick_ds` does. The night is out when no game has both inputs as of T.
- The tip used for eligibility is the frozen start (first frozen folder, else the T log), else
  the warehouse start.
- "et-v1 at 21:00 on the same nights" (policy comparison): the same rule on the same inputs
  (made by ~14:05, so valid at 21:00 too) at L_21. Recorded per game (`side_21`).
- H1 n = graded pairs (pushes included). n_paired < 500 -> "inconclusive (underpowered)" whatever
  g shows; with n >= 500: PASS, else REVERSED (g's CI upper bound < 0), else inconclusive.
- A pick with no final 48 h after tip is "no result" and left out; before that it is pending, and
  the verdict waits for every pending pick on nights up to the cutoff.
- Date halves (H2) and the split: `momentum_forward.date_halves` (closest to n/2, ties earlier).
- Price-only effect: implied(P_21) - implied(P_T), + = the T price is cheaper.
- Not built: segment "oddspapi" (continuation (b) is the owner's call); every row is "oddsapi".
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from deepsports.analysis import momentum_forward as mf
from deepsports.analysis.et_v2_lines import ts
from deepsports.analysis.et_v2_score import (
    DEFAULT_PRICE,
    THRESHOLD,
    avg_edge,
    base_side,
    grade,
    implied,
    toward,
)

TEST_ID = "bet-earlier-2026-12-02"
SEGMENT = "oddsapi"
WH = mf.WH
FIRST_DAY = date(2026, 12, 3)
VERDICT_DAY = date(2027, 3, 14)  # Selection Sunday
EXTEND_DAY = date(2027, 4, 5)  # the national final: the one extension
MIN_N = 500
ALPHA = 0.05
REPS, SEED = mf.REPS, mf.SEED
T_SLOTS = ((time(18, 0), False), (time(17, 30), True))
L21_SLOTS = ((time(21, 0), False), (time(21, 30), True), (time(20, 30), True))
SLOT15 = time(15, 0)
FROZEN_ORDER = ("1830", "1900", "1930")
TLOG = "tlog"
LATE_TIP = timedelta(minutes=60)
OUT_STATUS = ("STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED")
NO_RESULT_AFTER = mf.NO_RESULT_AFTER

_iso = mf._iso


# ---------------------------------------------------------------- time + captures


def pick_slot(
    caps: Sequence[Mapping[str, Any]], night: date, slots: Sequence[tuple[time, bool]]
) -> tuple[Mapping, str, bool] | None:
    """(capture, 'HHMM', fallback): the earliest capture in the first slot window that has one."""
    for t, fallback in slots:
        hits = sorted((c for c in caps if mf.in_slot(c, night, t)), key=lambda c: c["ts"])
        if hits:
            return hits[0], f"{t.hour:02d}{t.minute:02d}", fallback
    return None


def t_capture(caps, d: date):
    """The T capture of night D-1: 18:00, else 17:30 (flagged); None = the night is out."""
    return pick_slot(caps, d - timedelta(days=1), T_SLOTS)


def l21_capture(caps, d: date):
    """The 21:00 capture of night D-1: 21:00, else 21:30, else 20:30 (flagged)."""
    return pick_slot(caps, d - timedelta(days=1), L21_SLOTS)


def c15_capture(caps, d: date):
    """The 15:00 capture (descriptive subset only; no fallback)."""
    return pick_slot(caps, d - timedelta(days=1), ((SLOT15, False),))


def t_due(d: date, now: datetime) -> bool:
    """True once the 18:00 window has closed (so the T capture choice is final)."""
    return now > mf.at_pt(d - timedelta(days=1), time(18, 0)) + mf.SLOT_WINDOW


def l21_due(d: date, now: datetime) -> bool:
    """True once the last 21:00 fallback window (21:30 + 10 min) has closed."""
    return now > mf.at_pt(d - timedelta(days=1), time(21, 30)) + mf.SLOT_WINDOW


def tip_cutoff(d: date) -> datetime:
    """Games must tip at or after 21:00 PT on D-1 + 60 min (both T and 21:00 bettable)."""
    return mf.at_pt(d - timedelta(days=1), time(21, 0)) + LATE_TIP


def eligible(g: Mapping[str, Any], d: date) -> bool:
    """D1 (both teams listed), ESPN day D, tip >= the cutoff, not postponed/canceled. Season type
    2/3 is applied by the query."""
    tip = g.get("tip") or g.get("start_time_utc")
    return (
        bool(g.get("d1"))
        and tip is not None
        and mf.espn_day(tip) == d
        and tip >= tip_cutoff(d)
        and g.get("status") not in OUT_STATUS
    )


# ---------------------------------------------------------------- inputs at T


def tlog_source(picks: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The T log's rows for one night as an input source (DS rows + a synthetic MB export per
    created_at, so `mb_totals` applies the same freshness test)."""
    ds: dict[str, list] = defaultdict(list)
    mb_by: dict[str, list] = defaultdict(list)
    for p in picks:
        gid = str(p["game_id"])
        if p.get("ds_total") is not None:
            ds[gid].append(
                {
                    "model_version": p.get("ds_version"),
                    "pred_total": p["ds_total"],
                    "created_at": p.get("ds_created_at"),
                }
            )
        if p.get("mb_total") is not None and p.get("mb_created_at"):
            mb_by[p["mb_created_at"]].append({"game_id": gid, "model": {"total": p["mb_total"]}})
    mbs = [{"created_at": k, "ncaab": {"games": v}} for k, v in mb_by.items()]
    return {"name": TLOG, "ds": dict(ds), "mb": mbs}


def frozen_source(name: str, ds_doc: Mapping | None, mb_doc: Mapping | None) -> dict[str, Any]:
    ds = None
    if ds_doc is not None:
        ds = {str(g["game_id"]): g.get("predictions") or [] for g in ds_doc.get("games") or []}
    return {"name": name, "ds": ds, "mb": [mb_doc] if mb_doc else []}


def inputs_at_t(
    gid: str, sources: Sequence[Mapping[str, Any]], t: datetime
) -> tuple[dict | None, dict | None]:
    """(ds, mb) for one game as of T: the first source (spec order) with a valid value.
    ds = pick_ds(...) + source; mb = {total, created_at, source}."""
    ds = mb = None
    for s in sources:
        if ds is None and s.get("ds") is not None:
            got = mf.pick_ds(s["ds"].get(gid) or [], t)
            if got is not None:
                ds = got | {"source": s["name"]}
        if mb is None:
            for doc in s.get("mb") or []:
                tot = mf.mb_totals(doc, t)
                if tot is not None and gid in tot:
                    mb = {
                        "total": tot[gid],
                        "created_at": _iso(ts(doc.get("created_at"))),
                        "source": s["name"],
                    }
                    break
        if ds is not None and mb is not None:
            break
    return ds, mb


# ---------------------------------------------------------------- one night


def _q(qs: Mapping[str, Mapping] | None, gid: str) -> list | None:
    if qs is None:
        return None
    wh = (qs.get(gid) or {}).get(WH)
    return None if wh is None else [wh[0], wh[1], wh[2]]


def side_price(q: Sequence | None, side: str | None) -> Any:
    if q is None or side is None:
        return None
    return q[1] if side == "over" else q[2]


def _name(team: Any) -> Any:
    if isinstance(team, Mapping):
        return team.get("display_name") or team.get("abbr")
    return team


def evaluate_night(
    d: date,
    t_cap: Mapping[str, Any],
    t_slot: str,
    t_fallback: bool,
    t_quotes: Mapping[str, Mapping],
    games: Sequence[Mapping[str, Any]],
    sources: Sequence[Mapping[str, Any]],
    l21: tuple[Mapping, str, bool] | None = None,
    q21: Mapping[str, Mapping] | None = None,
    q15: Mapping[str, Mapping] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Rows of night D: one per eligible game that qualifies at T (`side_t`) or at 21:00
    (`side_21`), with WH's raw quote [point, over price, under price] at T, 21:00 and 15:00.
    `games`: D's universe (game_id, tip, home, away, d1, status). Pure."""
    t = t_cap["ts"]
    keys = ("games", "eligible", "wh_t", "wh_21", "ds", "mb", "all_inputs", "picks_t",
            "paired", "over", "under", "picks_21", "picks_21_no_t")  # fmt: skip
    counts = dict.fromkeys(keys, 0)
    rows = []
    for g in games:
        gid = str(g["game_id"])
        counts["games"] += 1
        if not eligible(g, d):
            continue
        counts["eligible"] += 1
        wt, w21 = _q(t_quotes, gid), _q(q21, gid)
        ds, mb = inputs_at_t(gid, sources, t)
        counts["wh_t"] += wt is not None
        counts["wh_21"] += w21 is not None
        counts["ds"] += ds is not None
        counts["mb"] += mb is not None
        if ds is None or mb is None:
            continue
        counts["all_inputs"] += 1
        side_t = None if wt is None else base_side(ds["total"], mb["total"], wt[0], THRESHOLD)
        side_21 = None if w21 is None else base_side(ds["total"], mb["total"], w21[0], THRESHOLD)
        if side_t is None and side_21 is None:
            continue
        if side_t is not None:
            counts["picks_t"] += 1
            counts[side_t] += 1
            counts["paired"] += w21 is not None
        if side_21 is not None:
            counts["picks_21"] += 1
            counts["picks_21_no_t"] += wt is None
        rows.append(
            {
                "test": TEST_ID,
                "segment": SEGMENT,
                "day": d.isoformat(),
                "game_id": gid,
                "away": _name(g.get("away")),
                "home": _name(g.get("home")),
                "tip_utc": _iso(g.get("tip") or g.get("start_time_utc")),
                "t_ts": _iso(t),
                "t_slot": t_slot,
                "t_fallback": t_fallback,
                "l21_ts": _iso(l21[0]["ts"]) if l21 else None,
                "l21_slot": l21[1] if l21 else None,
                "l21_fallback": l21[2] if l21 else None,
                "side_t": side_t,
                "side_21": side_21,
                "wh_t": wt,
                "wh_21": w21,
                "wh_15": _q(q15, gid),
                "avg_edge_t": None
                if side_t is None
                else round(avg_edge(side_t, ds["total"], mb["total"], wt[0]), 2),
                "ds_total": round(ds["total"], 2),
                "ds_version": ds["version"],
                "ds_created_at": ds["created_at"],
                "ds_source": ds["source"],
                "mb_total": round(mb["total"], 2),
                "mb_created_at": mb["created_at"],
                "mb_source": mb["source"],
            }
        )
    return rows, counts


def t_picks(rows: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [r for r in rows if r.get("side_t")]


# ---------------------------------------------------------------- grading


def _at(side: str, q: Sequence | None, final: float, close: float | None) -> dict | None:
    if q is None:
        return None
    price = side_price(q, side)
    pnl, win, be = grade(side, q[0], price, final)
    return {
        "line": q[0],
        "price": DEFAULT_PRICE if price is None else price,
        "pnl": round(pnl, 6),
        "win": win,
        "be": round(be, 6),
        "clv_close": None if close is None else toward(side, q[0], close),
    }


def grade_row(
    row: Mapping[str, Any], final: float, close: float | None, graded_at: datetime
) -> dict[str, Any]:
    """Grade row of one game: the T pick at T, at 21:00 and at 15:00 (same side), with g and d;
    the 21:00 pick at L_21 (policy comparison). Pushes pay 0; missing price -> -110."""
    out: dict[str, Any] = {
        "test": TEST_ID,
        "day": row["day"],
        "game_id": row["game_id"],
        "graded_at": _iso(graded_at),
        "final_total": final,
        "close": close,
        "t": None,
        "t21": None,
        "t15": None,
        "g": None,
        "d": None,
        "price_gain": None,
        "p21": None,
    }
    st = row.get("side_t")
    if st:
        out["t"] = _at(st, row["wh_t"], final, close)
        out["t21"] = _at(st, row.get("wh_21"), final, close)
        out["t15"] = _at(st, row.get("wh_15"), final, close)
        if out["t21"] is not None:
            out["g"] = toward(st, row["wh_t"][0], row["wh_21"][0])
            out["d"] = round(out["t"]["pnl"] - out["t21"]["pnl"], 6)
            out["price_gain"] = round(implied(out["t21"]["price"]) - implied(out["t"]["price"]), 6)
    if row.get("side_21"):
        out["p21"] = _at(row["side_21"], row.get("wh_21"), final, close)
    return out


def pick_state(row: Mapping[str, Any], graded: bool, now: datetime) -> str:
    """graded | pending | no_result (no final 48 h after tip)."""
    if graded:
        return "graded"
    tip = ts(row.get("tip_utc"))
    return "pending" if tip is None or now - tip < NO_RESULT_AFTER else "no_result"


first_by_key = mf.first_by_key


# ---------------------------------------------------------------- statistics


def _mean(xs: Sequence[float]) -> float:
    return statistics.fmean(xs) if xs else math.nan


def shares(xs: Sequence[float]) -> dict[str, float]:
    n = len(xs)
    if not n:
        return {"pos": math.nan, "zero": math.nan, "neg": math.nan}
    return {
        "pos": sum(x > 0 for x in xs) / n,
        "zero": sum(x == 0 for x in xs) / n,
        "neg": sum(x < 0 for x in xs) / n,
    }


def joined(
    rows: Iterable[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    cutoff: date | None = None,
) -> list[dict[str, Any]]:
    """Graded rows on nights FIRST_DAY .. cutoff: {day, row, grade}."""
    out = []
    for r in rows:
        d = date.fromisoformat(r["day"])
        if d < FIRST_DAY or (cutoff is not None and d > cutoff):
            continue
        g = grades.get((r["day"], str(r["game_id"])))
        if g is not None:
            out.append({"day": r["day"], "row": r, "grade": g})
    return out


def h1_rows(j: Sequence[Mapping]) -> list[Mapping]:
    return [x for x in j if x["grade"].get("t") is not None and x["grade"].get("t21") is not None]


def h2_rows(j: Sequence[Mapping]) -> list[Mapping]:
    return [x for x in j if x["grade"].get("t") is not None]


def _arm(j: Sequence[Mapping], key: str) -> list[dict]:
    return [{**x["grade"][key], "day": x["day"]} for x in j if x["grade"].get(key) is not None]


def h1_test(j: Sequence[Mapping], reps: int = REPS, seed: int = SEED) -> dict[str, Any]:
    """H1 on paired picks: g's mean, 95% CI and shares; d's mean, 95% CI, one-sided p; verdict."""
    pairs = h1_rows(j)
    days = [x["day"] for x in pairs]
    g = [float(x["grade"]["g"]) for x in pairs]
    d = [float(x["grade"]["d"]) for x in pairs]
    n = len(pairs)
    g_lo, g_hi = mf.boot_mean(days, g, reps, seed) if n else (math.nan, math.nan)
    db = mf.boot_roi(days, d, reps, seed)
    out = {
        "n": n,
        "nights": len(set(days)),
        "g_mean": _mean(g),
        "g_lo": g_lo,
        "g_hi": g_hi,
        "g_shares": shares(g),
        "d_mean": _mean(d),
        "d_lo": db["roi_lo"],
        "d_hi": db["roi_hi"],
        "d_p": db["p"],
        "price_gain": _mean([float(x["grade"]["price_gain"]) for x in pairs]),
        "at_t": mf.record(_arm(pairs, "t")),
        "at_21": mf.record(_arm(pairs, "t21")),
        "clv_t": mf.clv_summary(_arm(pairs, "t"), "clv_close", reps),
        "clv_21": mf.clv_summary(_arm(pairs, "t21"), "clv_close", reps),
    }
    out["verdict"], out["units_confirmed"] = h1_verdict(out)
    return out


def h1_verdict(s: Mapping[str, Any]) -> tuple[str, bool]:
    if s["n"] < MIN_N:
        return "inconclusive (underpowered)", False
    if s["g_lo"] > 0 and s["d_mean"] > 0:
        return "PASS", bool(s["d_p"] < ALPHA)
    if s["g_hi"] < 0:
        return "REVERSED", False
    return "inconclusive", False


def h2_test(j: Sequence[Mapping], reps: int = REPS, seed: int = SEED) -> dict[str, Any]:
    """H2 on every T pick: record and ROI at L_T, P_T, 95% CI, one-sided p, halves; verdict."""
    rows = _arm(h2_rows(j), "t")
    s = mf.record(rows)
    s |= mf.boot_roi([r["day"] for r in rows], [r["pnl"] for r in rows], reps, seed)
    halves = mf.date_halves(rows)
    s["half_roi"] = None if halves is None else [mf.roi(halves[0]), mf.roi(halves[1])]
    s["halves_ok"] = s["half_roi"] is not None and all(h > 0 for h in s["half_roi"])
    s["clv_close"] = mf.clv_summary(rows, "clv_close", reps)
    ok = s["n"] >= MIN_N and s["p"] < ALPHA and s["halves_ok"]
    s["pass"] = bool(ok)
    s["verdict"] = "PASS" if ok else ("inconclusive (underpowered)" if s["n"] < MIN_N else "FAIL")
    return s


# ---------------------------------------------------------------- verdict gate


def verdict_ready(
    rows: Sequence[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    now: datetime,
    final: bool = False,
) -> tuple[bool, date | None, str]:
    """(ready, cutoff night, reason). One look: nights D = 2026-12-03 .. 2027-03-14 once every
    T pick there is final or 48 h past tip; if n_paired < 500 then, extend once to 2027-04-05 and
    judge there whatever n is. final=True (collection stopped for good): the last night with data.
    Never while a T pick on a night <= cutoff is pending."""
    picks = [r for r in t_picks(rows) if date.fromisoformat(r["day"]) >= FIRST_DAY]
    today = now.astimezone(mf.PT).date()

    def pending(cut: date) -> int:
        return sum(
            pick_state(r, (r["day"], str(r["game_id"])) in grades, now) == "pending"
            for r in picks
            if date.fromisoformat(r["day"]) <= cut
        )

    def n_paired(cut: date) -> int:
        return len(h1_rows(joined(picks, grades, cut)))

    if today > VERDICT_DAY:
        p = pending(VERDICT_DAY)
        if p:
            return False, VERDICT_DAY, f"D = {VERDICT_DAY} reached, but {p} picks are pending"
        n = n_paired(VERDICT_DAY)
        if n >= MIN_N:
            return True, VERDICT_DAY, f"D = {VERDICT_DAY}, n_paired {n}"
        if today > EXTEND_DAY:
            p = pending(EXTEND_DAY)
            if p:
                return False, EXTEND_DAY, f"extended to {EXTEND_DAY}, but {p} picks are pending"
            return True, EXTEND_DAY, f"extended once (n_paired {n} < {MIN_N} at {VERDICT_DAY})"
        if not final:
            return False, EXTEND_DAY, f"n_paired {n} < {MIN_N} at {VERDICT_DAY}: extended once"
    if final:
        if not picks:
            return False, None, "no T picks"
        last = min(max(date.fromisoformat(r["day"]) for r in picks), EXTEND_DAY)
        p = pending(last)
        if p:
            return False, last, f"collection stopped (--final), but {p} picks are pending"
        return True, last, "collection stopped for good (--final)"
    return False, None, f"verdict after D = {VERDICT_DAY} (no outcome statistics before then)"


# ---------------------------------------------------------------- the report


def run_test(
    rows: Sequence[Mapping[str, Any]],
    grades: Mapping[tuple[str, str], Mapping],
    cutoff: date,
    owner_bets: Sequence[Mapping[str, Any]] = (),
    reps: int = REPS,
    seed: int = SEED,
) -> dict[str, Any]:
    """H1, H2 and everything the spec reports with them. Call only once `verdict_ready` holds."""
    j = joined(rows, grades, cutoff)
    res: dict[str, Any] = {
        "test": TEST_ID,
        "cutoff": cutoff.isoformat(),
        "H1": h1_test(j, reps, seed),
        "H2": h2_test(j, reps, seed),
    }
    tp = h2_rows(j)

    def split(name, pred):
        sub = [x for x in tp if pred(x["row"])]
        res["splits"][name] = {
            "H1": h1_summary(sub, reps, seed),
            "H2": mf.record(_arm(sub, "t")),
        }

    res["splits"] = {}
    split("over", lambda r: r["side_t"] == "over")
    split("under", lambda r: r["side_t"] == "under")
    split("Nov-Dec", lambda r: r["day"][5:7] in ("11", "12"))
    split("Jan on", lambda r: r["day"][5:7] not in ("11", "12"))
    split("segment oddsapi", lambda r: r.get("segment", SEGMENT) == "oddsapi")
    split("segment oddspapi", lambda r: r.get("segment") == "oddspapi")
    split("T 18:00", lambda r: not r["t_fallback"])
    split("T fallback 17:30", lambda r: r["t_fallback"])
    split("21:00 fallback", lambda r: bool(r.get("l21_fallback")))

    p21 = _arm([x for x in j if x["grade"].get("p21") is not None], "p21")
    at_t = _arm(tp, "t")
    nights = {x["day"] for x in j}

    def per_night(xs):
        return mf.record(xs) | {
            "units_per_night": sum(r["pnl"] for r in xs) / len(nights) if nights else math.nan
        }

    res["policy"] = {
        "nights": len(nights),
        "bet at T": per_night(at_t),
        "bet at 21:00": per_night(p21),
        "T picks not qualifying at 21:00": mf.record(
            _arm([x for x in tp if x["row"].get("side_21") != x["row"]["side_t"]], "t")
        ),
        "21:00 picks with no WH quote at T": mf.record(
            _arm([x for x in j if x["row"].get("side_21") and x["row"].get("wh_t") is None], "p21")
        ),
    }
    s15 = [x for x in tp if x["grade"].get("t15") is not None and x["grade"].get("t21")]
    res["subset_15"] = {
        "at 15:00": mf.record(_arm(s15, "t15")),
        "at 21:00": mf.record(_arm(s15, "t21")),
        "line gain 15 vs 21": _mean(
            [toward(x["row"]["side_t"], x["row"]["wh_15"][0], x["row"]["wh_21"][0]) for x in s15]
        ),
    }
    res["owner_real_number"] = owner_number(tp, owner_bets)
    return res


def h1_summary(j: Sequence[Mapping], reps: int, seed: int) -> dict[str, Any]:
    pairs = h1_rows(j)
    if not pairs:
        return {"n": 0}
    s = h1_test(j, reps, seed)
    return {k: s[k] for k in ("n", "g_mean", "g_lo", "g_hi", "d_mean", "d_lo", "d_hi", "d_p")}


def owner_number(tp: Sequence[Mapping], owner_bets: Sequence[Mapping]) -> dict[str, Any]:
    """et-v1's official 21:00 line (screenshot first, `line_source`) vs L_T on shared games, same
    side: mean toward(side, L_T, official) (+ = L_T was the better number). Descriptive."""
    by = {str(b["game_id"]): b for b in owner_bets}
    gains, src = [], Counter()
    for x in tp:
        b = by.get(str(x["row"]["game_id"]))
        if b is None or b.get("side") != x["row"]["side_t"] or b.get("line") is None:
            continue
        gains.append(toward(x["row"]["side_t"], x["row"]["wh_t"][0], float(b["line"])))
        src[b.get("line_source") or "?"] += 1
    return {"n": len(gains), "mean_gain": _mean(gains), **shares(gains), "line_source": dict(src)}


# ---------------------------------------------------------------- rendering


def _f(v, fmt):
    return mf._f(v, fmt)


def _rec(s: Mapping[str, Any]) -> str:
    return (
        f"n {s['n']} ({s['w']}-{s['l']}-{s['p']}), win {_f(s['win'], '.1%')} vs BE"
        f" {_f(s['be'], '.1%')}, ROI {_f(s['roi'], '+.1%')}"
    )


def render_verdict(res: Mapping[str, Any]) -> str:
    h1, h2 = res["H1"], res["H2"]
    gs = h1["g_shares"]
    lines = [
        f"Bet-earlier verdict ({res['test']}; nights {FIRST_DAY} .. {res['cutoff']}; watch-only)",
        f"H1 (paired, T vs 21:00): n {h1['n']} on {h1['nights']} nights -> {h1['verdict']}"
        + (" (units confirmed)" if h1["units_confirmed"] else ""),
        f"  g {_f(h1['g_mean'], '+.3f')} pts [{_f(h1['g_lo'], '+.3f')}, {_f(h1['g_hi'], '+.3f')}]"
        f"; > 0 {_f(gs['pos'], '.0%')}, = 0 {_f(gs['zero'], '.0%')}, < 0 {_f(gs['neg'], '.0%')}",
        f"  d {_f(h1['d_mean'], '+.4f')} u [{_f(h1['d_lo'], '+.4f')}, {_f(h1['d_hi'], '+.4f')}]"
        f" p {_f(h1['d_p'], '.4f')}; price-only {_f(h1['price_gain'], '+.4f')}",
        f"  at T:     {_rec(h1['at_t'])}; CLV {_f(h1['clv_t']['mean'], '+.2f')}",
        f"  at 21:00: {_rec(h1['at_21'])}; CLV {_f(h1['clv_21']['mean'], '+.2f')}",
        f"H2 (every T pick at L_T): {_rec(h2)} [{_f(h2['roi_lo'], '+.1%')},"
        f" {_f(h2['roi_hi'], '+.1%')}] p {_f(h2['p'], '.4f')}; halves "
        + ("-" if h2["half_roi"] is None else "/".join(f"{h:+.1%}" for h in h2["half_roi"]))
        + f"; CLV {_f(h2['clv_close']['mean'], '+.2f')} -> {h2['verdict']}",
        "Splits (not tested):",
    ]
    for k, s in res["splits"].items():
        h = s["H1"]
        g = "-" if not h.get("n") else f"g {_f(h['g_mean'], '+.3f')}, d {_f(h['d_mean'], '+.4f')}"
        lines.append(f"  {k}: H1 n {h.get('n', 0)} {g}; H2 {_rec(s['H2'])}")
    lines.append(f"Policy (units per night over {res['policy']['nights']} nights):")
    for k, s in res["policy"].items():
        if k == "nights":
            continue
        upn = s.get("units_per_night")
        lines.append(f"  {k}: {_rec(s)}" + ("" if upn is None else f", {upn:+.2f} u/night"))
    s15 = res["subset_15"]
    lines.append(
        f"15:00 subset: at 15:00 {_rec(s15['at 15:00'])}; at 21:00 {_rec(s15['at 21:00'])};"
        f" line gain {_f(s15['line gain 15 vs 21'], '+.3f')}"
    )
    o = res["owner_real_number"]
    lines.append(
        f"Owner's real number (et-v1 21:00 line vs L_T, same side): n {o['n']},"
        f" mean {_f(o['mean_gain'], '+.3f')} pts ({o['line_source']})"
    )
    return "\n".join(lines)


# ---------------------------------------------------------------- status (counts only)


def status_text(infos: Sequence[Mapping], rows: Sequence[Mapping], states: Mapping) -> str:
    """Coverage only: nights, T/21:00 slots and fallbacks, input sources, picks, pairs,
    over/under counts, graded/pending. Never ROI, win rate, CLV or line gain."""
    lines = [f"Bet-earlier status ({TEST_ID}; watch-only, counts only)"]
    lines.append(
        "night D    | T     fb | 21:00 fb | inputs        | elig WH_T | picks o/u | paired"
    )
    tot = Counter()
    for info in infos:
        d = info["day"]
        nr = [r for r in rows if r["day"] == d and r.get("side_t")]
        if "t_slot" not in info:
            lines.append(f"{d} | {info['status']}")
            tot["nights_out"] += not info["status"].startswith("waiting")
            continue
        c = info.get("counts") or {}
        l21 = info.get("l21_slot")
        l21s = (
            "-   " if not l21 else f"{l21[:2]}:{l21[2:]}{'F' if info.get('l21_fallback') else ' '}"
        )
        src = ",".join(f"{k}{v}" for k, v in sorted((info.get("sources") or {}).items())) or "-"
        ov = sum(r["side_t"] == "over" for r in nr)
        paired = sum(r.get("wh_21") is not None for r in nr)
        lines.append(
            f"{d} | {info['t_slot'][:2]}:{info['t_slot'][2:]} {'F' if info['t_fallback'] else ' '}"
            f"  | {l21s}   | {src:<13} | {c.get('eligible', 0):4d} {c.get('wh_t', 0):4d}"
            f" | {len(nr):3d} {ov}/{len(nr) - ov}"
            f" | {paired:4d}" + ("" if info["status"].startswith("ok") else f"  {info['status']}")
        )
        tot["nights"] += 1
        tot["t_fallback"] += bool(info["t_fallback"])
        tot["l21_fallback"] += bool(info.get("l21_fallback"))
        tot["no_l21"] += not l21
        tot["picks"] += len(nr)
        tot["over"] += ov
        tot["paired"] += paired
    st = Counter(states.values())
    lines.append(
        f"totals: {tot['nights']} nights with T ({tot['t_fallback']} T fallback,"
        f" {tot['l21_fallback']} 21:00 fallback, {tot['no_l21']} without 21:00),"
        f" {tot['nights_out']} out; T picks {tot['picks']} ({tot['over']} over /"
        f" {tot['picks'] - tot['over']} under), paired {tot['paired']}"
    )
    lines.append(
        f"T picks graded {st['graded']}, pending {st['pending']}, no result {st['no_result']}"
    )
    lines.append(
        f"verdict: after D = {VERDICT_DAY} (n_paired >= {MIN_N}, else extended once to"
        f" {EXTEND_DAY}); no outcome statistics before then"
    )
    return "\n".join(lines)
