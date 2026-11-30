"""Parlay helper (watch-only note after the 21:00 lotto card): builder, render, split, CLI."""

import json
import sys
import types
from datetime import datetime

import duckdb
import pytest

from deepsports.moon import cli as moon_cli
from deepsports.moon import helper, lotto

DAY = "2026-12-05"


def game(gid, tip, elev, away="Away U", home="Home U", d1=(True, True), homes=(None, None)):
    return {
        "game_id": gid, "tip_utc": datetime.fromisoformat(tip), "away": away, "home": home,
        "away_d1": d1[0], "home_d1": d1[1], "venue": f"Arena {gid}", "elevation_m": elev,
        "away_home_elev_m": homes[0], "home_home_elev_m": homes[1],
    }  # fmt: skip


def line(gid, market, side, ln, price=-110, away="AWAY", home="HOME"):
    return {"game_id": gid, "league": "ncaab", "away": away, "home": home, "market": market,
            "side": side, "line": ln, "price": price}  # fmt: skip


def et_row(gid, edge, side="over", ln=140.0, tip="2026-12-05T19:00:00-08:00"):
    return {
        "rule_version": "et-v1", "game_date": DAY, "game_id": gid, "league": "ncaab",
        "away": f"A{gid}", "home": f"H{gid}", "tip_utc": tip, "market": "total", "side": side,
        "line": ln, "price": -110, "avg_edge": edge,
    }  # fmt: skip


# A night with altitude games (later tip first in the input: output is sorted by time).
GAMES = [
    game("3", "2026-12-05T19:00:00-08:00", 1624, "Colorado State Rams", "Colorado Buffaloes",
         homes=(1525, 1624)),
    game("1", "2026-12-05T11:15:00-08:00", 1511, "New Mexico State Aggies", "New Mexico Lobos"),
    game("2", "2026-12-05T12:00:00-08:00", 1299, "Washington Huskies", "Utah Utes"),
    game("4", "2026-12-05T16:00:00-08:00", 300),  # sea level
    game("5", "2026-12-05T16:00:00-08:00", 2184, d1=(False, True)),  # non-D1 visitor
    game("6", "2026-12-05T16:00:00-08:00", None),  # venue not geocoded
]  # fmt: skip


def test_altitude_sorted_by_tip_d1_only_with_marks_and_wh_total():
    lines = {"lines": [line("2", "total", "over", 141.5, -112), line("2", "total", "under", 141.5)]}
    names = {"2": ("WASHINGTON", "UTAH")}
    h = helper.build(DAY, GAMES, lines=lines, names=names)
    alt = h["altitude"]
    assert [a["game_id"] for a in alt] == ["1", "2", "3"]
    a1, a2, a3 = alt
    assert a1["high"] and not a1["both_altitude"] and a1["total"] is None
    assert a2["teams"] == ("WASHINGTON", "UTAH") and a2["total"] == 141.5 and not a2["high"]
    assert a3["high"] and a3["both_altitude"]
    text = helper.render(h)
    assert "WASHINGTON @ UTAH (12pm PT): WH O141.5 -112; 1,299 m" in text
    assert "New Mexico State Aggies @ New Mexico Lobos (11:15am PT): no WH total yet" in text
    assert "1,624 m, 1,500 m+, both teams altitude" in text
    assert "solid in history, forward test F1" in text


def test_missing_lines_and_missing_luck_module_omit_items_2_and_3():
    h = helper.build(DAY, GAMES, lines=None, et_legs=lotto.legs_for([et_row("4", 5.0)], DAY))
    assert h["luck"] is None and h["padding"] is None
    text = helper.render(h)
    assert "Shooting-luck" not in text and "padding" not in text
    assert "2. Rules of thumb" in text  # numbering stays sequential
    assert "Watch-only" in text and "$" not in text  # no stakes


def test_no_altitude_games_says_none():
    text = helper.render(helper.build(DAY, [GAMES[3]]))
    assert "1. Altitude overs" in text and "- none" in text


def test_luck_flags_only_disagreeing_legs_and_counts_unknown():
    legs = lotto.legs_for(
        [et_row("1", 6.0, tip="2026-12-05T11:15:00-08:00"), et_row("2", 9.0, "under"),
         et_row("3", 4.0)], DAY,
    )  # fmt: skip
    luck = {"1": (7.25, True), "2": (1.0, False)}  # game 3 unknown
    h = helper.build(DAY, GAMES, names={"1": ("NM STATE", "NEW MEXICO")}, et_legs=legs, luck=luck)
    assert h["luck"]["checked"] == 2 and h["luck"]["unknown"] == 1
    (d,) = h["luck"]["disagree"]
    assert d["game_id"] == "1" and d["rank"] == 2  # rank = the lotto card's rank
    text = helper.render(h)
    assert ("leg 2: NM STATE @ NEW MEXICO (11:15am PT) Over 140, luck +7.2: consider leaving out "
            "of parlays") in text  # fmt: skip
    assert "lead, forward test F4" in text and "luck unknown for 1 leg(s)" in text


def test_padding_only_ncaab_ml_at_minus_1000_or_shorter():
    lines = {"lines": [
        line("4", "moneyline", "home", None, -1500, "SMALL", "BIG"),
        line("4", "moneyline", "away", None, 900, "SMALL", "BIG"),
        line("2", "moneyline", "away", None, -999),
        line("1", "moneyline", "home", None, -1000) | {"league": "nba"},
    ]}  # fmt: skip
    h = helper.build(DAY, GAMES, lines=lines, names=helper.names_map(lines))
    assert [(p["team"], p["price"]) for p in h["padding"]] == [("BIG", -1500)]
    text = helper.render(h)
    assert "~-1% per leg, lowers house edge, not an edge" in text
    assert "- BIG ML -1500: SMALL @ BIG (4pm PT)" in text


def test_padding_empty_when_lines_have_ml_but_none_short_enough():
    lines = {"lines": [line("2", "moneyline", "home", None, -400)]}
    assert "- none at WH tomorrow" in helper.render(helper.build(DAY, GAMES, lines=lines))


def test_names_map_screenshots_win_over_feed():
    shots = {"lines": [line("1", "total", "over", 140, away="NMSU", home="UNM")]}
    feed = {"lines": [line("1", "total", "over", 140, away="NEW MEXICO ST", home="NEW MEXICO"),
                      line("2", "spread", "home", -3, away="WASH", home="UTAH")]}  # fmt: skip
    assert helper.names_map(shots, None, feed) == {"1": ("NMSU", "UNM"), "2": ("WASH", "UTAH")}


def test_split_keeps_parts_under_the_limit_at_line_breaks():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(100))
    parts = helper.split(text, 500)
    assert len(parts) > 1 and all(len(p) <= 500 for p in parts)
    assert "\n".join(parts) == text
    assert helper.split("short") == ["short"]
    assert helper.split("y" * 1200, 500) == ["y" * 500, "y" * 500, "y" * 200]


# ---------- CLI against a tiny warehouse and fake files ----------


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = tmp_path / "w.duckdb"
    con = duckdb.connect(str(db))
    con.execute("CREATE TABLE teams (league VARCHAR, team_id VARCHAR, display_name VARCHAR,"
                " listed BOOLEAN)")  # fmt: skip
    con.execute("CREATE TABLE venues (venue_id VARCHAR, name VARCHAR, elevation_m INTEGER)")
    con.execute(
        "CREATE TABLE games (game_id VARCHAR, league VARCHAR, season_year INTEGER,"
        " season_type INTEGER, start_time_utc TIMESTAMPTZ, state VARCHAR, home_team_id VARCHAR,"
        " away_team_id VARCHAR, venue_id VARCHAR, neutral_site BOOLEAN)"
    )
    con.execute("CREATE TABLE team_home_venues (league VARCHAR, team_id VARCHAR,"
                " season_year INTEGER, venue_id VARCHAR)")  # fmt: skip
    con.execute("INSERT INTO teams VALUES ('ncaab','a','Wyoming Cowboys',true),"
                "('ncaab','b','San Diego Toreros',true),"
                "('ncaab','c','Sea Level St',true)")  # fmt: skip
    con.execute("INSERT INTO venues VALUES ('v1','Arena-Auditorium',2184),('v2','Beach Gym',5)")
    con.execute(
        "INSERT INTO games VALUES"
        " ('g1','ncaab',2027,2,'2026-12-05 21:00:00+00','pre','a','b','v1',false),"
        " ('g2','ncaab',2027,2,'2026-12-06 01:00:00+00','pre','c','b','v2',false),"
        " ('g3','nba',2027,2,'2026-12-05 21:00:00+00','pre','a','b','v1',false)"
    )
    con.execute("INSERT INTO team_home_venues VALUES ('ncaab','a',2027,'v1'),"
                "('ncaab','b',2026,'v2')")  # fmt: skip
    con.close()
    monkeypatch.setattr(moon_cli.config, "DB_PATH", db)
    et = tmp_path / "bets.jsonl"
    et.write_text(json.dumps(et_row("g2", 5.0) | {"side": "under"}) + "\n")
    import deepsports.books.grab as grab
    import deepsports.circa as circa

    monkeypatch.setattr(circa, "load_lines", lambda day, book, early: {"lines": [
        line("g1", "total", "over", 133.5, away="SAN DIEGO", home="WYOMING")]})  # fmt: skip
    monkeypatch.setattr(grab, "load_early", lambda book, day: None)
    monkeypatch.delitem(sys.modules, "deepsports.analysis.shooting_luck", raising=False)
    return et


def test_cli_dry_run_without_luck_module(env, capsys, monkeypatch):
    monkeypatch.setattr(moon_cli, "_luck_module", lambda: None)
    assert moon_cli.main(["helper", "--date", DAY, "--et-bets", str(env)]) == 0
    out = capsys.readouterr().out
    assert "SAN DIEGO @ WYOMING (1pm PT): WH O133.5 -110; 2,184 m, 1,500 m+" in out
    assert "both teams" not in out  # San Diego's home is at sea level
    assert "Shooting-luck" not in out and "padding" not in out


def test_cli_with_fake_luck_module_and_discord_parts(env, capsys, monkeypatch):
    fake = types.ModuleType("deepsports.analysis.shooting_luck")
    fake.game_total_luck = lambda con, gid: -6.0
    fake.luck_disagrees = lambda side, luck: side == "under" and luck <= -4.2
    monkeypatch.setitem(sys.modules, "deepsports.analysis.shooting_luck", fake)
    assert moon_cli.main(["helper", "--date", DAY, "--et-bets", str(env),
                          "--format", "discord"]) == 0  # fmt: skip
    out = capsys.readouterr().out
    assert out.startswith("🧩 Parlay helper Sat Dec 5")
    assert "leg 1: San Diego Toreros @ Sea Level St (5pm PT) Under 140, luck -6.0" in out
    assert all(len(p) <= helper.DISCORD_LIMIT for p in out.split(helper.SPLIT))


def test_cli_no_games_and_busy_warehouse(env, capsys, monkeypatch):
    assert moon_cli.main(["helper", "--date", "2026-12-20", "--et-bets", str(env)]) == 0
    assert "no college games tomorrow; nothing sent" in capsys.readouterr().out

    def busy(*a, **k):
        raise duckdb.IOException("Could not set lock on file: Conflicting lock is held")

    import deepsports.store as store

    monkeypatch.setattr(store, "Store", busy)
    assert moon_cli.main(["helper", "--date", DAY, "--et-bets", str(env)]) == moon_cli.BUSY_EXIT
    assert "warehouse busy" in capsys.readouterr().out


def test_luck_module_import_error_is_none(monkeypatch):
    monkeypatch.setitem(sys.modules, "deepsports.analysis.shooting_luck", None)  # ImportError
    assert moon_cli._luck_module() is None
