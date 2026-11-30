import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from deepsports.analysis import leg_meta as M


def test_prices_and_novig():
    assert M.decimal(-110) == pytest.approx(1 + 100 / 110)
    assert M.decimal(150) == pytest.approx(2.5)
    assert M.decimal(None) == pytest.approx(M.decimal(-110))
    assert M.novig(-110, -110) == pytest.approx(0.5)
    assert M.novig(-200, 170) > 0.6


def test_grade():
    assert M.grade(3) == 1.0 and M.grade(-0.5) == 0.0
    assert math.isnan(M.grade(0)) and math.isnan(M.grade(None))


def test_team_to_date_is_strictly_before_cutoff():
    t0 = datetime(2025, 1, 1, tzinfo=UTC)
    td = M.TeamToDate(("pf", "over"))
    td.add("A", 2025, t0, {"pf": 70, "over": 1})
    td.add("A", 2025, t0 + timedelta(days=2), {"pf": 90, "over": None})
    n, m = td.query("A", 2025, t0)  # known exactly at t0: not yet before the cutoff
    assert n == 0 and math.isnan(m["pf"])
    n, m = td.query("A", 2025, t0 + timedelta(days=3))
    assert n == 2 and m["pf"] == 80 and m["over"] == 1  # missing values skipped
    assert td.query("A", 2024, t0 + timedelta(days=3))[0] == 0


def test_pick_side_and_profit():
    p = np.array([0.60, 0.40, 0.51])
    pa = np.array([-110.0, -110.0, -110.0])
    side, edge = M.pick_side(p, pa, pa, 0.03)
    assert side.tolist() == [1, -1, 0]
    assert edge[0] == pytest.approx(0.60 - 110 / 210)
    y = np.array([1.0, 1.0, np.nan])
    won = M.side_result(y, side)
    assert won[0] == 1 and won[1] == 0
    prof = M.leg_profit(np.array([1.0, 0.0, np.nan]), pa)
    assert prof.tolist() == pytest.approx([100 / 110, -1, 0])


def test_choose_margin_none_when_nothing_profits():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.4, 0.6, 2000)
    y = (rng.uniform(size=2000) < 0.5).astype(float)
    pr = np.full(2000, -110.0)
    mg, table = M.choose_margin(p, y, pr, pr, [0.0, 0.05], min_bets=100)
    assert set(table) == {0.0, 0.05}
    assert mg is None or table[mg]["roi"] > 0


def test_inner_oos_uses_only_earlier_seasons():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(600, 2))
    season = np.repeat([1, 2, 3], 200)
    y = (X[:, 0] + rng.normal(size=600) > 0).astype(float)
    oos = M.inner_oos(M.Config("lr", "lr", (("C", 1.0),)), X, y, season, [1, 2, 3])
    assert np.isnan(oos[season == 1]).all() and not np.isnan(oos[season > 1]).any()


def test_clip_limits_extrapolation_and_drops_empty_columns():
    X = np.column_stack([np.arange(100.0), np.full(100, np.nan)])
    c = M.Clip().fit(X)
    out = c.transform(np.array([[1e6, 5.0]]))
    assert out.shape == (1, 1) and out[0, 0] <= 99


def test_scores_and_ci():
    y = np.array([1.0, 0.0, np.nan])
    p = np.array([0.5, 0.5, 0.9])
    assert M.log_loss(y, p) == pytest.approx(math.log(2))
    assert M.brier(y, p) == pytest.approx(0.25)
    est, lo, hi = M.clustered_ci(np.array([1.0, 1.0, 1.0]), ["a", "b", "c"], n_boot=50)
    assert est == lo == hi == 1.0


def test_topk_and_ticket():
    legs = [
        {"night": "d1", "game": "g1", "p": 0.6, "won": 1.0, "price": -110, "p_mkt": 0.5},
        {"night": "d1", "game": "g1", "p": 0.59, "won": 0.0, "price": -110, "p_mkt": 0.5},
        {"night": "d1", "game": "g2", "p": 0.55, "won": math.nan, "price": -110, "p_mkt": 0.5},
        {"night": "d2", "game": "g3", "p": 0.7, "won": 1.0, "price": -110, "p_mkt": 0.5},
    ]
    top = M.nightly_topk(legs, 2)
    assert list(top) == ["d1"] and [x["game"] for x in top["d1"]] == ["g1", "g2"]
    t = M.ticket(top["d1"])
    assert t["hit"] == 1.0 and t["legs"] == 1 and t["payout"] == pytest.approx(M.decimal(-110))
