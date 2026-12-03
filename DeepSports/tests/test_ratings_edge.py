import json
from pathlib import Path

import numpy as np
import pytest

from deepsports.analysis import et_v2_score as S
from deepsports.analysis import ratings_edge as RE

FIX = Path(__file__).parent / "fixtures" / "oddsapi_historical_ncaab_20250115T050000Z_trim.json"


def test_book_spreads_real_snapshot_pregame_only():
    resp = json.loads(FIX.read_text())
    rows = RE.book_spreads(resp)
    # the Nevada game tipped before the snapshot (in-play): dropped
    assert all(r["home_team"] != "Nevada Wolf Pack" for r in rows)
    lo = {r["book"]: r for r in rows if r["home_team"] == "Loyola (Chi) Ramblers"}
    assert lo["betonlineag"]["point"] == -5.5
    assert lo["betonlineag"]["home_price"] == -105 and lo["betonlineag"]["away_price"] == -115
    with_inplay = RE.book_spreads(resp, pregame_only=False)
    assert any(r["home_team"] == "Nevada Wolf Pack" for r in with_inplay)


def test_book_spreads_inconsistent_points_dropped():
    resp = {
        "timestamp": "2025-01-15T04:00:00Z",
        "data": [
            {
                "id": "e",
                "commence_time": "2025-01-16T00:00:00Z",
                "home_team": "A",
                "away_team": "B",
                "bookmakers": [
                    {
                        "key": "x",
                        "markets": [
                            {
                                "key": "spreads",
                                "outcomes": [
                                    {"name": "A", "price": -110, "point": -3.0},
                                    {"name": "B", "price": -110, "point": 2.5},
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }
    assert RE.book_spreads(resp)[0]["point"] is None


def test_espn_oriented_flips_when_swapped():
    row = {"point": -5.5, "home_price": -105, "away_price": -115}
    # vendor home -5.5 = ESPN home expected to win by 5.5 -> M = +5.5
    assert RE.espn_oriented(row, False) == (5.5, -105, -115)
    # vendor home is ESPN's away team: ESPN home is +5.5 -> M = -5.5, prices swap
    assert RE.espn_oriented(row, True) == (-5.5, -115, -105)


def test_implied_margin_symmetry_and_hca():
    a = {"adj_o": 115.0, "adj_d": 95.0, "adj_tempo": 70.0}
    b = {"adj_o": 100.0, "adj_d": 105.0, "adj_tempo": 66.0}
    m = RE.implied_margin0(a, b, 68.0, 105.0)
    assert m == pytest.approx(-RE.implied_margin0(b, a, 68.0, 105.0))
    assert m == pytest.approx(70 * 66 / 68 / 100 * (115 * 105 - 100 * 95) / 105)
    assert RE.fit_hca([(1.0, 4.0), (0.0, 2.0)]) == pytest.approx(2.5)
    assert RE.fit_hca([]) is None


def test_best_line_and_ties():
    q = {"a": (140.5, -110, -110), "b": (139.5, -115, -105), "c": (139.5, -105, -115)}
    assert RE.best_line(q, "over")[0] == "c"  # lowest point, better over price
    assert RE.best_line(q, "under")[0] == "a"


def _g(**kw):
    g = {
        "season": 2024,
        "day": "2023-12-10",
        "ds": 150.0,
        "mb": 150.0,
        "tvc": 150.0,
        "tm": 5.0,
        "tot": {},
        "spr": {},
        "opener": None,
    }
    g.update(kw)
    return g


def test_rules_totals():
    tot = {RE.E: {RE.WH: (145.0, -110, -110)}, RE.T: {RE.WH: (146.0, -108, -112)}}
    g = _g(tot=tot)
    assert RE.pick("R1", g) == {"side": "over", "line": 145.0, "price": -110, "book": RE.WH}
    assert RE.pick("C0@E", g)["side"] == "over"
    assert RE.pick("R6", g)["side"] == "over"  # December, edge 4.0 at T
    assert RE.pick("R6", _g(tot=tot, day="2024-01-10")) is None
    assert RE.pick("C0@T:novdec", _g(tot=tot, day="2024-01-10")) is None
    # R8: edge 4 >= 2 and the line moved 145 -> 146 toward the over
    assert RE.pick("R8", g)["price"] == -108
    assert RE.pick("R8", _g(tot={RE.T: tot[RE.T]})) is None  # no 15:00 quote
    # R7: Torvik over by 4, models under by >= 2
    assert RE.pick("R7", g) is None
    assert RE.pick("R7", _g(tot=tot, ds=143.0, mb=145.0))["side"] == "over"
    assert RE.pick("R7", _g(tot=tot, ds=143.0, mb=147.0)) is None
    # R3 opener at -110 (price None)
    assert RE.pick("R3", _g(opener=146.0)) == {
        "side": "over",
        "line": 146.0,
        "price": None,
        "book": None,
    }
    assert RE.pick("R1", _g(tot=tot, tvc=None)) is None


def test_rule_r2_shops_and_needs_three_books():
    q = {"a": (147.0, -110, -110), "b": (145.5, -110, -110), "c": (146.0, -110, -110)}
    g = _g(tot={RE.E: q}, tvc=149.5)
    assert RE.pick("R2", g) == {"side": "over", "line": 145.5, "price": -110, "book": "b"}
    assert RE.pick("R2", _g(tot={RE.E: {"a": q["a"], "b": q["b"]}}, tvc=149.5)) is None
    assert RE.pick("C0@shop", _g(tot={RE.E: q}, ds=150.0, mb=150.0))["book"] == "b"


def test_rules_spreads_and_grading_in_totals_form():
    # WH home -2.5 -> M = 2.5; Torvik home by 5.5: edge 3.0 -> home ("over")
    spr = {RE.T: {RE.WH: (2.5, -110, -110)}, RE.E: {RE.WH: (3.0, -105, -115)}}
    g = _g(spr=spr, tm=5.5)
    assert RE.pick("R4", g)["side"] == "over"
    assert RE.pick("R5", g) is None  # edge 2.5 at E
    assert RE.pick("HOME@E", g)["price"] == -105
    assert RE.pick("R4", _g(spr=spr, tm=-0.5))["side"] == "under"  # away +2.5 covers
    # home -2.5 wins by 3 -> covers; by 2 -> loses
    assert S.grade("over", 2.5, -110, 3)[1] == 1
    assert S.grade("over", 2.5, -110, 2)[1] == 0
    assert S.grade("under", 2.5, -110, 2)[1] == 1


def test_move_slope_and_direction():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 3, 400)
    y = 0.3 * x + rng.normal(0, 1, 400)
    days = [f"d{i % 40}" for i in range(400)]
    st = RE.move_slope(x, y, days, reps=500)
    assert st["b"] == pytest.approx(0.3, abs=0.05) and st["p"] < 0.01 and st["lo"] > 0
    n, share = RE.direction_share([5, -5, 1, 4], [1, 1, 1, 0], 4)
    assert n == 2 and share == 0.5
    assert RE.move_slope([1], [1], ["d"])["p"] == 1.0


def test_e_book_fallback_amendment_1():
    tot = {
        RE.E: {"draftkings": (145.0, -110, -110), "fanduel": (144.0, -110, -110)},
        RE.T: {RE.WH: (146.0, -110, -110), "fanduel": (146.0, -110, -110)},
    }
    assert RE.e_book(tot) == "draftkings"
    assert RE.e_book(tot, (RE.E, RE.T)) == "fanduel"  # DK has no 21:00 quote
    g = _g(tot=tot)
    assert RE.pick("R1", g)["book"] == "draftkings"
    # R8: FanDuel moved 144 -> 146 toward the over; bet at WH's 21:00 line
    assert RE.pick("R8", g) == {"side": "over", "line": 146.0, "price": -110, "book": RE.WH}
    assert RE.e_book({}) is None
