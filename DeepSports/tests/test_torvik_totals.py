from datetime import date

import numpy as np
import pytest

from deepsports.analysis import torvik_totals as TT


def _row(tid, d, o, dd, t, year=2024):
    return {"espn_team_id": tid, "year": year, "date": d, "adj_o": o, "adj_d": dd, "adj_tempo": t}


def test_implied_total_average_teams():
    avg = {"adj_o": 105.0, "adj_d": 105.0, "adj_tempo": 68.0}
    # two average teams: 68 possessions at 105 per 100 each
    assert TT.implied_total(avg, avg, 68.0, 105.0) == pytest.approx(2 * 68 * 1.05)


def test_index_lag_is_leak_free():
    rows = [
        _row("1", date(2024, 1, 1), 110, 100, 70),
        _row("1", date(2024, 1, 3), 120, 100, 70),
        _row("2", date(2024, 1, 1), 100, 110, 66),
        _row("2", date(2024, 1, 3), 100, 110, 66),
        _row(None, date(2024, 1, 1), 90, 90, 68),  # unmapped: counts toward averages only
    ]
    idx = TT.TorvikIndex(rows)
    # game on 01-04: lag 2 -> rows <= 01-02 -> the 01-01 rows, never the 01-03 ones
    d, r = idx.row("1", 2024, date(2024, 1, 4), 2)
    assert d == date(2024, 1, 1) and r["adj_o"] == 110
    d, r = idx.row("1", 2024, date(2024, 1, 4), 1)
    assert d == date(2024, 1, 3)
    assert idx.row("1", 2024, date(2024, 1, 2), 2) is None
    assert idx.row("1", 2023, date(2024, 1, 4), 2) is None  # other season
    o_avg, t_avg = idx.avg[(2024, date(2024, 1, 1))]
    assert o_avg == pytest.approx(100.0) and t_avg == pytest.approx(68.0)
    tv = idx.total("1", "2", 2024, date(2024, 1, 4))
    assert tv == pytest.approx(70 * 66 / 68 / 100 * (110 * 110 + 100 * 100) / 100)


def test_fit_bias_and_stack():
    assert TT.fit_bias([(140, 142), (150, 150)]) == pytest.approx(1.0)
    assert TT.fit_bias([]) is None
    rng = np.random.default_rng(0)
    rows = []
    for _ in range(500):
        line = 140 + rng.normal(0, 5)
        tv = line + rng.normal(0, 4)
        final = line + 0.3 * (tv - line) + rng.normal(0, 1)
        rows.append((tv, line, final))
    (b,) = TT.fit_stack(rows)
    assert b == pytest.approx(0.3, abs=0.05)
    assert TT.fit_stack([(1.0, 2.0, 3.0)]) is None
    # clipped to [0, 1]
    (b,) = TT.fit_stack([(t, line, line - 2 * (t - line)) for t, line, _ in rows])
    assert b == 0.0


def _g(ds, mb, tvc, line=140.0):
    return {"ds": ds, "mb": mb, "tvc": tvc, "lines": {"wh": (line, -110, -110)}}


def test_rules():
    assert TT.pick("T1", _g(None, None, 144.0), "wh") == "over"
    assert TT.pick("T1", _g(None, None, 136.0), "wh") == "under"
    assert TT.pick("T1", _g(None, None, 143.9), "wh") is None
    assert TT.pick("T1", _g(None, None, None), "wh") is None
    # T2: C0 over (avg 5) confirmed / rejected by Torvik
    assert TT.pick("T2", _g(145.0, 145.0, 140.5), "wh") == "over"
    assert TT.pick("T2", _g(145.0, 145.0, 140.0), "wh") is None
    assert TT.pick("T2", _g(145.0, 145.0, None), "wh") is None
    assert TT.pick("C0", _g(145.0, 145.0, None), "wh") == "over"
    # T3: mean of three edges >= 4, all > 0
    assert TT.pick("T3", _g(145.0, 146.0, 141.0), "wh") == "over"
    assert TT.pick("T3", _g(145.0, 145.0, 141.0), "wh") is None  # mean 3.67
    assert TT.pick("T3", _g(134.0, 134.0, 139.0), "wh") == "under"
    assert TT.pick("T3", _g(134.0, 134.0, 141.0), "wh") is None
    # T4 / T5 stacked
    fits = {"T4": (0.1, 0.1, 0.2), "T5": (0.25,)}
    assert TT.pick("T4", _g(150.0, 150.0, 144.0), "wh", fits) == "over"  # 1 + 1 + 0.8
    assert TT.pick("T4", _g(145.0, 145.0, 141.0), "wh", fits) is None  # 0.5 + 0.5 + 0.2
    assert TT.pick("T5", _g(None, None, 134.0), "wh", fits) == "under"  # 0.25 * 6
    assert TT.pick("T5", _g(None, None, 134.0), "wh", {"T5": None}) is None
    assert TT.pick("T1", _g(None, None, 150.0), "dk") is None  # no line at that book


def test_clustered_ols_recovers_coefficients():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 3, size=(2000, 2))
    y = x @ np.array([0.2, 0.5]) + rng.normal(0, 1, 2000)
    days = [str(i // 20) for i in range(2000)]
    b, lo, hi = TT.clustered_ols(x, y, days, reps=200)
    assert b == pytest.approx([0.2, 0.5], abs=0.05)
    assert (lo < b).all() and (b < hi).all()
