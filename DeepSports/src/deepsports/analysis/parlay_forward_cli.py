"""`deepsports parlay-forward status|grade`: the pre-registered parlay-leg forward test F1-F4.

Watch-only. Spec: docs/results/2026-11-29-parlay-forward-preregistration.md; logic in
`analysis/parlay_forward.py`. Reads the warehouse (one read-only open, lock wait, one retry), the
OddsPapi Circa grab files (BOOKS_DIR/circa/<D>.json, totals only, so the neutral-site spread
orientation does not matter), the Odds API live captures (RAW_DIR/oddsapi/live/basketball_ncaab/
*.json.gz, top level) and et-v1's bets (REPORTS_DIR/early-totals/bets.jsonl). Never writes any of
them.

- `status`: counts and coverage only (legs per test and state, source coverage). It never prints
  ROI or win %.
- `grade`: appends under REPORTS_DIR/parlay-forward/, first row per key wins (append-only,
  idempotent): `legs.jsonl` (one row per (test, day, game_id) once the leg is graded, has no line
  to grade at, or has no final 48 h after tip) and `days.jsonl` (F3 source coverage per past day
  D). `--verdict` computes the test from `legs.jsonl` and refuses before D 2027-04-12 (US/Eastern)
  or while legs are pending, unless `--final`.
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from deepsports import config
from deepsports.analysis import momentum_forward as mf
from deepsports.analysis import parlay_forward as pf
from deepsports.analysis.early_totals_cli import append_jsonl, read_jsonl
from deepsports.analysis.et_v2_lines import PT, match_event, ts
from deepsports.analysis.shooting_luck import game_total_luck
from deepsports.sources.oddsapi_live import stamp_ts

LIVE_DIR = config.RAW_DIR / "oddsapi" / "live" / "basketball_ncaab"
CIRCA_DIR = config.BOOKS_DIR / "circa"
ET_BETS = config.REPORTS_DIR / "early-totals" / "bets.jsonl"
OUT_DIR = config.REPORTS_DIR / "parlay-forward"
FILES = {"legs": "legs.jsonl", "days": "days.jsonl"}
BUSY_EXIT = 3
REFUSED_EXIT = 4
WH_SLOT = time(21, 0)

GAMES_SQL = """
WITH cl AS (
    SELECT * FROM odds_snapshots WHERE source = 'closing'
    QUALIFY row_number() OVER (PARTITION BY game_id ORDER BY captured_at DESC) = 1
), op AS (
    SELECT * FROM odds_snapshots WHERE source = 'opening'
    QUALIFY row_number() OVER (PARTITION BY game_id ORDER BY captured_at) = 1
), hv AS (
    SELECT t.league, t.team_id, t.season_year, v.elevation_m
    FROM team_home_venues t LEFT JOIN venues v USING (venue_id)
), tg AS (
    -- F2 rest as N05 (situational/build.py): NBA regular-season games, venue-local dates
    SELECT g.game_id, g.season_year, g.start_time_utc, t.team_id,
           CAST(CASE WHEN v.tz IS NOT NULL THEN timezone(v.tz, g.start_time_utc)
                     ELSE timezone('UTC', g.start_time_utc) - INTERVAL 5 HOUR END AS DATE) AS d
    FROM games g
    LEFT JOIN venues v ON v.venue_id = g.venue_id
    JOIN (SELECT game_id, home_team_id AS team_id FROM games
          UNION ALL SELECT game_id, away_team_id FROM games) t ON t.game_id = g.game_id
    WHERE g.league = 'nba' AND g.season_type = 2
      AND g.status NOT IN ('STATUS_POSTPONED', 'STATUS_CANCELED')
), nr AS (
    SELECT game_id, team_id,
           date_diff('day', lag(d) OVER (PARTITION BY season_year, team_id
                                         ORDER BY start_time_utc, game_id), d) AS rest
    FROM tg
)
SELECT g.game_id, g.league, g.start_time_utc, g.status, g.home_score, g.away_score, g.venue_id,
       v.elevation_m,
       h.abbreviation, h.display_name, h.location, h.name, h.listed,
       a.abbreviation, a.display_name, a.location, a.name, a.listed,
       hvh.elevation_m, hva.elevation_m, nh.rest, na.rest,
       cl.over_under, cl.over_price, cl.under_price, cl.spread_home, cl.spread_home_price,
       cl.spread_away_price,
       op.over_under, op.over_price, op.under_price, op.spread_home, op.spread_home_price,
       op.spread_away_price
FROM games g
JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
LEFT JOIN venues v ON v.venue_id = g.venue_id
LEFT JOIN hv hvh ON hvh.league = g.league AND hvh.team_id = g.home_team_id
                AND hvh.season_year = g.season_year
LEFT JOIN hv hva ON hva.league = g.league AND hva.team_id = g.away_team_id
                AND hva.season_year = g.season_year
LEFT JOIN nr nh ON nh.game_id = g.game_id AND nh.team_id = g.home_team_id
LEFT JOIN nr na ON na.game_id = g.game_id AND na.team_id = g.away_team_id
LEFT JOIN cl ON cl.game_id = g.game_id
LEFT JOIN op ON op.game_id = g.game_id
WHERE g.league IN ('nba', 'ncaab') AND g.season_type = 2
  AND g.start_time_utc >= ? AND g.start_time_utc < ?
"""
ODDS_KEYS = (
    "over_under",
    "over_price",
    "under_price",
    "spread_home",
    "spread_home_price",
    "spread_away_price",
)


def _team(abbr, disp, loc, name) -> dict:
    return {"abbr": abbr, "display_name": disp, "location": loc, "name": name}


def _odds(vals: Sequence[Any]) -> dict | None:
    d = dict(zip(ODDS_KEYS, vals, strict=True))
    return d if any(v is not None for v in d.values()) else None


def load_games(con, lo: datetime, hi: datetime) -> dict[str, dict[str, Any]]:
    out = {}
    for r in con.execute(GAMES_SQL, [lo, hi]).fetchall():
        tip = ts(r[2])
        final = None
        if r[3] == "STATUS_FINAL" and r[4] is not None and r[5] is not None:
            final = {"home": float(r[4]), "away": float(r[5])}
        out[str(r[0])] = {
            "game_id": str(r[0]),
            "league": r[1],
            "tip": tip,
            "start_time_utc": tip,
            "day": pf.espn_day(tip),
            "final": final,
            "venue_id": r[6],
            "elevation_m": r[7],
            "home": _team(*r[8:12]),
            "away": _team(*r[13:17]),
            "home_d1": bool(r[12]),
            "away_d1": bool(r[17]),
            "home_venue_elev": r[18],
            "away_venue_elev": r[19],
            "home_rest": None if r[20] is None else int(r[20]),
            "away_rest": None if r[21] is None else int(r[21]),
            "close": _odds(r[22:28]),
            "opener": _odds(r[28:34]),
        }
    return out


# ---------- files ----------


class Captures:
    """Odds API live captures, loaded on demand by file-name slot."""

    def __init__(self, live_dir: Path):
        self.files = {}
        for p in sorted(live_dir.glob("*.json.gz")) if live_dir.exists() else []:
            slot = stamp_ts(p.name)
            if slot is not None:
                self.files[p] = slot
        self._cache: dict[Path, dict | None] = {}

    def load(self, p: Path) -> dict | None:
        if p not in self._cache:
            try:
                with gzip.open(p, "rt", encoding="utf-8") as fh:
                    resp = json.load(fh)
                c = mf.capture(resp, self.files[p]) if isinstance(resp, dict) else None
                if c is not None:
                    c["file"] = p.name
                self._cache[p] = c
            except (OSError, ValueError):
                self._cache[p] = None
        return self._cache[p]

    def at_slot(self, slot: datetime) -> dict | None:
        """The capture file named for `slot`, if its envelope time is within 30 min of it."""
        for p, s in self.files.items():
            if s == slot:
                c = self.load(p)
                if c is not None and c["ts"] is not None and abs(c["ts"] - slot) <= pf.SLOT_TOL:
                    return c
        return None

    def slot(self, day: date, t: time) -> dict | None:
        """The capture of scheduled slot `t` PT on `day` (request time within 10 minutes)."""
        want = mf.at_pt(day, t)
        for p, slot in self.files.items():
            if slot == want:
                c = self.load(p)
                if c is not None and mf.in_slot(c, day, t):
                    return c
        return None

    def last_ts(self) -> datetime | None:
        return max(self.files.values(), default=None)


def load_circa(circa_dir: Path, d: date) -> dict | None:
    try:
        data = json.loads((circa_dir / f"{d.isoformat()}.json").read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("lines"), list) else None


def et_v1_bets(path: Path) -> list[dict]:
    """et-v1 rows, first row per game_id."""
    seen, out = set(), []
    for r in read_jsonl(path):
        if r.get("rule_version") != "et-v1" or r.get("game_id") is None:
            continue
        gid = str(r["game_id"])
        if gid not in seen:
            seen.add(gid)
            out.append(r)
    return out


# ---------- candidate legs ----------


def _leg(test: str, g: Mapping, market: str, side: str, main_at, source: str, **kw) -> dict:
    return {
        "test": test,
        "day": g["day"].isoformat(),
        "game_id": g["game_id"],
        "league": g["league"],
        "tip_utc": pf._iso(g["tip"]),
        "home": g["home"]["abbr"],
        "away": g["away"]["abbr"],
        "market": market,
        "side": side,
        "line_source": source,
        "_main_at": main_at,
        "_alt_at": kw.pop("alt_at", {}),
        "tags": kw.pop("tags", {}),
        **kw,
    }


class Evaluator:
    """Every candidate leg of F1-F4 from one read-only connection and the files."""

    def __init__(self, con, args, now: datetime):
        self.con, self.now = con, now
        self.caps = Captures(Path(args.live_dir))
        self.circa_dir = Path(args.circa_dir)
        self.et_path = Path(args.et_bets)
        today = now.astimezone(mf.ET).date()
        self.last_day = min(today + timedelta(days=1), max(pf.END.values()))
        self.days = [
            pf.START + timedelta(days=i) for i in range((self.last_day - pf.START).days + 1)
        ]
        self.games: dict[str, dict] = {}
        if self.days:
            lo = mf.at_pt(pf.START - timedelta(days=1), time(0))
            hi = mf.at_pt(self.last_day + timedelta(days=2), time(0))
            self.games = load_games(con, lo, hi)
        self.f3_days: list[dict] = []
        self._wh: dict[date, dict] = {}

    def counted(self, g: Mapping) -> bool:
        return pf.in_period(g["league"], g["day"]) and g["day"] <= self.last_day

    def f1(self) -> list[dict]:
        out = []
        for g in self.games.values():
            if g["league"] != "ncaab" or not self.counted(g):
                continue
            if not pf.f1_qualifies(g["home_d1"], g["away_d1"], g["elevation_m"]):
                continue
            q = self._wh2100(g["day"]).get(g["game_id"]) or {}
            wh = (q[pf.WH][0], q[pf.WH][1]) if pf.WH in q else None
            hv = (g["home_venue_elev"], g["away_venue_elev"])
            out.append(
                _leg("F1", g, "total", "over", pf.total_line(g["close"], "over"), "espn close",
                     alt_at={"opener": pf.total_line(g["opener"], "over"), "wh2100": wh},
                     tags={"elevation_m": g["elevation_m"],
                           "elev_hi": g["elevation_m"] >= pf.ELEV_HI_M,
                           "both_home_hi": all(e is not None and e >= pf.ELEV_M for e in hv),
                           "home_venue_elev": hv[0], "away_venue_elev": hv[1]})
            )  # fmt: skip
        return out

    def f2(self) -> list[dict]:
        out = []
        for g in self.games.values():
            if g["league"] != "nba" or not self.counted(g):
                continue
            side = pf.f2_side(g["home_rest"], g["away_rest"])
            if side is None:
                continue
            rr, orr = (
                (g["home_rest"], g["away_rest"]) if side == "home" else
                (g["away_rest"], g["home_rest"])
            )  # fmt: skip
            out.append(
                _leg("F2", g, "spread", side, pf.spread_line(g["close"], side), "espn close",
                     alt_at={"opener": pf.spread_line(g["opener"], side)},
                     tags={"rest": rr, "opp_rest": orr, "gap": pf.rest_edge(rr, orr)})
            )  # fmt: skip
        return out

    def _wh2100(self, d: date) -> dict:
        """Quotes of the 21:00 PT capture on D-1 (F1's WH secondary), per day."""
        if d not in self._wh:
            cap = self.caps.slot(d - timedelta(days=1), WH_SLOT)
            self._wh[d] = {} if cap is None else mf.game_quotes(cap, self._near(d))
        return self._wh[d]

    def _near(self, d: date) -> list[dict]:
        return [
            g
            for g in self.games.values()
            if g["league"] == "ncaab" and abs((g["day"] - d).days) <= 1
        ]

    def f3(self) -> list[dict]:
        """Every Circa day file from D START-1 on, as the soft-line study's `vs_pin`; each leg
        counts under its game's own ESPN date, once (first file wins)."""
        out, seen = [], set()
        self.f3_days = []
        college = [g for g in self.games.values() if g["league"] == "ncaab"]
        first = pf.START - timedelta(days=1)
        for i in range((self.last_day - first).days + 1):
            d = first + timedelta(days=i)
            data = load_circa(self.circa_dir, d)
            if data is None:
                if pf.in_period("ncaab", d):
                    self.f3_days.append({"test": "F3", "day": d.isoformat(),
                                         "status": "no Circa file"})  # fmt: skip
                continue
            info: dict[str, Any] = {"test": "F3", "day": d.isoformat()}
            self.f3_days.append(info)
            grabbed = ts(data.get("grabbed_at") or data.get("read_at"))
            tots = {
                gid: q
                for gid, q in pf.circa_totals(data["lines"]).items()
                if gid in self.games and self.games[gid]["league"] == "ncaab"
            }
            info |= {"circa_grabbed_at": pf._iso(grabbed), "circa_totals": len(tots)}
            slot = pf.slot_of(grabbed) if grabbed else None
            cap = self.caps.at_slot(slot) if slot else None
            info["slot"] = pf._iso(slot)
            if cap is None:
                info["status"] = "no Odds API capture at the grab's slot"
                continue
            pins = pf.pinnacle_totals(cap, college, match_event)
            info |= {"pin_capture_ts": pf._iso(cap["ts"]), "pin_quoted": 0, "legs": 0}
            info["status"] = "ok"
            for gid, (pt, po, pu) in tots.items():
                pin = pins.get(gid)
                if pin is None:
                    continue
                info["pin_quoted"] += 1
                g = self.games[gid]
                side = pf.f3_side(pt, pin)
                if side is None or gid in seen or not self.counted(g):
                    continue
                seen.add(gid)
                info["legs"] += 1
                out.append(
                    _leg("F3", g, "total", side, (pt, po if side == "over" else pu),
                         "circa oddspapi",
                         tags={"side": side, "circa": pt, "pinnacle": pin,
                               "pin_capture_ts": pf._iso(cap["ts"]), "slot": pf._iso(slot),
                               "circa_file": d.isoformat(), "circa_grabbed_at": pf._iso(grabbed)})
                )  # fmt: skip
        return out

    def f4(self, logged: set) -> tuple[list[dict], dict]:
        out = []
        cov = Counter()
        for b in et_v1_bets(self.et_path):
            gid = str(b["game_id"])
            g = self.games.get(gid)
            if g is None:
                tip = ts(b.get("tip_utc"))
                if tip is not None and pf.in_period("ncaab", pf.espn_day(tip)):
                    cov["not in warehouse window"] += 1
                continue
            if g["league"] != "ncaab" or not self.counted(g):
                continue
            cov["et-v1 legs"] += 1
            side = b.get("side")
            if ("F4", g["day"].isoformat(), gid) in logged:
                continue  # luck already recorded
            luck = game_total_luck(self.con, gid)
            grp = pf.f4_group(side, luck)
            cov["luck undefined"] += luck is None
            cov["disagree"] += grp == "disagree"
            out.append(
                _leg("F4", g, "total", side, (float(b["line"]), b.get("price")),
                     f"et-v1 {b.get('book')} {b.get('line_source')}",
                     tags={"group": grp, "luck": None if luck is None else round(luck, 4),
                           "luck_defined": luck is not None, "side": side},
                     et_logged_at=b.get("logged_at"))
            )  # fmt: skip
        return out, dict(cov)

    def all_legs(self, logged: set) -> tuple[list[dict], dict]:
        f4, cov = self.f4(logged)
        return self.f1() + self.f2() + self.f3() + f4, cov


def finish(leg: dict, g: Mapping, now: datetime) -> dict:
    """Leg + state, main and secondary grades (when final)."""
    final = g["final"]
    main = pf.grade_at(leg, leg["_main_at"], final) if final else None
    alt = {k: pf.grade_at(leg, at, final) for k, at in leg["_alt_at"].items()} if final else {}
    state = pf.leg_state(g["tip"], final, main, now)
    row = {k: v for k, v in leg.items() if not k.startswith("_")}
    return row | {"state": state, "final": final, "main": main, "alt": alt}


def evaluate(args, now: datetime):
    """(legs with state, F4 coverage, F3 day rows, games) or None when the warehouse is busy."""
    from deepsports.momentum_freeze import open_read_only

    db = open_read_only(args.lock_wait, args.retry_after)
    if db is None:
        return None
    try:
        logged = set(pf.first_by_key(read_jsonl(Path(args.out_dir) / FILES["legs"])))
        ev = Evaluator(db.con, args, now)
        legs, cov = ev.all_legs(logged)
        rows = [finish(lg, ev.games[lg["game_id"]], now) for lg in legs]
    finally:
        db.close()
    return rows, cov, ev.f3_days, ev


# ---------- commands ----------


def cmd_grade(args) -> int:
    now = datetime.now(UTC)
    res = evaluate(args, now)
    if res is None:
        print("parlay-forward grade: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    rows, _cov, f3_days, _ev = res
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    p = {k: out / f for k, f in FILES.items()}
    today = now.astimezone(mf.ET).date()
    with (out / ".lock").open("a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        have = pf.first_by_key(read_jsonl(p["legs"]))
        new = [
            r | {"logged_at": pf._iso(now)}
            for r in rows
            if r["state"] in pf.STATES and pf.key_of(r) not in have
        ]
        append_jsonl(p["legs"], new)
        have_d = {r["day"] for r in read_jsonl(p["days"])}
        new_d = [
            i | {"evaluated_at": pf._iso(now)}
            for i in f3_days
            if date.fromisoformat(i["day"]) < today and i["day"] not in have_d
        ]
        append_jsonl(p["days"], new_d)
    by = Counter(r["test"] for r in new)
    print(
        f"parlay-forward grade: {len(new)} new legs"
        + (" (" + ", ".join(f"{t} {by[t]}" for t in pf.TESTS if by[t]) + ")" if new else "")
        + f", {len(new_d)} new F3 day rows ({len(have) + len(new)} legs recorded)"
    )
    if not args.verdict:
        return 0
    pending = sum(r["state"] == "pending" for r in rows)
    ok, why = pf.verdict_ready(pending, now, final=args.final)
    if not ok:
        print(f"parlay-forward verdict REFUSED: {why}. No ROI before the verdict (spec).")
        return REFUSED_EXIT
    legs = list(pf.first_by_key(read_jsonl(p["legs"])).values())
    result = pf.run_test(legs)
    result["reason"] = why
    print(json.dumps(result, indent=1, default=str) if args.json else pf.render_verdict(result))
    return 0


def status_text(rows, cov, f3_days, ev, now: datetime, out: Path) -> str:
    """Counts and coverage only: never ROI or win %."""
    today = now.astimezone(mf.ET).date()
    lines = [f"Parlay forward test status ({pf.TEST_ID}; watch-only, counts and coverage only)"]
    lines.append(
        f"counted: D {pf.START} .. {pf.END['ncaab']} (college), .. {pf.END['nba']} (NBA);"
        f" today (ET) {today}"
    )
    recorded = pf.first_by_key(read_jsonl(out / FILES["legs"]))
    if today < pf.START:
        lines.append(
            f"nothing counted yet: the counted period starts D {pf.START}"
            + (" (legs below are pending, not graded)" if rows else "")
        )
    lines.append("legs per test (live): pending / graded / no_close / no_result | recorded rows")
    states = {t: Counter() for t in pf.TESTS}
    for r in rows:
        states[r["test"]][r["state"]] += 1
    rec = Counter(k[0] for k in recorded)
    for t in pf.TESTS:
        s = states[t]
        if t == "F4":  # logged F4 legs are not rebuilt; count them from the file
            for k, r in recorded.items():
                if k[0] == "F4":
                    s[r["state"]] += 1
        lines.append(
            f"  {t}: {s['pending']:4d} / {s['graded']:4d} / {s['no_close']:3d} /"
            f" {s['no_result']:3d} | {rec[t]}"
        )
    games = [g for g in ev.games.values() if ev.counted(g)]
    d1 = [g for g in games if g["league"] == "ncaab" and g["home_d1"] and g["away_d1"]]
    lines.append(
        f"F1 inputs: {len(d1)} D1-vs-D1 games in the period so far,"
        f" {sum(g['elevation_m'] is not None for g in d1)} with venue elevation,"
        f" {sum((g['elevation_m'] or 0) >= pf.ELEV_M for g in d1)} at >= {pf.ELEV_M} m"
    )
    for lg in ("ncaab", "nba"):
        fin = [g for g in games if g["league"] == lg and g["final"]]
        cl = sum(
            g["close"] is not None
            and g["close"].get("over_under" if lg == "ncaab" else "spread_home") is not None
            for g in fin
        )  # fmt: skip
        lines.append(f"close coverage {lg}: {cl}/{len(fin)} final games with an ESPN close")
    nba = [g for g in games if g["league"] == "nba"]
    lines.append(
        f"F2 inputs: {len(nba)} NBA games, "
        f"{sum(g['home_rest'] is not None and g['away_rest'] is not None for g in nba)} with rest"
    )
    ok = [i for i in f3_days if i.get("status") == "ok"]
    lines.append(
        f"F3 sources: {len(f3_days)} days, {sum('circa_grabbed_at' in i for i in f3_days)} with a"
        f" Circa file, {len(ok)} with a capture at the grab's 30-min slot"
        + (f" (last {ok[-1]['day']})" if ok else "")
    )
    for i in f3_days:
        if i["status"] != "ok" and date.fromisoformat(i["day"]) <= today:
            lines.append(f"  D {i['day']}: {i['status']}")
    if ok:
        lines.append(
            f"  Circa totals {sum(i['circa_totals'] for i in ok)},"
            f" Pinnacle quoted {sum(i['pin_quoted'] for i in ok)},"
            f" legs {sum(i['legs'] for i in ok)}"
        )
    lines.append(
        "F4 inputs (unrecorded legs): "
        + (", ".join(f"{k} {v}" for k, v in sorted(cov.items())) or "none")
    )
    last_cap = ev.caps.last_ts()
    lines.append(
        "source check: latest Odds API live capture "
        + (f"{last_cap:%Y-%m-%d %H:%M}Z" if last_cap else "none")
        + "; Circa today "
        + ("yes" if load_circa(ev.circa_dir, now.astimezone(PT).date()) else "no")
        + f"; et-v1 bets {len(et_v1_bets(ev.et_path))} rows"
    )
    lines.append(f"verdict: after D {pf.VERDICT_AFTER} (no ROI / win % before then)")
    lines.append(
        "recorded rows: "
        + ", ".join(f"{k} {len(read_jsonl(out / f))}" for k, f in FILES.items())
        + f" ({out})"
    )
    return "\n".join(lines)


def cmd_status(args) -> int:
    now = datetime.now(UTC)
    res = evaluate(args, now)
    if res is None:
        print("parlay-forward status: warehouse busy (a writer holds the lock); try again later")
        return BUSY_EXIT
    rows, cov, f3_days, ev = res
    print(status_text(rows, cov, f3_days, ev, now, Path(args.out_dir)))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="deepsports parlay-forward", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("status", "grade"):
        s = sub.add_parser(name)
        s.add_argument("--out-dir", default=str(OUT_DIR))
        s.add_argument("--live-dir", default=str(LIVE_DIR))
        s.add_argument("--circa-dir", default=str(CIRCA_DIR))
        s.add_argument("--et-bets", default=str(ET_BETS))
        s.add_argument("--lock-wait", type=float, default=30.0)
        s.add_argument("--retry-after", type=float, default=30.0)
        if name == "grade":
            s.add_argument("--verdict", action="store_true",
                           help="compute the test (refused before the verdict date)")  # fmt: skip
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
