"""`ncaab-v1.1luck`: the hidden shooting-luck shadow of ncaab-v1 (docs/results/
2026-11-30-ncaab-luck-shadow-backtest.md). Same rows, gate, win and margin as ncaab-v1; the total
model adds `luck_tot`. ncaab-v1's own output must not change."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime

import pytest
from test_ncaab import live_store

from deepsports import config
from deepsports.analysis import ncaab
from deepsports.store import Store


def with_box(s: Store) -> Store:
    """Random 3P / FT box rows for every completed college game (seeded)."""
    rnd = random.Random(3)
    now = datetime.now(UTC)
    rows = s.con.execute(
        "SELECT game_id, home_team_id, away_team_id FROM games"
        " WHERE league = 'ncaab' AND completed ORDER BY game_id"
    ).fetchall()
    for gid, h, a in rows:
        for t in (h, a):
            f3a, fta = rnd.randint(14, 30), rnd.randint(10, 28)
            s.con.execute(
                "INSERT INTO team_game_stats (game_id, team_id, fg3m, fg3a, ftm, fta, updated_at,"
                " league) VALUES (?, ?, ?, ?, ?, ?, ?, 'ncaab')",
                [gid, t, rnd.randint(3, f3a), f3a, rnd.randint(4, fta), fta, now],
            )
    return s


def test_luck_config_is_frozen_and_points_at_v1():
    cfg = ncaab.load_luck_config()
    assert cfg["model_version"] == ncaab.LUCK_VERSION == "ncaab-v1.1luck"
    assert cfg["total_extra_features"] == ["luck_tot"]
    assert cfg["base_config"] == "models/ncaab_v1/config.json"
    assert ncaab.LUCK_VERSION in config.HIDDEN_MODEL_VERSIONS
    assert ncaab.LUCK_VERSION in config.CALENDAR_EXCLUDED_VERSIONS
    assert ncaab.LUCK_VERSION not in ncaab.VERSIONS  # `--model-version all` is unchanged
    assert ncaab.LUCK_VERSION in ncaab.ACCEPTED_VERSIONS
    assert ncaab.VERSION_MIN_GAMES[ncaab.LUCK_VERSION] == ncaab.MIN_GAMES_TO_PREDICT


def test_luck_config_refuses_a_changed_v1_config(tmp_path):
    base = tmp_path / "v1.json"
    base.write_bytes(ncaab.CONFIG_PATH.read_bytes() + b" ")
    with pytest.raises(ValueError, match="changed"):
        ncaab.load_luck_config(base_path=base)
    bad = tmp_path / "luck.json"
    cfg = json.loads(ncaab.LUCK_CONFIG_PATH.read_text())
    bad.write_text(json.dumps(cfg | {"total_extra_features": ["venue_elev_km"]}))
    with pytest.raises(ValueError, match="bad"):
        ncaab.load_luck_config(path=bad)


def test_luck_matches_v1_except_the_total():
    s = with_box(live_store(datetime.now(UTC)))
    alone = ncaab.predict_upcoming_versions(s.con, [ncaab.MODEL_VERSION])
    both = ncaab.predict_upcoming_versions(s.con, [ncaab.MODEL_VERSION, ncaab.LUCK_VERSION])
    s.close()
    strip = lambda rows: [{k: v for k, v in r.items() if k != "created_at"} for r in rows]  # noqa: E731
    assert strip(alone[ncaab.MODEL_VERSION]) == strip(both[ncaab.MODEL_VERSION])
    v1 = {r["game_id"]: r for r in both[ncaab.MODEL_VERSION]}
    lk = {r["game_id"]: r for r in both[ncaab.LUCK_VERSION]}
    assert v1.keys() == lk.keys()
    predicted = 0
    for gid, a in lk.items():
        b = v1[gid]
        assert a["model_version"] == "ncaab-v1.1luck" and a["skip_reason"] == b["skip_reason"]
        if b["skip_reason"] is not None:
            assert a["pred_total"] is None
            continue
        predicted += 1
        assert a["p_home_win"] == b["p_home_win"]
        assert a["pred_home_margin"] == b["pred_home_margin"]
        assert a["pred_total"] != b["pred_total"] and 100 < a["pred_total"] < 180
        assert "luck_tot" in json.loads(a["features_json"])
        assert "luck_tot" not in json.loads(b["features_json"])
    assert predicted >= 1


def test_cli_predict_luck_is_hidden(tmp_path, monkeypatch, capsys):
    from deepsports import cli
    from deepsports.api.warehouse import pre_tip_predictions

    path = tmp_path / "w.duckdb"
    with_box(live_store(datetime.now(UTC), path)).close()
    monkeypatch.setattr(cli.config, "require_data_dir", lambda: None)
    monkeypatch.setattr(cli, "Store", lambda read_only=False: Store(path, read_only))
    monkeypatch.setattr(cli, "load_calendar_config", lambda: {"ncaab": {"teams": ["C5"]}})

    assert cli.main(["predict", "--league", "ncaab"]) == 0
    capsys.readouterr()
    assert cli.main(["predict", "--league", "ncaab", "--model-version", "ncaab-v1.1luck"]) == 0
    out = capsys.readouterr().out
    assert "model_version=ncaab-v1.1luck predictions=1 skipped_started=1" in out
    assert cli.main(["upcoming", "--league", "ncaab", "--json", "--days", "3"]) == 0
    games = {g["game_id"]: g for g in json.loads(capsys.readouterr().out)}
    assert games["u-ok"]["prediction"]["model_version"] == "ncaab-v1"  # calendar keeps v1
    s = Store(path, read_only=True)
    n = dict(s.con.execute("SELECT model_version, count(*) FROM predictions GROUP BY 1").fetchall())
    shown = pre_tip_predictions(s.con, ["u-ok"], prefer_versions=["ncaab-v1.1luck"])
    s.close()
    assert n == {"ncaab-v1": 1, "ncaab-v1.1luck": 1}
    assert shown["u-ok"]["model_version"] == "ncaab-v1"  # cards never pick the hidden shadow
