"""Bulk shooting-luck features (the `ncaab-v1.1luck` inputs) equal the per-game F4 function."""

from __future__ import annotations

import math

import pytest
from test_shooting_luck import build_fixture

from deepsports.analysis import luck_features as lf
from deepsports.analysis import shooting_luck as sl


@pytest.mark.parametrize("league", ["ncaab", "nba"])
def test_bulk_matches_game_total_luck(league):
    store = build_fixture(league)
    try:
        feats = lf.load_luck_features(store.con, league)
        ids = [r[0] for r in store.con.execute("SELECT game_id FROM games").fetchall()]
        valued = 0
        for gid in ids:
            want = sl.game_total_luck(store.con, gid)
            got = feats.get(gid)
            if want is None:
                assert got is None, gid
                continue
            valued += 1
            assert got["luck_tot"] == pytest.approx(want, abs=1e-9), gid
            assert got["luck_3p"] + got["luck_ft"] == pytest.approx(got["luck_tot"], abs=1e-9)
        assert valued > 100
        # the unfinished game gets a value from earlier games only
        last = store.con.execute("SELECT game_id FROM games WHERE NOT completed").fetchone()[0]
        assert last in feats
    finally:
        store.close()


def test_bulk_ignores_the_games_own_box_and_later_games():
    store = build_fixture()
    try:
        con = store.con
        gid = con.execute(
            "SELECT game_id FROM games WHERE season_year = 2027 AND completed"
            " ORDER BY start_time_utc DESC LIMIT 1"
        ).fetchone()[0]
        before = lf.load_luck_features(con)[gid]["luck_tot"]
        con.execute("UPDATE team_game_stats SET fg3m = 0, ftm = 0 WHERE game_id = ?", [gid])
        assert lf.load_luck_features(con)[gid]["luck_tot"] == pytest.approx(before, abs=1e-12)
    finally:
        store.close()


def test_luck_parts_split_shoot_luck_tot():
    g = {"f3m": 8, "f3a": 22, "o3m": 6, "o3a": 20, "ftm": 14, "fta": 20, "oftm": 10, "ofta": 15}
    games = [dict(g, f3m=g["f3m"] + i % 3) for i in range(7)]
    prev = {"f3": 0.34, "o3": 0.33, "ft": 0.7, "oft": 0.72}
    parts = lf.luck_parts(games, prev)
    assert parts["tot"] == pytest.approx(sl.shoot_luck_tot(games, prev), abs=1e-12)
    assert parts["p3"] + parts["ft"] == pytest.approx(parts["tot"], abs=1e-12)
    assert lf.luck_parts(games[:4], prev) is None


def test_attach_luck_copies_rows():
    rows = [{"game_id": "g", "features": {"a": 1.0}}, {"game_id": "x", "features": {"a": 2.0}}]
    out = lf.attach_luck(rows, {"g": {"luck_tot": 3.5, "luck_3p": 2.0}}, ["luck_tot"])
    assert rows[0]["features"] == {"a": 1.0}
    assert out[0]["features"] == {"a": 1.0, "luck_tot": 3.5}
    assert math.isnan(out[1]["features"]["luck_tot"])
