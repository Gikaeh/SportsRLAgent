"""`deepsports momentum-forward status|grade`: the pre-registered momentum forward test.

Watch-only.

Spec: docs/results/2026-11-23-momentum-forward-preregistration.md (+ Amendment 1); logic in
`analysis/momentum_forward.py`. Reads the live Odds API captures (RAW_DIR/oddsapi/live/
basketball_ncaab/*.json.gz, top level only: the 2026-11-19 ad hoc pull under `totals/` is
excluded), the frozen inputs (REPORTS_DIR/momentum-forward/frozen/<D>/<HHMM>/) and the warehouse
(one read-only open, lock wait, one retry). Never writes the warehouse, captures or frozen files.

- `status`: coverage only (nights, T capture and fallbacks, missing slots, frozen inputs, bets per
  arm, graded/pending counts, CLV). It never prints ROI or win % (no interim ROI before the
  verdict).
- `grade`: appends, first row per key wins (append-only, idempotent), under
  REPORTS_DIR/momentum-forward/: `nights.jsonl` (one row per night D once T + 60 min has passed),
  `bets.jsonl` (one row per base-cell bet, key (day, game_id), with its arms), `grades.jsonl` (one
  row per final game, key (day, game_id): final, ESPN close, WH 0@09:00, results at WH and at the
  best line). `--verdict` computes the test (ROI, p, Holm, PASS) from those files and refuses unless
  the verdict condition holds (H1 >= 400 graded bets, or D >= 2027-03-07, or `--final`).
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from deepsports import config
from deepsports.analysis import momentum_forward as mf
from deepsports.analysis.early_totals_cli import append_jsonl, read_jsonl
from deepsports.analysis.et_v2_lines import ts
from deepsports.sources.oddsapi_live import stamp_ts

LIVE_DIR = config.RAW_DIR / "oddsapi" / "live" / "basketball_ncaab"
OUT_DIR = config.REPORTS_DIR / "momentum-forward"
BUSY_EXIT = 3
REFUSED_EXIT = 4
FILES = {"nights": "nights.jsonl", "bets": "bets.jsonl", "grades": "grades.jsonl"}

GAMES_SQL = """
SELECT g.game_id, g.start_time_utc,
       h.abbreviation, h.display_name, h.location, h.name, h.listed,
       a.abbreviation, a.display_name, a.location, a.name, a.listed
FROM games g
JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
WHERE g.league = 'ncaab' AND g.season_type IN (2, 3)
  AND g.start_time_utc >= ? AND g.start_time_utc < ?
"""

DS_SQL = """
SELECT game_id, model_version, pred_total, created_at FROM predictions
WHERE model = 'v1' AND model_version IN (?, ?) AND game_id IN ({ids})
QUALIFY row_number() OVER (PARTITION BY game_id, model_version ORDER BY created_at DESC) = 1
"""

CLOSE_SQL = """
SELECT game_id, over_under FROM odds_snapshots
WHERE source = 'closing' AND over_under BETWEEN ? AND ? AND game_id IN ({ids})
QUALIFY row_number() OVER (PARTITION BY game_id ORDER BY captured_at DESC) = 1
"""

FINALS_SQL = """
SELECT game_id, home_score + away_score FROM games
WHERE completed AND status = 'STATUS_FINAL' AND game_id IN ({ids})
"""


def _marks(xs: Sequence[Any]) -> str:
    return ", ".join("?" for _ in xs)


# ---------- files ----------


def load_captures(live_dir: Path = LIVE_DIR) -> list[dict[str, Any]]:
    caps = []
    for p in sorted(live_dir.glob("*.json.gz")):
        slot = stamp_ts(p.name)
        try:
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                resp = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(resp, dict):
            c = mf.capture(resp, slot)
            c["file"] = p.name
            caps.append(c)
    return caps


def load_frozen(frozen: Path, d: date, slot: str) -> tuple[dict | None, dict | None]:
    base = frozen / d.isoformat() / slot

    def rd(name: str):
        try:
            return json.loads((base / name).read_text())
        except (OSError, ValueError):
            return None

    return rd("ds_predictions.json"), rd("manualbets-export.json")


# ---------- assembling nights ----------


def _team(abbr, disp, loc, name) -> dict:
    return {"abbr": abbr, "display_name": disp, "location": loc, "name": name}


def load_games(con, lo: datetime, hi: datetime) -> list[dict[str, Any]]:
    out = []
    for r in con.execute(GAMES_SQL, [lo, hi]).fetchall():
        out.append(
            {
                "game_id": str(r[0]),
                "start_time_utc": ts(r[1]),
                "home": _team(*r[2:6]),
                "away": _team(*r[7:11]),
                "d1": bool(r[6]) and bool(r[11]),
            }
        )
    return out


def candidate_nights(caps: Sequence[dict], now: datetime) -> list[date]:
    """Every D from the first capture's night + 1 to tomorrow (PT)."""
    stamps = [c["ts"] for c in caps if c["ts"] is not None]
    if not stamps:
        return []
    first = min(stamps).astimezone(mf.PT).date() + timedelta(days=1)
    last = now.astimezone(mf.PT).date() + timedelta(days=1)
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


class Evaluator:
    """Builds every night from the captures, frozen inputs and one read-only connection."""

    def __init__(self, caps, con, frozen: Path, now: datetime):
        self.caps, self.con, self.frozen, self.now = caps, con, frozen, now
        nights = candidate_nights(caps, now)
        self.games: list[dict] = []
        if nights:
            lo = mf.at_pt(nights[0] - timedelta(days=2), mf.OPENER_FROM)
            hi = mf.at_pt(nights[-1] + timedelta(days=2), mf.OPENER_FROM)
            self.games = load_games(con, lo, hi)
        self.nights = nights
        self._gq: dict[str, dict] = {}

    def gq(self, c, universe) -> dict:
        key = c.get("file") or str(c["ts"])
        if key not in self._gq:
            self._gq[key] = mf.game_quotes(c, universe)
        return self._gq[key]

    def night(self, d: date) -> tuple[dict, list[dict]]:
        info: dict[str, Any] = {"test": mf.TEST_ID, "day": d.isoformat()}
        night = d - timedelta(days=1)
        info["missing_slots"] = mf.missing_slots(self.caps, night, self.now)
        t = mf.pick_t(self.caps, d)
        if t is None:
            due = mf.t_due(d, self.now)
            info["status"] = "out: no 19:00/18:30/19:30 capture" if due else "waiting for T"
            info["ready"] = due
            return info, []
        cap, slot, fallback = t
        info |= {"t_slot": slot, "t_ts": mf._iso(cap["ts"]), "t_fallback": fallback}
        info["ready"] = self.now >= cap["ts"] + mf.MIN_LEAD
        ds_doc, mb_doc = load_frozen(self.frozen, d, slot)
        info["frozen_ds"], info["frozen_mb"] = ds_doc is not None, mb_doc is not None
        if mb_doc is None:
            info["status"] = "out: no frozen inputs" if ds_doc is None else "out: no frozen MB"
            return info, []
        mb = mf.mb_totals(mb_doc, cap["ts"])
        info["mb_created_at"] = mb_doc.get("created_at")
        info["mb_fresh"] = mb is not None
        frozen_start = {}
        ds_rows: dict[str, list] = {}
        if ds_doc is not None:
            for g in ds_doc.get("games") or []:
                gid = str(g["game_id"])
                frozen_start[gid] = ts(g.get("start_time_utc"))
                ds_rows[gid] = g.get("predictions") or []
            ds_source = "frozen"
        else:
            ds_source = "warehouse"
        universe = []
        for g in self.games:
            tip = frozen_start.get(g["game_id"]) or g["start_time_utc"]
            universe.append({**g, "start_time_utc": tip, "tip": tip})
        games = [g for g in universe if g["d1"] and mf.espn_day(g["tip"]) == d]
        if ds_source == "warehouse":
            ds_rows = self.warehouse_ds([g["game_id"] for g in games])
        info["ds_source"] = ds_source
        t_quotes = self.gq(cap, universe)
        win = mf.opener_window(self.caps, d, cap["ts"])
        bets, counts = mf.evaluate_night(
            d,
            cap,
            slot,
            fallback,
            t_quotes,
            [self.gq(c, universe) for c in win],
            [c["ts"] for c in win],
            games,
            ds_rows,
            mb,
            ds_source,
        )
        info["counts"] = counts
        info["status"] = "ok" + ("" if mb is not None else " (MB stale: no bets)")
        nine = [c for c in self.caps if mf.in_slot(c, d, mf.OPENER_FROM)]
        info["has_0900"] = bool(nine) or self.now < mf.at_pt(d, mf.OPENER_FROM) + mf.SLOT_WINDOW
        if nine:
            q = self.gq(sorted(nine, key=lambda c: c["ts"])[0], universe)
            for b in bets:
                wh = (q.get(b["game_id"]) or {}).get(mf.WH)
                b["_wh0900"] = None if wh is None else wh[0]
        return info, bets

    def warehouse_ds(self, ids: Sequence[str]) -> dict[str, list]:
        if not ids:
            return {}
        rows = self.con.execute(DS_SQL.format(ids=_marks(ids)), [*mf.DS_ORDER, *ids]).fetchall()
        out: dict[str, list] = defaultdict(list)
        for gid, v, tot, made in rows:
            out[str(gid)].append(
                {"model_version": v, "pred_total": tot, "created_at": mf._iso(ts(made))}
            )
        return out

    def outcomes(self, ids: Sequence[str]) -> tuple[dict, dict]:
        if not ids:
            return {}, {}
        finals = {
            str(g): float(t)
            for g, t in self.con.execute(FINALS_SQL.format(ids=_marks(ids)), list(ids)).fetchall()
            if t is not None
        }
        closes = {
            str(g): float(v)
            for g, v in self.con.execute(
                CLOSE_SQL.format(ids=_marks(ids)), [mf.TOTAL_LO, mf.TOTAL_HI, *ids]
            ).fetchall()
        }
        return finals, closes


def evaluate_all(args, now: datetime):
    """(nights info, bets, finals, closes) or None when the warehouse stayed busy."""
    from deepsports.momentum_freeze import open_read_only

    caps = load_captures(Path(args.live_dir))
    db = open_read_only(args.lock_wait, args.retry_after)
    if db is None:
        return None
    try:
        ev = Evaluator(caps, db.con, Path(args.out_dir) / "frozen", now)
        infos, bets = [], []
        for d in ev.nights:
            info, nb = ev.night(d)
            infos.append(info)
            bets += nb
        logged = read_jsonl(Path(args.out_dir) / FILES["bets"])
        ids = sorted({b["game_id"] for b in bets} | {str(b["game_id"]) for b in logged})
        finals, closes = ev.outcomes(ids)
    finally:
        db.close()
    return caps, infos, bets, finals, closes


# ---------- commands ----------


def _clean(b: dict) -> dict:
    return {k: v for k, v in b.items() if not k.startswith("_")}


def cmd_grade(args) -> int:
    now = datetime.now(UTC)
    out = Path(args.out_dir)
    res = evaluate_all(args, now)
    if res is None:
        print("momentum-forward grade: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    _, infos, bets, finals, closes = res
    out.mkdir(parents=True, exist_ok=True)
    p = {k: out / f for k, f in FILES.items()}
    ready_days = {i["day"] for i in infos if i.get("ready")}
    with (out / ".lock").open("a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        have_n = {r["day"] for r in read_jsonl(p["nights"])}
        new_n = [i | {"evaluated_at": mf._iso(now)} for i in infos if i["day"] in ready_days]
        new_n = [i for i in new_n if i["day"] not in have_n]
        append_jsonl(p["nights"], new_n)
        logged = mf.first_by_key(read_jsonl(p["bets"]))
        new_b = [
            _clean(b) | {"logged_at": mf._iso(now)}
            for b in bets
            if b["day"] in ready_days and (b["day"], b["game_id"]) not in logged
        ]
        append_jsonl(p["bets"], new_b)
        wh0900 = {(b["day"], b["game_id"]): b.get("_wh0900") for b in bets}
        all_bets = mf.first_by_key(read_jsonl(p["bets"]))
        graded = mf.first_by_key(read_jsonl(p["grades"]))
        new_g = []
        for key, b in all_bets.items():
            gid = str(b["game_id"])
            if key in graded or gid not in finals:
                continue
            new_g.append(mf.grade_bet(b, finals[gid], closes.get(gid), wh0900.get(key), now))
        append_jsonl(p["grades"], new_g)
    print(
        f"momentum-forward grade: {len(new_n)} new nights, {len(new_b)} new bets,"
        f" {len(new_g)} new grades ({len(all_bets)} bets, {len(graded) + len(new_g)} graded)"
    )
    if not args.verdict:
        return 0
    bets_l = list(mf.first_by_key(read_jsonl(p["bets"])).values())
    grades_l = mf.first_by_key(read_jsonl(p["grades"]))
    ok, cutoff, why = mf.verdict_ready(bets_l, grades_l, now, final=args.final)
    if not ok:
        print(f"momentum-forward verdict REFUSED: {why}. No ROI before the verdict (spec).")
        return REFUSED_EXIT
    result = mf.run_test(bets_l, grades_l, cutoff)
    result["reason"] = why
    print(json.dumps(result, indent=1, default=str) if args.json else mf.render_verdict(result))
    return 0


def status_text(caps, infos, bets, finals, closes, now: datetime, out: Path) -> str:
    """Coverage only: never ROI or win %."""
    lines = [f"Momentum forward test status ({mf.TEST_ID}; watch-only, coverage only)"]
    files = [c for c in caps if c["ts"] is not None]
    lines.append(
        f"captures: {len(files)} files"
        + (
            f", {min(c['ts'] for c in files):%Y-%m-%d %H:%M}Z"
            f" .. {max(c['ts'] for c in files):%Y-%m-%d %H:%M}Z"
            if files
            else ""
        )  # fmt: skip
    )
    scopes = Counter(c.get("scope") for c in caps)
    want = "books=" + ",".join(mf.BOOKS)
    if set(scopes) - {want}:
        lines.append(f"  WARNING other book scopes: {dict(scopes)}")
    n_bets: Counter = Counter()
    n_graded: Counter = Counter()
    n_pending: Counter = Counter()
    clv: dict[str, list] = defaultdict(list)
    lines.append(
        "night D    | T     fb | frozen    | games WH all | base H1 H2 H4 H5 | graded pend"
    )
    for info in infos:
        d = info["day"]
        nb = [b for b in bets if b["day"] == d]
        if "t_slot" not in info:
            lines.append(f"{d} | {info['status']}")
            continue
        fz = ("DS" if info.get("frozen_ds") else "ds-WH") if info.get("frozen_mb") else "-"
        fz += "+MB" if info.get("mb_fresh") else ("+MBstale" if info.get("frozen_mb") else "")
        c = info.get("counts") or {}
        arm_n = Counter(a for b in nb for a in b["arms"])
        g = sum(b["game_id"] in finals for b in nb)
        pend = sum(
            mf.bet_state(b, b["game_id"] in finals, now) == "pending" for b in nb
        )  # fmt: skip
        for b in nb:
            st = mf.bet_state(b, b["game_id"] in finals, now)
            for a in b["arms"]:
                if a in ("H4", "H5") and date.fromisoformat(d) < mf.AMENDMENT_FROM:
                    continue
                n_bets[a] += 1
                n_graded[a] += st == "graded"
                n_pending[a] += st == "pending"
                close = closes.get(b["game_id"])
                line = b["best_line"] if a == "H3" else b["line"]
                if close is not None and line is not None:
                    clv[a].append(mf.toward(b["side"], line, close))
        amd = date.fromisoformat(d) >= mf.AMENDMENT_FROM
        h45 = f"{arm_n['H4']:2d} {arm_n['H5']:2d}" if amd else " -  -"
        lines.append(
            f"{d} | {info['t_slot'][:2]}:{info['t_slot'][2:]} {'F' if info['t_fallback'] else ' '}"
            f"  | {fz:<9} | {c.get('games', 0):5d} {c.get('wh', 0):2d} {c.get('all_inputs', 0):3d}"
            f" | {len(nb):4d} {arm_n['H1']:2d} {arm_n['H2']:2d} {h45}"
            f" | {g:6d} {pend:4d}"
            + ("" if info.get("ready") else "  (T+60 not passed)")
            + ("" if info["status"].startswith("ok") else f"  {info['status']}")
        )
    lines.append("missing scheduled slots on night D-1 (09:00, 12:00-21:30 PT):")
    gaps = [(i["day"], i["missing_slots"]) for i in infos if i.get("missing_slots")]
    for d, ms in gaps:
        lines.append(f"  D {d}: {len(ms)} missing ({', '.join(ms)})")
    if not gaps:
        lines.append("  none")
    no_0900 = [i["day"] for i in infos if "t_slot" in i and not i.get("has_0900")]
    if no_0900:
        lines.append(f"no 0@09:00 capture on D (CLV to WH 0@09:00 missing): {', '.join(no_0900)}")
    lines.append("arm totals (H4/H5 from D 2026-11-30): bets / graded / pending; CLV vs ESPN close")
    for a in mf.ARMS:
        xs = clv[a]
        cl = "-"
        if xs:
            pos = sum(x > 0 for x in xs) / len(xs)
            cl = f"{sum(xs) / len(xs):+.2f} pts, {pos:.0%} > 0 (n {len(xs)})"
        lines.append(f"  {a:<3} {n_bets[a]:4d} / {n_graded[a]:4d} / {n_pending[a]:3d}; CLV {cl}")
    lines.append(
        f"verdict condition: H1 {n_graded['H1']}/{mf.VERDICT_N} graded, or D = {mf.VERDICT_CAP}"
        " (no ROI / win % before then)"
    )
    logged = {k: len(read_jsonl(out / f)) for k, f in FILES.items()}
    lines.append("recorded rows: " + ", ".join(f"{k} {v}" for k, v in logged.items()) + f" ({out})")
    return "\n".join(lines)


def cmd_status(args) -> int:
    now = datetime.now(UTC)
    res = evaluate_all(args, now)
    if res is None:
        print("momentum-forward status: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    caps, infos, bets, finals, closes = res
    print(status_text(caps, infos, bets, finals, closes, now, Path(args.out_dir)))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="deepsports momentum-forward", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("status", "grade"):
        s = sub.add_parser(name)
        s.add_argument("--out-dir", default=str(OUT_DIR))
        s.add_argument("--live-dir", default=str(LIVE_DIR))
        s.add_argument("--lock-wait", type=float, default=30.0)
        s.add_argument("--retry-after", type=float, default=30.0)
        if name == "grade":
            s.add_argument("--verdict", action="store_true",
                           help="compute the test (refused before the verdict)")  # fmt: skip
            s.add_argument("--final", action="store_true",
                           help="with --verdict: collection stopped for good")  # fmt: skip
            s.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if getattr(args, "final", False) and not args.verdict:
        p.error("--final needs --verdict")
    try:
        config.require_data_dir()
    except config.DataDirUnavailable as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return cmd_grade(args) if args.cmd == "grade" else cmd_status(args)
