"""ESPN home/away swaps on stored odds rows (2026-11-30 follow-up to the 2026-11-29 book-line fix),
on real data: tests/fixtures/espn_ncaab_swap_401920530.json holds the cached ESPN scoreboard
event for St. John's vs Louisville (2026-11-26, Michelob ULTRA Arena, neutral; final SJU 90,
LOU 93, ESPN has SJU home) and the warehouse's odds rows for it as stored before the fix. The
first pregame row (2026-11-24 23:15 PT, "SJU -4.5", spread_home +4.5, ML 170 / -205) was captured
while ESPN had Louisville home; ESPN swapped by the next capture (08:45 PT).

The "before the swap" scoreboard event used below is the real event with its two competitors'
`homeAway` exchanged, i.e. what ESPN showed at 23:15 (the stored row proves the orientation).
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from deepsports import config, odds_orient
from deepsports.analysis.ensemble_bets import as_made, grade_pick, load_finals
from deepsports.analysis.model_picks import grade_picks
from deepsports.moon import ledger
from deepsports.parse_espn import parse_scoreboard
from deepsports.quality import run_checks
from deepsports.store import ODDS_COLS, Store

FIX = json.loads(
    (Path(__file__).parent / "fixtures" / "espn_ncaab_swap_401920530.json").read_text()
)
GID, SJU, LOU = "401920530", "2599", "97"
TZ = config.LOCAL_TZ
BEFORE_SWAP = datetime(2026, 11, 25, 0, 0, tzinfo=TZ)  # LOU home at ESPN
AFTER_SWAP = datetime(2026, 11, 25, 12, 0, tzinfo=TZ)  # SJU home


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def legacy_rows() -> list[dict]:
    return [
        {c: (_ts(r[c]) if c == "captured_at" else r.get(c)) for c in ODDS_COLS}
        | {"home_team_id": None}
        for r in FIX["odds_rows"]
    ]


def scoreboard(swapped: bool = False, pre: bool = False) -> dict:
    ev = copy.deepcopy(FIX["event"])
    comp = ev["competitions"][0]
    if swapped:
        for c in comp["competitors"]:
            c["homeAway"] = "away" if c["homeAway"] == "home" else "home"
    if pre:
        ev["status"]["type"] |= {"state": "pre", "completed": False, "name": "STATUS_SCHEDULED"}
        comp["odds"] = [_scoreboard_odds_block(swapped)]
    return {"events": [ev]}


def _scoreboard_odds_block(lou_home: bool) -> dict:
    """ESPN's scoreboard odds block for the 23:15 line, from its home team's view."""
    h, a = (170, -205) if lou_home else (-205, 170)
    return {
        "provider": {"name": "Draft Kings"},
        "details": "SJU -4.5",
        "spread": 4.5 if lou_home else -4.5,
        "overUnder": 151.5,
        "moneyline": {"home": {"close": {"odds": str(h)}}, "away": {"close": {"odds": str(a)}}},
    }


def teams() -> list[dict]:
    out = []
    for c in FIX["event"]["competitions"][0]["competitors"]:
        t = c["team"]
        out.append({"team_id": t["id"], "league": "ncaab", "abbreviation": t["abbreviation"],
                    "display_name": t["displayName"], "location": t["location"],
                    "name": t["name"]})  # fmt: skip
    return out


@pytest.fixture
def db():
    st = Store(":memory:")
    st.upsert_teams(teams())
    yield st
    st.close()


def odds(db, source="pregame"):
    cur = db.con.execute(
        "SELECT captured_at, spread_home, home_moneyline, away_moneyline, spread_home_price, "
        "spread_away_price, over_under, home_team_id FROM odds_snapshots WHERE source = ? "
        "ORDER BY captured_at",
        [source],
    )
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


# ---------- pure pieces ----------


def test_capture_swapped_reads_details_against_the_current_teams():
    first = FIX["odds_rows"][2]  # pregame 2026-11-24 23:15
    assert first["details"] == "SJU -4.5" and first["spread_home"] == 4.5
    assert odds_orient.capture_swapped(first["details"], first["spread_home"], "SJU", "LOU")
    later = FIX["odds_rows"][3]
    assert (
        odds_orient.capture_swapped(later["details"], later["spread_home"], "SJU", "LOU") is False
    )
    assert odds_orient.capture_swapped(None, 4.5, "SJU", "LOU") is None
    assert odds_orient.capture_swapped("EVEN 0", 0.0, "SJU", "LOU") is None


def test_infer_swapped_fills_gaps_from_neighbours():
    assert odds_orient.infer_swapped([None, True, None, False, None]) == [
        True, True, True, False, False]  # fmt: skip
    assert odds_orient.infer_swapped([None, None]) == [False, False]


def test_flip_values_keeps_totals_and_details():
    r = FIX["odds_rows"][2]
    f = odds_orient.flip_values(r)
    assert (f["spread_home"], f["home_moneyline"], f["away_moneyline"]) == (-4.5, -205, 170)
    assert (f["spread_home_price"], f["spread_away_price"]) == (-102, -118)
    assert (f["over_under"], f["details"]) == (r["over_under"], r["details"])


# ---------- one-time correction ----------


def test_orient_legacy_odds_flips_rows_captured_before_the_swap(db):
    games, _ = parse_scoreboard(scoreboard(), league="ncaab")
    db.upsert_games(games)
    db._write("odds_snapshots", legacy_rows(), mode="insert")
    assert [c.failures for c in run_checks(db) if "current home/away" in c.name] == [1]

    assert db.orient_legacy_odds(dry_run=True) == {"rows": 22, "flipped": 1, "games": 1}
    assert odds(db)[0]["home_team_id"] is None  # dry run wrote nothing
    assert db.orient_legacy_odds() == {"rows": 22, "flipped": 1, "games": 1}
    pre = odds(db)
    assert pre[0] | {"captured_at": None} == {
        "captured_at": None, "spread_home": -4.5, "home_moneyline": -205, "away_moneyline": 170,
        "spread_home_price": -102, "spread_away_price": -118, "over_under": pre[0]["over_under"],
        "home_team_id": LOU,  # ESPN's home at capture
    }  # fmt: skip
    assert {r["home_team_id"] for r in pre[1:]} == {SJU}
    assert all(r["spread_home"] < 0 for r in pre)  # SJU favored throughout, now on SJU's view
    closing = odds(db, "closing")
    assert closing[0]["spread_home"] == -1.5 and closing[0]["home_team_id"] == SJU
    assert [c.failures for c in run_checks(db) if "current home/away" in c.name] == [0]
    # idempotent
    assert db.orient_legacy_odds() == {"rows": 0, "flipped": 0, "games": 0}
    assert odds(db) == pre
    # orientation history for graders
    at = db.home_teams_at([(GID, BEFORE_SWAP), (GID, AFTER_SWAP)])
    assert at == {(GID, BEFORE_SWAP): LOU, (GID, AFTER_SWAP): SJU}


# ---------- future swaps, in the writer path ----------


def test_parse_scoreboard_stamps_espn_home():
    _, rows = parse_scoreboard(scoreboard(swapped=True, pre=True), league="ncaab")
    assert rows[0]["home_team_id"] == LOU and rows[0]["spread_home"] == 4.5


def test_update_detects_a_swap_and_flips_stored_rows(db):
    t0 = datetime(2026, 11, 24, 23, 15, tzinfo=TZ)
    games, rows = parse_scoreboard(scoreboard(swapped=True, pre=True), t0, league="ncaab")
    db.upsert_games(games)
    assert db.add_odds(rows) == 1
    # next `update`: ESPN now has SJU home (same line, from SJU's view)
    games, rows = parse_scoreboard(scoreboard(pre=True), t0 + timedelta(hours=9), league="ncaab")
    db.upsert_games(games)
    stored = odds(db)
    assert stored[0]["spread_home"] == -4.5 and stored[0]["home_moneyline"] == -205
    assert stored[0]["home_team_id"] == LOU  # capture stamp stays
    assert db.add_odds(rows) == 1  # same values, new stamp: the swap leaves a dated row
    assert [r["home_team_id"] for r in odds(db)] == [LOU, SJU]
    assert (
        db.add_odds([{**rows[0], "captured_at": rows[0]["captured_at"] + timedelta(hours=1)}]) == 0
    )
    assert db.upsert_games(games) == 1 and odds(db)[0]["spread_home"] == -4.5  # no double flip


def test_odds_snapshot_detects_a_swap_before_update_sees_it(db):
    t0 = datetime(2026, 11, 24, 23, 15, tzinfo=TZ)
    games, rows = parse_scoreboard(scoreboard(swapped=True, pre=True), t0, league="ncaab")
    db.upsert_games(games)
    db.add_odds(rows)
    # `odds-snapshot` writes odds only; its scoreboard already shows SJU home
    _, rows = parse_scoreboard(scoreboard(pre=True), t0 + timedelta(hours=9), league="ncaab")
    db.add_odds(rows)
    home, away = db.con.execute(
        "SELECT home_team_id, away_team_id FROM games WHERE game_id = ?", [GID]
    ).fetchone()
    assert (home, away) == (SJU, LOU)
    # the old row flipped to SJU's view; the new one (same line) kept for its new stamp
    stored = odds(db)
    assert [(r["spread_home"], r["home_moneyline"], r["home_team_id"]) for r in stored] == [
        (-4.5, -205, LOU), (-4.5, -205, SJU)]  # fmt: skip


# ---------- grading a spread pick made before the swap ----------


@pytest.fixture
def graded_db(db):
    games, _ = parse_scoreboard(scoreboard(), league="ncaab")  # final: SJU 90, LOU 93
    db.upsert_games(games)
    db._write("odds_snapshots", legacy_rows(), mode="insert")
    db.orient_legacy_odds()
    return db


# Made while ESPN had LOU home: "home +1.5" is Louisville +1.5 (LOU won by 3: a win).
PICK = {"game_id": GID, "league": "ncaab", "market": "spread", "side": "home", "line": 1.5,
        "price": -110, "stake": 1, "tier": "strong", "label": "LOU +1.5"}  # fmt: skip


def test_as_made_grades_the_side_in_pick_time_orientation(graded_db):
    finals = load_finals(graded_db.con, [GID])
    assert grade_pick(PICK, finals[GID])["grade"] == "loss"  # read as SJU +1.5: wrong
    then = as_made(graded_db.con, finals, BEFORE_SWAP.isoformat())[GID]
    assert then["swapped"] and (then["home_score"], then["away_score"]) == (93, 90)
    assert grade_pick(PICK, then)["grade"] == "win"
    now = as_made(graded_db.con, finals, AFTER_SWAP)[GID]
    assert not now["swapped"] and grade_pick({**PICK, "side": "away"}, now)["grade"] == "win"


def test_model_picks_grade_uses_run_time_orientation_and_clv(graded_db):
    run = {"run": "r", "picks": [PICK], "top": [PICK], "created_at": BEFORE_SWAP.isoformat()}
    out = grade_picks(graded_db.con, [run])
    assert out["top"]["record"] == "1-0-0"
    # close SJU -1.5 = LOU +1.5 from the pick's side: no CLV either way
    assert out["top"]["clv_mean"] == 0.0
    legacy = grade_picks(graded_db.con, [{k: v for k, v in run.items() if k != "created_at"}])
    assert legacy["top"]["record"] == "0-1-0"  # without the time: the old mis-grade


def test_moon_ledger_settles_legs_in_bet_time_orientation(graded_db):
    bet = {"id": "9", "created_at": BEFORE_SWAP.isoformat(), "kind": "bet", "market": "spread",
           "game_id": GID, "side": "home", "line": "1.5"}  # fmt: skip
    finals = load_finals(graded_db.con, [GID])
    assert ledger.settle(bet, finals) == ("loss", ["loss"])
    pairs = {("9", GID): (GID, BEFORE_SWAP)}
    at = graded_db.home_teams_at(pairs.values())
    homes = {g: at[p] for (_, g), p in pairs.items()}
    assert ledger.settle(bet, finals, homes) == ("win", ["win"])
