"""`deepsports bet-earlier log|status|grade`: the pre-registered "bet earlier" test of et-v1.

Watch-only. Spec: docs/results/2026-12-02-bet-earlier-preregistration.md; logic in
`analysis/bet_earlier.py`. Reads the live Odds API captures (RAW_DIR/oddsapi/live/basketball_ncaab/,
top level only), the momentum freezes (REPORTS_DIR/momentum-forward/frozen/<D>/<HHMM>/), the T log
and the warehouse (one read-only open, lock wait, one retry). Never writes the warehouse,
captures or frozen files. Files, under REPORTS_DIR/bet-earlier/ (append-only, first row per key
wins):

- `log` (run by tools/oddsapi-live.sh at the 18:00 slot): applies the et-v1 rule at T (WH in the
  18:00 capture, else 17:30, flagged) to tomorrow's games with the inputs as of T (DS rows with
  created_at <= T from the warehouse, the ManualBets export fresh at T) and appends the T picks to
  `picks.jsonl` (first row per game wins) plus one `runs.jsonl` line per run (also no capture,
  busy, refused). No backfill: into the real folder it logs only tomorrow, and only before 21:00
  PT. Prints one line of counts. No Discord message.
- `status`: counts only (nights, T / 21:00 slots and fallbacks, input sources, picks, pairs,
  over/under, graded/pending). Never ROI, win rate, CLV or line gain.
- `grade`: appends `nights.jsonl` (per night once the 21:00 fallbacks have passed), `bets.jsonl`
  (one row per game that qualifies at T or at 21:00, key (day, game_id)) and `grades.jsonl` (per
  final game). Prints counts only. `--verdict` computes the test and refuses before the verdict
  condition (after D 2027-03-14, extended once to 2027-04-05 when n_paired < 500, or `--final`).
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import hashlib
import json
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from deepsports import config
from deepsports.analysis import bet_earlier as be
from deepsports.analysis import momentum_forward as mf
from deepsports.analysis.early_totals import RULE_VERSION
from deepsports.analysis.early_totals_cli import append_jsonl, read_jsonl
from deepsports.analysis.et_v2_lines import ts
from deepsports.analysis.momentum_forward_cli import LIVE_DIR, load_captures, load_frozen
from deepsports.sources.oddsapi_live import stamp_ts

OUT_DIR = config.REPORTS_DIR / "bet-earlier"
FROZEN_DIR = config.REPORTS_DIR / "momentum-forward" / "frozen"
EARLY_TOTALS_BETS = config.REPORTS_DIR / "early-totals" / "bets.jsonl"
MB_EXPORT = config.ROOT / ".sync" / "manualbets-export.json"
BUSY_EXIT = 3
REFUSED_EXIT = 4
ALREADY_EXIT = 5  # grade --verdict --once: the verdict was already recorded
FILES = {
    "picks": "picks.jsonl",
    "runs": "runs.jsonl",
    "nights": "nights.jsonl",
    "bets": "bets.jsonl",
    "grades": "grades.jsonl",
}

GAMES_SQL = """
SELECT g.game_id, g.start_time_utc, g.status,
       h.abbreviation, h.display_name, h.location, h.name, h.listed,
       a.abbreviation, a.display_name, a.location, a.name, a.listed
FROM games g
JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
WHERE g.league = 'ncaab' AND g.season_type IN (2, 3)
  AND g.start_time_utc >= ? AND g.start_time_utc < ?
"""

FINALS_SQL = """
SELECT game_id, home_score + away_score FROM games
WHERE completed AND status = 'STATUS_FINAL' AND game_id IN ({ids})
"""

CLOSE_SQL = """
SELECT game_id, over_under FROM odds_snapshots
WHERE source = 'closing' AND over_under BETWEEN ? AND ? AND game_id IN ({ids})
QUALIFY row_number() OVER (PARTITION BY game_id ORDER BY captured_at DESC) = 1
"""


def _marks(xs: Sequence[Any]) -> str:
    return ", ".join("?" for _ in xs)


def _team(abbr, disp, loc, name) -> dict:
    return {"abbr": abbr, "display_name": disp, "location": loc, "name": name}


def load_games(con, lo: datetime, hi: datetime) -> list[dict[str, Any]]:
    out = []
    for r in con.execute(GAMES_SQL, [lo, hi]).fetchall():
        out.append(
            {
                "game_id": str(r[0]),
                "start_time_utc": ts(r[1]),
                "status": r[2],
                "home": _team(*r[3:7]),
                "away": _team(*r[8:12]),
                "d1": bool(r[7]) and bool(r[12]),
            }
        )
    return out


def _window(days: Sequence[date]) -> tuple[datetime, datetime]:
    return (
        mf.at_pt(min(days) - timedelta(days=2), mf.OPENER_FROM),
        mf.at_pt(max(days) + timedelta(days=2), mf.OPENER_FROM),
    )


def _open(args):
    from deepsports.momentum_freeze import open_read_only

    return open_read_only(args.lock_wait, args.retry_after)


def _tz_now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- nights


def candidate_nights(now: datetime) -> list[date]:
    """D = 2026-12-03 .. tomorrow (PT)."""
    last = now.astimezone(mf.PT).date() + timedelta(days=1)
    n = (last - be.FIRST_DAY).days + 1
    return [be.FIRST_DAY + timedelta(days=i) for i in range(max(n, 0))]


def build_night(
    d: date,
    caps: Sequence[dict],
    all_games: Sequence[dict],
    frozen: Path,
    tlog: Sequence[dict],
    now: datetime,
    gq_cache: dict | None = None,
) -> tuple[dict, list[dict]]:
    """(night info, rows) for night D from the captures, the frozen inputs (1830, 1900, 1930) and
    the T log, in the spec's order."""
    gq_cache = {} if gq_cache is None else gq_cache
    info: dict[str, Any] = {"test": be.TEST_ID, "day": d.isoformat()}
    t = be.t_capture(caps, d)
    if t is None:
        due = be.t_due(d, now)
        info["status"] = "out: no 18:00/17:30 capture" if due else "waiting for T"
        info["ready"] = due and be.l21_due(d, now)
        return info, []
    cap, slot, fallback = t
    info |= {"t_slot": slot, "t_ts": mf._iso(cap["ts"]), "t_fallback": fallback}
    info["ready"] = be.l21_due(d, now)
    sources = []
    frozen_start: dict[str, datetime] = {}
    for name in be.FROZEN_ORDER:
        ds_doc, mb_doc = load_frozen(frozen, d, name)
        if ds_doc is None and mb_doc is None:
            continue
        sources.append(be.frozen_source(name, ds_doc, mb_doc))
        for g in (ds_doc or {}).get("games") or []:
            frozen_start.setdefault(str(g["game_id"]), ts(g.get("start_time_utc")))
    day_log = [p for p in tlog if p.get("day") == d.isoformat()]
    if day_log:
        sources.append(be.tlog_source(day_log))
        for p in day_log:
            frozen_start.setdefault(str(p["game_id"]), ts(p.get("tip_utc")))
    info["sources"] = {s["name"]: 1 for s in sources}
    universe = []
    for g in all_games:
        tip = frozen_start.get(g["game_id"]) or g["start_time_utc"]
        universe.append({**g, "start_time_utc": tip, "tip": tip})
    games = [g for g in universe if mf.espn_day(g["tip"]) == d]

    def quotes(c):
        key = c.get("file") or str(c["ts"])
        if key not in gq_cache:
            gq_cache[key] = mf.game_quotes(c, universe)
        return gq_cache[key]

    l21 = be.l21_capture(caps, d)
    c15 = be.c15_capture(caps, d)
    if l21 is not None:
        info |= {"l21_slot": l21[1], "l21_ts": mf._iso(l21[0]["ts"]), "l21_fallback": l21[2]}
    rows, counts = be.evaluate_night(
        d,
        cap,
        slot,
        fallback,
        quotes(cap),
        games,
        sources,
        l21,
        None if l21 is None else quotes(l21[0]),
        None if c15 is None else quotes(c15[0]),
    )
    info["counts"] = counts
    if not sources:
        info["status"] = "out: no inputs (no freeze, no T log)"
    elif counts["eligible"] and not counts["all_inputs"]:
        info["status"] = "out: no inputs as of T"
    else:
        info["status"] = "ok" + ("" if l21 is not None else " (no 21:00 capture: unpaired)")
    return info, rows


def evaluate_all(args, now: datetime):
    """(infos, rows, finals, closes) or None when the warehouse stayed busy."""
    caps = load_captures(Path(args.live_dir))
    out = Path(args.out_dir)
    tlog = read_jsonl(out / FILES["picks"])
    nights = candidate_nights(now)
    db = _open(args)
    if db is None:
        return None
    try:
        games = load_games(db.con, *_window(nights)) if nights else []
        infos, rows, cache = [], [], {}
        for d in nights:
            info, nr = build_night(d, caps, games, Path(args.frozen_dir), tlog, now, cache)
            infos.append(info)
            rows += nr
        logged = read_jsonl(out / FILES["bets"])
        ids = sorted({r["game_id"] for r in rows} | {str(r["game_id"]) for r in logged})
        finals, closes = outcomes(db.con, ids)
    finally:
        db.close()
    return infos, rows, finals, closes


def outcomes(con, ids: Sequence[str]) -> tuple[dict, dict]:
    if not ids:
        return {}, {}
    finals = {
        str(g): float(t)
        for g, t in con.execute(FINALS_SQL.format(ids=_marks(ids)), list(ids)).fetchall()
        if t is not None
    }
    closes = {
        str(g): float(v)
        for g, v in con.execute(
            CLOSE_SQL.format(ids=_marks(ids)), [mf.TOTAL_LO, mf.TOTAL_HI, *ids]
        ).fetchall()
    }
    return finals, closes


# ---------------------------------------------------------------- grade + status


def cmd_grade(args) -> int:
    now = _tz_now()
    out = Path(args.out_dir)
    res = evaluate_all(args, now)
    if res is None:
        print("bet-earlier grade: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    infos, rows, finals, closes = res
    out.mkdir(parents=True, exist_ok=True)
    p = {k: out / f for k, f in FILES.items()}
    ready = {i["day"] for i in infos if i.get("ready")}
    with (out / ".lock").open("a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        have_n = {r["day"] for r in read_jsonl(p["nights"])}
        new_n = [
            i | {"evaluated_at": mf._iso(now)}
            for i in infos
            if i["day"] in ready and i["day"] not in have_n
        ]
        append_jsonl(p["nights"], new_n)
        logged = be.first_by_key(read_jsonl(p["bets"]))
        new_b = [
            r | {"recorded_at": mf._iso(now)}
            for r in rows
            if r["day"] in ready and (r["day"], r["game_id"]) not in logged
        ]
        append_jsonl(p["bets"], new_b)
        all_rows = be.first_by_key(read_jsonl(p["bets"]))
        graded = be.first_by_key(read_jsonl(p["grades"]))
        new_g = [
            be.grade_row(r, finals[str(r["game_id"])], closes.get(str(r["game_id"])), now)
            for key, r in all_rows.items()
            if key not in graded and str(r["game_id"]) in finals
        ]
        append_jsonl(p["grades"], new_g)
    n_t = sum(bool(r.get("side_t")) for r in all_rows.values())
    print(
        f"bet-earlier grade: {len(new_n)} new nights, {len(new_b)} new rows, {len(new_g)} new"
        f" grades ({len(all_rows)} rows, {n_t} T picks, {len(graded) + len(new_g)} graded)"
    )
    if not args.verdict:
        return 0
    verdict_file = out / "verdict.json"
    once = getattr(args, "once", False)
    if once and verdict_file.exists():
        print("bet-earlier verdict: already recorded (verdict.json); nothing new")
        return ALREADY_EXIT
    rows_l = list(be.first_by_key(read_jsonl(p["bets"])).values())
    grades_l = be.first_by_key(read_jsonl(p["grades"]))
    ok, cutoff, why = be.verdict_ready(rows_l, grades_l, now, final=args.final)
    if not ok:
        print(f"bet-earlier verdict REFUSED: {why}. No outcome statistics before the verdict.")
        return REFUSED_EXIT
    owner = [b for b in read_jsonl(Path(args.owner_bets)) if b.get("rule_version") == RULE_VERSION]
    result = be.run_test(rows_l, grades_l, cutoff, owner)
    result["reason"] = why
    if once:  # write-once record, so the scheduled run posts the verdict a single time
        with verdict_file.open("x") as f:
            json.dump(result | {"computed_at": mf._iso(now)}, f, indent=1, default=str)
    print(json.dumps(result, indent=1, default=str) if args.json else be.render_verdict(result))
    return 0


def cmd_status(args) -> int:
    now = _tz_now()
    res = evaluate_all(args, now)
    if res is None:
        print("bet-earlier status: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    infos, rows, finals, _ = res
    states = {
        (r["day"], r["game_id"]): be.pick_state(r, r["game_id"] in finals, now)
        for r in be.t_picks(rows)
    }
    print(be.status_text(infos, rows, states))
    out = Path(args.out_dir)
    logged = {k: len(read_jsonl(out / f)) for k, f in FILES.items()}
    print("recorded rows: " + ", ".join(f"{k} {v}" for k, v in logged.items()) + f" ({out})")
    return 0


# ---------------------------------------------------------------- log (the write-once T log)


def _mb_export(path: Path) -> tuple[dict | None, str | None]:
    try:
        raw = path.read_bytes()
        return json.loads(raw), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError):
        return None, None


def pick_record(r: dict, cap: dict, mb_sha: str | None, now: datetime) -> dict[str, Any]:
    """One T-log row: the pick, its WH line and price at T, the inputs with created_at and
    versions, the capture."""
    side = r["side_t"]
    return {
        "test": be.TEST_ID,
        "segment": r["segment"],
        "day": r["day"],
        "game_id": r["game_id"],
        "away": r["away"],
        "home": r["home"],
        "tip_utc": r["tip_utc"],
        "side": side,
        "line_t": r["wh_t"][0],
        "price_t": be.side_price(r["wh_t"], side),
        "wh_t": r["wh_t"],
        "avg_edge_t": r["avg_edge_t"],
        "ds_total": r["ds_total"],
        "ds_version": r["ds_version"],
        "ds_created_at": r["ds_created_at"],
        "mb_total": r["mb_total"],
        "mb_created_at": r["mb_created_at"],
        "mb_source": "ManualBets export",
        "mb_sha256": mb_sha,
        "t_ts": r["t_ts"],
        "t_slot": r["t_slot"],
        "t_fallback": r["t_fallback"],
        "capture_file": cap.get("file"),
        "logged_at": mf._iso(now),
    }


def log_refusal(d: date, now: datetime, real_dir: bool) -> str | None:
    """No backfill into the real folder: only tomorrow's games, only before 21:00 PT on D-1."""
    if not real_dir:
        return None
    tomorrow = now.astimezone(mf.PT).date() + timedelta(days=1)
    if d != tomorrow:
        return f"D {d} is not tomorrow ({tomorrow}); no backfill"
    if now >= mf.at_pt(d - timedelta(days=1), time(21, 0)):
        return "after 21:00 PT on D-1; the T log must exist before 21:00"
    return None


def run_log(
    d: date,
    now: datetime,
    caps: Sequence[dict],
    out: Path,
    opener,
    mb_path: Path,
    real_dir: bool,
) -> tuple[int, str]:
    """(exit code, one line). Appends runs.jsonl always (when the folder is writable)."""
    out.mkdir(parents=True, exist_ok=True)
    p = {k: out / f for k, f in FILES.items()}
    run: dict[str, Any] = {"test": be.TEST_ID, "ran_at": mf._iso(now), "day": d.isoformat()}

    def finish(status: str, code: int, line: str, **kw) -> tuple[int, str]:
        append_jsonl(p["runs"], [run | {"status": status, **kw}])
        return code, f"bet-earlier log D={d}: {line}"

    why = log_refusal(d, now, real_dir)
    if why:
        return finish("refused", REFUSED_EXIT, f"refused ({why})", reason=why)
    t = be.t_capture(caps, d)
    if t is None:
        if not be.t_due(d, now):
            return finish(
                "waiting for T", 0, "waiting for T (18:00 window open, no 18:00 capture yet)"
            )
        return finish("no capture", 0, "no 18:00/17:30 capture: night out")
    cap, slot, fallback = t
    run |= {"t_slot": slot, "t_ts": mf._iso(cap["ts"]), "t_fallback": fallback,
            "capture_file": cap.get("file")}  # fmt: skip
    export, sha = _mb_export(mb_path)
    run |= {"mb_created_at": (export or {}).get("created_at"), "mb_sha256": sha}
    db = opener()
    if db is None:
        return finish("busy", BUSY_EXIT, "warehouse busy (a writer holds the lock); nothing logged")
    try:
        from deepsports.momentum_freeze import prediction_rows

        games = load_games(db.con, *_window([d]))
        preds = prediction_rows(db.con, d, mf.DS_ORDER)
    finally:
        db.close()
    src = {
        "name": "live",
        "ds": {str(g["game_id"]): g["predictions"] for g in preds},
        "mb": [export] if export else [],
    }
    universe = [{**g, "tip": g["start_time_utc"]} for g in games]
    day_games = [g for g in universe if mf.espn_day(g["tip"]) == d]
    rows, counts = be.evaluate_night(
        d, cap, slot, fallback, mf.game_quotes(cap, universe), day_games, [src]
    )
    picks = [pick_record(r, cap, sha, now) for r in be.t_picks(rows)]
    mb_ok = export is not None and mf.mb_totals(export, cap["ts"]) is not None
    status = "ok" if mb_ok else "MB not fresh at T: no picks"
    with (out / ".lock").open("a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        have = {str(r["game_id"]) for r in read_jsonl(p["picks"])}
        new = [r for r in picks if str(r["game_id"]) not in have]
        append_jsonl(p["picks"], new)
        counts_out = {k: counts[k] for k in ("eligible", "wh_t", "ds", "mb", "all_inputs",
                                              "picks_t", "over", "under")}  # fmt: skip
        append_jsonl(p["runs"], [run | {"status": status, **counts_out, "new": len(new)}])
    flag = " (17:30 fallback)" if fallback else ""
    return 0, (
        f"bet-earlier log D={d}: T {slot[:2]}:{slot[2:]}{flag}, {counts['eligible']} games,"
        f" {counts['wh_t']} WH-quoted, {counts['all_inputs']} with DS+MB, {len(picks)} picks"
        f" ({counts['over']} over / {counts['under']} under), {len(new)} new"
        + ("" if mb_ok else "; MB not fresh at T")
    )


def load_t_captures(live_dir: Path, d: date) -> list[dict[str, Any]]:
    """Only the capture files whose slot is in the T windows of night D-1 (17:30-18:10 PT), so
    the 18:00 job doesn't read the whole capture folder."""
    night = d - timedelta(days=1)
    lo, hi = mf.at_pt(night, time(17, 30)), mf.at_pt(night, time(18, 0)) + mf.SLOT_WINDOW
    caps = []
    for p in sorted(live_dir.glob("*.json.gz")):
        slot = stamp_ts(p.name)
        if slot is None or not lo <= slot <= hi:
            continue
        try:
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                resp = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(resp, dict):
            caps.append(mf.capture(resp, slot) | {"file": p.name})
    return caps


def cmd_log(args) -> int:
    now = _tz_now()
    out = Path(args.out_dir)
    real_dir = out.resolve() == OUT_DIR.resolve()
    d = args.date or (now.astimezone(mf.PT).date() + timedelta(days=1))
    try:
        caps = load_t_captures(Path(args.live_dir), d)
        code, line = run_log(d, now, caps, out, lambda: _open(args), Path(args.manualbets),
                             real_dir)  # fmt: skip
    except Exception as e:  # non-fatal for the capture job: one line
        code, line = 1, f"bet-earlier log: FAILED {type(e).__name__}: {str(e)[:160]}"
    print(line)
    sys.stdout.flush()
    return code


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="deepsports bet-earlier", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("log", "status", "grade"):
        s = sub.add_parser(name)
        s.add_argument("--out-dir", default=str(OUT_DIR))
        s.add_argument("--live-dir", default=str(LIVE_DIR))
        s.add_argument("--lock-wait", type=float, default=30.0)
        s.add_argument("--retry-after", type=float, default=30.0)
        if name == "log":
            s.add_argument("--date", type=date.fromisoformat,
                           help="game day D (default tomorrow, PT); the real folder takes only"
                           " tomorrow, before 21:00 PT")  # fmt: skip
            s.add_argument("--manualbets", default=str(MB_EXPORT))
        else:
            s.add_argument("--frozen-dir", default=str(FROZEN_DIR))
        if name == "grade":
            s.add_argument("--verdict", action="store_true",
                           help="compute the test (refused before the verdict)")  # fmt: skip
            s.add_argument("--final", action="store_true",
                           help="with --verdict: collection stopped for good")  # fmt: skip
            s.add_argument("--once", action="store_true",
                           help="with --verdict: write verdict.json once")  # fmt: skip
            s.add_argument("--json", action="store_true")
            s.add_argument("--owner-bets", default=str(EARLY_TOTALS_BETS))
    args = p.parse_args(argv)
    if getattr(args, "final", False) and not args.verdict:
        p.error("--final needs --verdict")
    if getattr(args, "once", False) and not args.verdict:
        p.error("--once needs --verdict")
    try:
        config.require_data_dir()
    except config.DataDirUnavailable as e:
        print(f"bet-earlier: data dir unavailable ({e})", file=sys.stderr)
        return 2
    if args.cmd == "log":
        return cmd_log(args)
    return cmd_grade(args) if args.cmd == "grade" else cmd_status(args)
