"""Grading logic of the pre-registered parlay-leg forward test F1-F4 (pure functions only).

Contract: docs/results/2026-11-29-parlay-forward-preregistration.md. Watch-only research: nothing
here places, sizes or automates a bet. I/O (warehouse, Circa grab files, Odds API live captures,
et-v1's bets.jsonl, the append-only jsonl files, the CLI) is in `parlay_forward_cli.py`. Statistics
(day-clustered bootstrap, Holm, date halves) are reused from `momentum_forward`.

Rules (spec "Rules"), each a leg = one game, one side:
- F1 (`f1_qualifies`): college, both teams D1, venue elevation >= 1,200 m; the over at the close.
- F2 (`f2_side`, Amendment 1 = discovery rule N05): NBA, rest = days between the team's games
  (back-to-back = 1); min(rest, 4) - min(opp rest, 4) >= 2 and opp rest <= 2; the rested team ATS
  at the close.
- F3 (`f3_side`, Amendment 1 = the soft-line study's Circa cell): college totals, Circa (OddsPapi
  grab file) >= 1 point better than Pinnacle in the live capture of the 30-min slot the grab falls
  in; graded at Circa's line and price.
- F4 (`f4_group`): et-v1's logged bets split by shooting luck (`shooting_luck`): "disagree" =
  over & luck >= +5.95 or under & luck <= -4.20; everything else (luck undefined included) "keep".

Readings of the text where it is not explicit (closest reading chosen; not amendments; also in
docs/DECISIONS.md 2026-11-29):
- D = the US/Eastern date of the warehouse tip (ESPN date) for every test, et-v1 included (its
  `game_date` is the Pacific date). Counted: D 2026-12-01..2027-03-08 (college), ..2027-04-11
  (NBA). "Postseason excluded" = season_type 2 only (conference tournaments before 03-08 with
  season_type 2 stay in, as the date bound implies).
- Close / opener: the latest `closing` row (by captured_at) / the earliest `opening` row; the
  needed field (total or home spread) must be on that row, else the leg has no line ("no_close").
  Price: the row's price for the side, else -110.
- F2 rest as N05 (situational/build.py): NBA season_type 2 games only, per team and season in
  tip order, days between the venue-local dates (venue tz, else UTC-5); the season's first game
  has no rest. One deviation from N05's code: postponed/canceled rows are not games played (N05
  counted them; ~4 rows a season).
- F3 as the soft-line study (softline/s2_analyze.py `vs_pin`, s1_build.py): every
  `books/circa/*.json` day file; grab time t = `grabbed_at`; slot = t floored to the 30-min grid;
  the capture file named for that slot, used only if its envelope timestamp is within 30 min of
  the slot. No capture at the slot (weekend ~08:05 grabs: the first capture is 09:00) -> no Pinnacle
  that day, no fall back. Circa: a game's total needs both an over and an under line, equal, price
  missing -> -110. Pinnacle: events with commence_time after the capture, over point == under
  point, total 100-220, both prices present; one Odds API event per game per capture (the first
  event in the file with any valid row wins); events matched to warehouse games with
  `et_v2_lines.match_event` among college games tipping within 4 h. A game is a leg under its own
  ESPN date; a game in two day files counts once (the first file).
- F4: et-v1 rows with rule_version et-v1, first row per game_id; luck from games final before D.
- n = graded legs (pushes included). A leg without a final 48 h after tip is "no_result" and left
  out. F4's n rule: >= 40 disagreeing legs (it replaces n >= 100 for F4).
- F4 date halves: all graded F4 legs split by night; the difference must be > 0 in each half.
- Verdict: from D 2027-04-12 (US/Eastern) on with no leg pending, or with `final`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np

from deepsports.analysis.et_v2_lines import ET, ts
from deepsports.analysis.et_v2_score import DEFAULT_PRICE, day_weights, grade, implied, payout
from deepsports.analysis.momentum_forward import (
    boot_roi,
    date_halves,
    holm_adjusted,
    record,
    roi,
)
from deepsports.analysis.shooting_luck import luck_disagrees

TEST_ID = "parlay-forward-2026-11-29"
TESTS = ("F1", "F2", "F3", "F4")
LEAGUE = {"F1": "ncaab", "F2": "nba", "F3": "ncaab", "F4": "ncaab"}
START = date(2026, 12, 1)
END = {"ncaab": date(2027, 3, 8), "nba": date(2027, 4, 11)}
VERDICT_AFTER = date(2027, 4, 11)
ELEV_M, ELEV_HI_M = 1200, 1500
REST_GAP, OPP_REST_MAX, REST_CLIP = 2, 2, 4
CIRCA_EDGE = 1.0
PIN, WH = "pinnacle", "williamhill_us"
SLOT_MAX_GAP = timedelta(minutes=60)  # grab time - slot (always < 30 min on a 30-min grid)
SLOT_TOL = timedelta(minutes=30)  # |capture envelope time - slot|
MATCH_HOURS = 4
SANE_TOTAL = (100.0, 220.0)
MIN_N = 100
F4_MIN_DISAGREE = 40
ALPHA = 0.05
REPS, SEED = 10_000, 0
NO_RESULT_AFTER = timedelta(hours=48)
STATES = ("graded", "no_close", "no_result")


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    return v.astimezone(UTC).isoformat() if isinstance(v, datetime) else str(v)


def espn_day(tip: datetime) -> date:
    return tip.astimezone(ET).date()


def in_period(league: str, d: date) -> bool:
    return START <= d <= END[league]


# ---------------------------------------------------------------- rules


def f1_qualifies(home_d1: bool, away_d1: bool, elevation_m: float | None) -> bool:
    return bool(home_d1 and away_d1 and elevation_m is not None and elevation_m >= ELEV_M)


def rest_edge(rest: int | None, opp_rest: int | None) -> int | None:
    """N05's edge: min(rest, 4) - min(opp rest, 4), rest in days between games (B2B = 1)."""
    if rest is None or opp_rest is None:
        return None
    return min(rest, REST_CLIP) - min(opp_rest, REST_CLIP)


def f2_side(home_rest: int | None, away_rest: int | None) -> str | None:
    """N05: the side with edge >= 2 whose opponent's rest is <= 2 days."""
    e = rest_edge(home_rest, away_rest)
    if e is None:
        return None
    if e >= REST_GAP and away_rest <= OPP_REST_MAX:
        return "home"
    if -e >= REST_GAP and home_rest <= OPP_REST_MAX:
        return "away"
    return None


def f3_side(circa: float | None, pin: float | None) -> str | None:
    """over if Circa's total <= Pinnacle - 1, under if >= Pinnacle + 1 (the study's `favor`)."""
    if circa is None or pin is None:
        return None
    if pin - circa >= CIRCA_EDGE:
        return "over"
    if circa - pin >= CIRCA_EDGE:
        return "under"
    return None


def slot_of(t: datetime) -> datetime | None:
    """The live-capture slot of a grab: t floored to the 30-min UTC grid (within 60 min)."""
    u = t.astimezone(UTC)
    s = u.replace(minute=0 if u.minute < 30 else 30, second=0, microsecond=0)
    return s if u - s <= SLOT_MAX_GAP else None


def circa_totals(lines: Iterable[Any]) -> dict[str, tuple[float, Any, Any]]:
    """game_id -> (total, over price, under price) from a grab file's lines: both sides present
    with the same total; a missing price -> -110 (the study's `feed_quotes`). League is checked
    against the warehouse game by the caller."""
    by: dict[str, dict[str, tuple[float, Any]]] = {}
    for x in lines:
        if not isinstance(x, Mapping) or not x.get("game_id") or x.get("market") != "total":
            continue
        if x.get("line") is None or x.get("side") not in ("over", "under"):
            continue
        by.setdefault(str(x["game_id"]), {})[x["side"]] = (
            float(x["line"]),
            x.get("price") or DEFAULT_PRICE,
        )
    out = {}
    for gid, s in by.items():
        if "over" in s and "under" in s and s["over"][0] == s["under"][0]:
            out[gid] = (s["over"][0], s["over"][1], s["under"][1])
    return out


def _sane(v: Any) -> bool:
    return v is not None and SANE_TOTAL[0] <= float(v) <= SANE_TOTAL[1]


def _event_rows(ev: Mapping[str, Any]) -> list[tuple[str, str, float, Any, Any]]:
    """Valid pre-game (book, market, point, a price, b price) rows of an event, as s1_build `parse`
    (totals: over point == under point, 100-220; spreads: home point == -away point, |pt| <= 60)."""
    rows = []
    for bk in ev.get("bookmakers") or []:
        for mk in bk.get("markets") or []:
            oc = mk.get("outcomes") or []
            if mk.get("key") == "totals":
                by = {(o.get("name") or "").lower(): o for o in oc}
                ov, un = by.get("over"), by.get("under")
                if (
                    not ov
                    or not un
                    or ov.get("point") is None
                    or ov.get("point") != un.get("point")
                ):
                    continue
                if not _sane(ov["point"]):
                    continue
                rows.append((bk.get("key"), "total", float(ov["point"]), ov.get("price"),
                             un.get("price")))  # fmt: skip
            elif mk.get("key") == "spreads":
                by = {o.get("name"): o for o in oc}
                h, a = by.get(ev.get("home_team")), by.get(ev.get("away_team"))
                if not h or not a or h.get("point") is None or a.get("point") is None:
                    continue
                if h["point"] != -a["point"] or abs(h["point"]) > 60:
                    continue
                rows.append((bk.get("key"), "spread", float(h["point"]), h.get("price"),
                             a.get("price")))  # fmt: skip
    return rows


def pinnacle_totals(
    capture: Mapping[str, Any], games: Sequence[Mapping[str, Any]], match
) -> dict[str, float]:
    """game_id -> Pinnacle's total in one capture (the study's live quotes). Events tipping after
    the capture time; the first event per game with any valid row claims the game; Pinnacle needs
    both prices. `match(event, candidates)` -> (game_id, swapped); candidates = games tipping
    within 4 h of the event."""
    snap = capture.get("ts")
    by_hour: dict[int, list] = {}
    for g in games:
        by_hour.setdefault(int(g["start_time_utc"].timestamp() // 3600), []).append(g)
    claimed: dict[str, Any] = {}
    out: dict[str, float] = {}
    for ev in capture.get("data") or []:
        start = ts(ev.get("commence_time"))
        if start is None or snap is None or start <= snap:
            continue
        rows = _event_rows(ev)
        if not rows:
            continue
        e = {"event_id": ev.get("id"), "commence_time": start,
             "home_team": ev.get("home_team"), "away_team": ev.get("away_team")}  # fmt: skip
        h = int(start.timestamp() // 3600)
        cands = [g for k in range(h - MATCH_HOURS, h + MATCH_HOURS + 1) for g in by_hour.get(k, [])]
        gid, _ = match(e, cands)
        if gid is None or claimed.setdefault(gid, e["event_id"]) != e["event_id"]:
            continue
        for book, mkt, pt, pa, pb in rows:
            if book == PIN and mkt == "total" and pa is not None and pb is not None:
                out[gid] = pt
    return out


def f4_group(side: str, luck: float | None) -> str:
    return "disagree" if luck_disagrees(side, luck) else "keep"


# ---------------------------------------------------------------- grading


def _graded(pnl: float, win: int | None, be: float, line: float, price: Any) -> dict[str, Any]:
    return {
        "line": line,
        "price": DEFAULT_PRICE if price is None else price,
        "pnl": round(pnl, 6),
        "win": win,
        "be": round(be, 6),
    }


def grade_total(side: str, line: float, price: Any, final_total: float) -> dict[str, Any]:
    return _graded(*grade(side, line, price, final_total), line, price)


def grade_spread(side: str, line: float, price: Any, home: float, away: float) -> dict[str, Any]:
    """`line` = the side's own spread (home: spread_home; away: -spread_home)."""
    p = DEFAULT_PRICE if price is None else price
    margin = (home - away) if side == "home" else (away - home)
    d = margin + line
    if d == 0:
        return _graded(0.0, None, implied(p), line, price)
    return _graded(payout(p) if d > 0 else -1.0, int(d > 0), implied(p), line, price)


def spread_line(row: Mapping[str, Any] | None, side: str) -> tuple[float, Any] | None:
    """(line, price) of `side` on an odds row (spread_home, spread_home/away_price)."""
    if row is None or row.get("spread_home") is None:
        return None
    sh = float(row["spread_home"])
    if side == "home":
        return sh, row.get("spread_home_price")
    return -sh, row.get("spread_away_price")


def total_line(row: Mapping[str, Any] | None, side: str) -> tuple[float, Any] | None:
    if row is None or row.get("over_under") is None:
        return None
    return float(row["over_under"]), row.get(f"{side}_price")


def grade_at(leg: Mapping[str, Any], at: tuple[float, Any] | None, final: Mapping[str, Any]):
    """Grade a leg at (line, price); None without a line."""
    if at is None:
        return None
    line, price = at
    if leg["market"] == "total":
        return grade_total(leg["side"], line, price, final["home"] + final["away"])
    return grade_spread(leg["side"], line, price, final["home"], final["away"])


def leg_state(tip: datetime | None, final: Mapping | None, main: Mapping | None, now: datetime):
    """graded | no_close (final, no line to grade at) | no_result (no final 48 h after tip) |
    pending."""
    if final is not None:
        return "graded" if main is not None else "no_close"
    if tip is not None and now - tip >= NO_RESULT_AFTER:
        return "no_result"
    return "pending"


def key_of(r: Mapping[str, Any]) -> tuple[str, str, str]:
    return str(r["test"]), str(r["day"]), str(r["game_id"])


def first_by_key(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[str, str, str], Mapping]:
    """Append-only files: the first row per (test, day, game_id) wins."""
    out: dict[tuple[str, str, str], Mapping] = {}
    for r in rows:
        out.setdefault(key_of(r), r)
    return out


# ---------------------------------------------------------------- the test


def graded_rows(legs: Iterable[Mapping[str, Any]], test: str, at: str = "main") -> list[dict]:
    """Rows {day, pnl, win, be, leg} of a test's graded legs, at its line (`main`) or a secondary
    line name in `alt`. Legs outside the counted period never get written."""
    out = []
    for g in legs:
        if g["test"] != test or g["state"] != "graded":
            continue
        r = g["main"] if at == "main" else (g.get("alt") or {}).get(at)
        if r is not None:
            out.append({**r, "day": g["day"], "leg": g})
    return out


def boot_diff(
    keep: Sequence[Mapping[str, Any]],
    dis: Sequence[Mapping[str, Any]],
    reps: int = REPS,
    seed: int = SEED,
) -> dict[str, float]:
    """Day-clustered bootstrap of ROI(keep) - ROI(disagree): the same resampled days for both
    groups. 95% CI and p = share of resamples with the difference <= 0."""
    if not keep or not dis:
        return {"diff_lo": math.nan, "diff_hi": math.nan, "p": math.nan}
    days = [r["day"] for r in keep] + [r["day"] for r in dis]
    w, idx = day_weights(days, reps, seed)
    k = w.shape[1]
    nk = len(keep)
    ik, idd = idx[:nk], idx[nk:]
    xk = np.asarray([r["pnl"] for r in keep], float)
    xd = np.asarray([r["pnl"] for r in dis], float)

    def ratio(ii, x):
        num = w @ np.bincount(ii, weights=x, minlength=k)
        den = w @ np.bincount(ii, minlength=k).astype(float)
        return np.where(den > 0, num / np.maximum(den, 1), np.nan)

    diff = ratio(ik, xk) - ratio(idd, xd)
    ok = diff[~np.isnan(diff)]
    if len(ok) == 0:
        return {"diff_lo": math.nan, "diff_hi": math.nan, "p": math.nan}
    lo, hi = np.percentile(ok, [2.5, 97.5])
    return {"diff_lo": float(lo), "diff_hi": float(hi), "p": float(np.mean(ok <= 0))}


def _diff(rows: Sequence[Mapping[str, Any]]) -> float:
    keep = [r for r in rows if r["leg"]["tags"]["group"] == "keep"]
    dis = [r for r in rows if r["leg"]["tags"]["group"] == "disagree"]
    return roi(keep) - roi(dis) if keep and dis else math.nan


def _verdict(passed: bool, underpowered: bool) -> str:
    return "PASS" if passed else ("inconclusive (underpowered)" if underpowered else "FAIL")


def run_test(legs: Sequence[Mapping[str, Any]], reps: int = REPS, seed: int = SEED) -> dict:
    """The pre-registered test over every graded leg: per test record, ROI CI (F4: ROI
    difference), one-sided p, Holm across F1-F4, date halves, PASS / FAIL / inconclusive. Call
    only once `verdict_ready` holds."""
    out: dict[str, dict] = {}
    for t in ("F1", "F2", "F3"):
        rows = graded_rows(legs, t)
        s = record(rows) | boot_roi([r["day"] for r in rows], [r["pnl"] for r in rows], reps, seed)
        halves = date_halves(rows)
        s["half_effect"] = None if halves is None else [roi(halves[0]), roi(halves[1])]
        s["effect"] = s["roi"]
        out[t] = s
    rows = graded_rows(legs, "F4")
    keep = [r for r in rows if r["leg"]["tags"]["group"] == "keep"]
    dis = [r for r in rows if r["leg"]["tags"]["group"] == "disagree"]
    s = {"n": len(rows), "keep": record(keep), "disagree": record(dis), "effect": _diff(rows)}
    s |= boot_diff(keep, dis, reps, seed)
    halves = date_halves(rows)
    s["half_effect"] = None if halves is None else [_diff(halves[0]), _diff(halves[1])]
    out["F4"] = s
    adj = holm_adjusted({t: out[t]["p"] for t in TESTS})
    for t in TESTS:
        s = out[t]
        s["p_holm"] = adj[t]
        he = s["half_effect"]
        s["halves_ok"] = he is not None and all(not math.isnan(h) and h > 0 for h in he)
        n_ok = (s["disagree"]["n"] >= F4_MIN_DISAGREE) if t == "F4" else (s["n"] >= MIN_N)
        s["pass"] = bool(adj[t] < ALPHA and s["halves_ok"] and n_ok and s["effect"] > 0)
        s["verdict"] = _verdict(s["pass"], not n_ok)
    return {"test": TEST_ID, "tests": out, "secondary": secondary(legs)}


def secondary(legs: Sequence[Mapping[str, Any]]) -> dict[str, dict]:
    """Reported, not tested (spec "Secondary")."""

    def tagged(t, k, v=True):
        return [r for r in graded_rows(legs, t) if r["leg"]["tags"].get(k) == v]

    f4 = graded_rows(legs, "F4")
    out = {
        "F1 venue >= 1,500 m": tagged("F1", "elev_hi"),
        "F1 both home venues >= 1,200 m": tagged("F1", "both_home_hi"),
        "F1 at the opener": graded_rows(legs, "F1", "opener"),
        "F1 at WH 21:00 D-1": graded_rows(legs, "F1", "wh2100"),
        "F2 at the opener": graded_rows(legs, "F2", "opener"),
        "F2 gap exactly 2": tagged("F2", "gap", 2),
        "F3 over": tagged("F3", "side", "over"),
        "F3 under": tagged("F3", "side", "under"),
        "F4 disagree, over": [r for r in f4 if r["leg"]["tags"]["group"] == "disagree"
                              and r["leg"]["side"] == "over"],
        "F4 disagree, under": [r for r in f4 if r["leg"]["tags"]["group"] == "disagree"
                               and r["leg"]["side"] == "under"],
        "F4 keep, luck undefined": tagged("F4", "luck_defined", False),
    }  # fmt: skip
    return {k: record(v) for k, v in out.items()}


def verdict_ready(n_pending: int, now: datetime, final: bool = False) -> tuple[bool, str]:
    """(ready, reason): after the NBA regular season (US/Eastern date > 2027-04-11) with no leg
    pending, or `final` (collection stopped for good)."""
    today = now.astimezone(ET).date()
    if final:
        return True, "collection stopped for good (--final)"
    if today <= VERDICT_AFTER:
        return False, f"verdict date is after D {VERDICT_AFTER} (today {today})"
    if n_pending:
        return False, f"{n_pending} legs still pending"
    return True, f"after D {VERDICT_AFTER}"


# ---------------------------------------------------------------- rendering


def _f(v, fmt):
    return "-" if v is None or (isinstance(v, float) and math.isnan(v)) else format(v, fmt)


def render_verdict(res: Mapping[str, Any]) -> str:
    lines = [f"Parlay forward test verdict ({res['test']}; watch-only)"]
    for t in TESTS:
        s = res["tests"][t]
        he = s["half_effect"] or []
        halves = " / ".join(_f(h, "+.1%") for h in he) or "-"
        if t == "F4":
            k, d = s["keep"], s["disagree"]
            lines.append(
                f"{t}: keep n {k['n']} ROI {_f(k['roi'], '+.1%')}, disagree n {d['n']}"
                f" ROI {_f(d['roi'], '+.1%')}; diff {_f(s['effect'], '+.1%')}"
                f" [{_f(s['diff_lo'], '+.1%')}, {_f(s['diff_hi'], '+.1%')}]"
            )
        else:
            lines.append(
                f"{t}: n {s['n']} ({s['w']}-{s['l']}-{s['p']}), win {_f(s['win'], '.1%')},"
                f" ROI {_f(s['roi'], '+.1%')} [{_f(s['roi_lo'], '+.1%')},"
                f" {_f(s['roi_hi'], '+.1%')}]"
            )
        lines.append(
            f"    p {_f(s['p'], '.4f')}, Holm {_f(s['p_holm'], '.4f')}, halves {halves}"
            f" -> {s['verdict']}"
        )
    lines.append("secondary (reported, not tested):")
    for k, s in res["secondary"].items():
        lines.append(f"  {k}: n {s['n']}, ROI {_f(s['roi'], '+.1%')}")
    return "\n".join(lines)
