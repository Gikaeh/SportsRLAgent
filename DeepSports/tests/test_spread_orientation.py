"""Spread home/away orientation at neutral sites (2026-11-29 fix), on saved real data:
- oddspapi_odds_circasports_20261126_neutral.json (2026-11-26 14:04 grab, two fixtures):
  - LSU vs SMU (Acrisure Arena), LSU -7, participant 1 = LSU = Circa's Home. ESPN listed LSU
    home before tip and SMU home after the final.
  - Alabama vs Kansas State (T-Mobile Arena), participant 1 = Alabama = Circa's Away; the
    handicap +13.5 is Kansas State's line.
- wh_lines_early_20261121_neutral.json: a stored WH screenshot read of Cal Baptist vs Loyola
  Marymount (Acrisure Arena), matched while ESPN had LMU home; ESPN now has Cal Baptist home.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from deepsports.books import grab, oddspapi
from deepsports.circa.lines import parse_output
from deepsports.circa.match import (
    candidates_from_rows,
    check_spreads,
    flipped_vs_ref,
    game_teams,
    match_lines,
    ref_home_spread,
    reorient,
    reorient_payload,
)
from deepsports.store import Store

FIX = Path(__file__).parent / "fixtures"
FIXTURES = json.loads((FIX / "oddspapi_odds_circasports_20261126_neutral.json").read_text())
INDEX = oddspapi.market_index(
    json.loads((FIX / "oddspapi_markets_basketball_neutral.json").read_text())
)
WH = json.loads((FIX / "wh_lines_early_20261121_neutral.json").read_text())

LSU = {"abbr": "LSU", "display_name": "LSU Tigers", "location": "LSU", "name": "Tigers"}
SMU = {"abbr": "SMU", "display_name": "SMU Mustangs", "location": "SMU", "name": "Mustangs"}
CBU = {"abbr": "CBU", "display_name": "California Baptist Lancers",
       "location": "California Baptist", "name": "Lancers"}  # fmt: skip
LMU = {"abbr": "LMU", "display_name": "Loyola Marymount Lions",
       "location": "Loyola Marymount", "name": "Lions"}  # fmt: skip
START = datetime(2026, 11, 27, 0, tzinfo=UTC)


def _game(home, away, ref=None, gid="401918972"):
    return {"game_id": gid, "league": "ncaab", "start_time_utc": START, "home": home,
            "away": away, "ref_spread_home": ref}  # fmt: skip


def _by(lines):
    return {(q["market"], q["side"]): q for q in lines}


def _rows(p1):
    fx = [f for f in FIXTURES if f["participant1Name"] == p1]
    return oddspapi.parse_fixtures(fx, "circasports", INDEX)


def test_circa_handicap_is_the_books_home_line_when_p1_is_its_away():
    # Alabama is participant 1 but Circa's "Away" side (ML -1053); the +13.5 handicap is Kansas
    # State's (Circa's Home). Read as participant 1's line, Alabama came out +13.5 (the bug).
    by = {(r["market"], r["who"]): r for r in _rows("Alabama Crimson Tide")}
    assert by[("spread", "1")]["line"] == -13.5 and by[("spread", "2")]["line"] == 13.5
    assert by[("moneyline", "1")]["price"] == -1053
    ksu = {"abbr": "KSU", "display_name": "Kansas State Wildcats", "location": "Kansas State",
           "name": "Wildcats"}  # fmt: skip
    bama = {"abbr": "ALA", "display_name": "Alabama Crimson Tide", "location": "Alabama",
            "name": "Crimson Tide"}  # fmt: skip
    game = dict(_game(ksu, bama, ref=13.5, gid="401920539"), start_time_utc=START.replace(hour=2))
    problems: list[str] = []
    lines, unmatched = grab.to_lines(_rows("Alabama Crimson Tide"), [game], problems)
    by = _by(lines)
    assert unmatched == 0 and problems == []
    assert by[("spread", "away")]["line"] == -13.5 and by[("spread", "home")]["line"] == 13.5
    # The old reading would now be caught by the DraftKings check instead of stored.
    flipped = [dict(q, line=-q["line"]) if q["market"] == "spread" else q for q in lines]
    kept, bad = check_spreads(flipped, {"401920539": game})
    assert {q["market"] for q in kept} == {"moneyline", "total"} and "moneyline favors" in bad[0]
    # Stored files from the old parser: no DraftKings reference, the moneyline alone catches it.
    kept, bad = check_spreads(flipped, {})
    assert {q["market"] for q in kept} == {"moneyline", "total"} and len(bad) == 1


def test_neutral_site_grab_follows_espn_home_either_way():
    rows = _rows("LSU Tigers")
    # ESPN before tip: LSU home (= participant 1). LSU is the -7 favorite.
    lines, unmatched = grab.to_lines(rows, [_game(LSU, SMU, ref=-6.5)])
    by = _by(lines)
    assert unmatched == 0
    assert by[("spread", "home")]["line"] == -7 and by[("spread", "home")]["home"] == "LSU TIGERS"
    assert by[("spread", "away")]["line"] == 7
    assert by[("moneyline", "home")]["price"] == -310
    # ESPN after the swap: SMU home. Same book numbers, now on the away side.
    problems: list[str] = []
    lines, _ = grab.to_lines(rows, [_game(SMU, LSU, ref=6.5)], problems)
    by = _by(lines)
    assert by[("spread", "away")]["line"] == -7 and by[("spread", "away")]["away"] == "LSU TIGERS"
    assert by[("spread", "home")]["line"] == 7
    assert by[("moneyline", "away")]["price"] == -310
    assert problems == []


def test_grab_drops_a_spread_that_disagrees_with_draftkings():
    rows = _rows("LSU Tigers")
    # The game says SMU home but DraftKings has the home team -6.5: the names and the reference
    # disagree, so the feed's home spread (+7) looks flipped. Spread + moneyline go, totals stay.
    problems: list[str] = []
    lines, _ = grab.to_lines(rows, [_game(SMU, LSU, ref=-6.5)], problems)
    assert {q["market"] for q in lines} == {"total"}
    assert len(problems) == 1 and "flipped" in problems[0]


def test_reorient_stored_feed_lines_after_espn_swaps_home():
    rows = _rows("LSU Tigers")
    stored, _ = grab.to_lines(rows, [_game(LSU, SMU)])  # what the 14:04 grab wrote
    now = {"401918972": _game(SMU, LSU)}  # what the warehouse says after the final
    out, n = reorient(stored, now)
    by = _by(out)
    assert n == 6  # spread, moneyline and total rows each flip names; totals keep their side
    assert by[("spread", "away")]["line"] == -7 and by[("spread", "away")]["away"] == "LSU TIGERS"
    assert by[("spread", "home")]["home"] == "SMU MUSTANGS" and by[("spread", "home")]["line"] == 7
    assert by[("total", "over")]["line"] == 155
    assert reorient(out, now)[1] == 0  # idempotent


def test_reorient_stored_screenshot_lines():
    now = {"401917539": _game(CBU, LMU, gid="401917539")}
    out, n = reorient(WH["lines"], now)
    by = _by(out)
    assert n == 4
    # LMU -13.5 is still LMU -13.5, now on the away side.
    assert by[("spread", "away")]["line"] == -13.5
    assert by[("spread", "away")]["away"] == "LOYOLA MARYMOUNT"
    assert (
        by[("spread", "home")]["line"] == 13.5 and by[("spread", "home")]["home"] == "CAL BAPTIST"
    )


def test_screenshot_read_in_book_order_matches_espn_and_passes_the_check():
    # The board lists CAL BAPTIST first; the warehouse has Cal Baptist home.
    keys = ("league", "away", "home", "market", "side", "line", "price")
    text = "\n".join(json.dumps({k: q[k] for k in keys}) for q in WH["lines"])
    lines, problems = parse_output(text)
    cands = [_game(CBU, LMU, ref=13.5, gid="401917539")]
    matched = match_lines(lines, cands)
    kept, bad = check_spreads(matched, {"401917539": cands[0]})
    by = _by(kept)
    assert problems == [] and bad == []
    assert by[("spread", "away")]["line"] == -13.5 and by[("spread", "home")]["line"] == 13.5


def test_check_spreads_drops_unmirrored_pairs():
    lines = [
        {"game_id": "1", "market": "spread", "side": "home", "line": -3},
        {"game_id": "1", "market": "spread", "side": "away", "line": 2.5},
        {"game_id": "1", "market": "total", "side": "over", "line": 140},
    ]
    kept, bad = check_spreads(lines, {})
    assert [q["market"] for q in kept] == ["total"] and "mirror" in bad[0]


@pytest.mark.parametrize(
    ("home", "ref", "flipped"),
    [(-7, 6.5, True), (-1, 1.5, False), (-2, 1.5, False), (-3, 2.5, True), (-7, -6.5, False),
     (0, 4, False), (-3, None, False)],
)  # fmt: skip
def test_flipped_vs_ref(home, ref, flipped):
    assert flipped_vs_ref(home, ref) is flipped


def test_ref_home_spread_from_details():
    assert ref_home_spread("LSU -6.5", "SMU", "LSU") == 6.5
    assert ref_home_spread("M-OH -1.5", "M-OH", "BALL") == -1.5
    assert ref_home_spread("EVEN", "A", "B") is None
    assert ref_home_spread("XYZ -3", "A", "B") is None
    row = ("401918972", "ncaab", START, "SMU", "SMU Mustangs", "SMU", "Mustangs",
           "LSU", "LSU Tigers", "LSU", "Tigers", "LSU -6.5")  # fmt: skip
    assert candidates_from_rows([row])[0]["ref_spread_home"] == 6.5
    assert candidates_from_rows([row[:-1]])[0]["ref_spread_home"] is None


def test_reorient_payload_reads_the_warehouse(tmp_path):
    path = tmp_path / "w.duckdb"
    Store(path).close()
    con = duckdb.connect(str(path))
    con.execute("INSERT INTO teams (league, team_id, abbreviation, display_name, location, name, "
                "updated_at) VALUES ('ncaab', '1', 'CBU', 'California Baptist Lancers', "
                "'California Baptist', 'Lancers', now()), ('ncaab', '2', 'LMU', "
                "'Loyola Marymount Lions', 'Loyola Marymount', 'Lions', now())")  # fmt: skip
    con.execute("INSERT INTO games (game_id, league, season_year, season_type, start_time_utc, "
                "status, state, completed, home_team_id, away_team_id, updated_at) VALUES "
                "('401917539', 'ncaab', 2027, 2, now(), 'STATUS_FINAL', 'post', true, '1', '2', "
                "now())")  # fmt: skip
    con.close()
    assert set(game_teams(duckdb.connect(str(path), read_only=True), ["401917539"])) == {
        "401917539"
    }
    out = reorient_payload(WH, db_path=path, lock_wait=1)
    assert out["reoriented"] == 4 and _by(out["lines"])[("spread", "away")]["line"] == -13.5
    assert reorient_payload(WH, db_path=tmp_path / "missing.duckdb", lock_wait=0) is WH
    assert reorient_payload(None) is None
