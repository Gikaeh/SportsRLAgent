"""College 1H-total check helpers (`analysis/h1_lines.py`) and the historical event-odds pull
(`odds-api-history event-pull`) against a mocked API. The fixture is a real 2025-03-02 historical
event-odds response for `totals_h1`, trimmed to 3 books."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from deepsports import config, oddsapi_cli
from deepsports.analysis import h1_lines as hl
from deepsports.http import PoliteClient
from deepsports.sources import oddsapi_history as oah

FIX = Path(__file__).parent / "fixtures" / "oddsapi_historical_event_ncaab_totals_h1_20250302.json"
KEY = "k3y-0123456789abcdef"


def test_h1_totals_real_response():
    d = json.loads(FIX.read_text())
    lines = hl.h1_totals(d)
    assert set(lines) == {"williamhill_us", "draftkings", "fanduel"}
    assert lines["williamhill_us"]["point"] == 64.0
    assert lines["williamhill_us"]["over_price"] == -115
    assert lines["draftkings"]["under_price"] == -120
    assert hl.consensus(lines) == 64.0
    assert hl.h1_totals(d, market="totals") == {}


def test_h1_totals_skips_mismatched_points():
    d = {
        "data": {
            "bookmakers": [
                {
                    "key": "x",
                    "markets": [
                        {
                            "key": "totals_h1",
                            "outcomes": [
                                {"name": "Over", "point": 60.5, "price": -110},
                                {"name": "Under", "point": 61.5, "price": -110},
                            ],
                        }
                    ],
                }
            ]
        }
    }
    assert hl.h1_totals(d) == {}


def test_stratum_and_sample_order():
    assert hl.stratum(-3.5) == "close"
    assert hl.stratum(4.0) is None
    assert hl.stratum(-15) == "big"
    assert hl.stratum(None) is None
    ids = {"close": ["c3", "c1", "c2"], "big": ["b1", "b2"]}
    a = hl.sample_order(ids)
    assert a == hl.sample_order({"big": ["b2", "b1"], "close": ["c1", "c2", "c3"]})
    assert sorted(a) == ["b1", "b2", "c1", "c2", "c3"]
    assert a[0].startswith("b") and a[1].startswith("c") and a[-1].startswith("c")


def test_grade_and_summary():
    assert hl.grade(66, 64.0, "over", -115) == pytest.approx(100 / 115)
    assert hl.grade(66, 64.0, "under", -115) == -1.0
    assert hl.grade(64, 64.0, "over", -110) == 0.0
    assert hl.grade(60, 64.5, "under", 120) == pytest.approx(1.2)
    s = hl.bet_summary([1.0, -1.0, 0.0, None, 1.0])
    assert (s["n"], s["wins"], s["losses"], s["pushes"]) == (4, 2, 1, 1)
    assert s["win_pct"] == pytest.approx(2 / 3)
    assert s["roi"] == pytest.approx(0.25)


def test_stats():
    d = hl.diff_ci([1.0, 2.0, 3.0], [0.0, 1.0, 2.0])
    assert d["diff"] == pytest.approx(1.0)
    assert d["lo"] < 1.0 < d["hi"]
    s = hl.ols_slope([0, 1, 2, 3], [1, 3, 5, 7])
    assert s["slope"] == pytest.approx(2.0)
    assert s["se"] == pytest.approx(0.0)


def test_event_pull_caches_ledgers_and_hides_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    monkeypatch.setenv("ODDS_API_KEY", KEY)
    body = json.loads(FIX.read_text())
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.path)
        hdr = {"x-requests-remaining": "5000", "x-requests-used": "10", "x-requests-last": "0"}
        if req.url.path.endswith("/sports"):
            return httpx.Response(200, json=[], headers=hdr)
        if "missing" in req.url.path:
            return httpx.Response(404, json={"message": f"not found {KEY}"}, headers=hdr)
        assert req.url.params["markets"] == "totals_h1"
        assert req.url.params["date"] == "2025-03-02T02:00:00Z"
        hdr["x-requests-last"] = "10"
        return httpx.Response(200, json=body, headers=hdr)

    def client() -> PoliteClient:
        return PoliteClient(
            raw_dir=Path("/nonexistent"),
            min_interval=0,
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            sleep=lambda s: None,
        )

    monkeypatch.setattr(oddsapi_cli, "PoliteClient", client)
    man = tmp_path / "m.csv"
    man.write_text(
        "game_id,event_id,request_ts\n"
        "1,6759b2bd86409429e5c8771cb8304b03,2025-03-02T02:00:00Z\n"
        "2,missing,2025-03-02T02:00:00Z\n"
    )
    argv = ["event-pull", "--manifest", str(man), "--max-credits", "100", "--reserve", "0"]
    assert oddsapi_cli.main(argv) == 0
    out = capsys.readouterr().out
    assert KEY not in out and "books=3" in out and "404, skipped" in out
    p = oah.event_cache_path(
        "basketball_ncaab",
        "6759b2bd86409429e5c8771cb8304b03",
        ["totals_h1"],
        ["us"],
        datetime(2025, 3, 2, 2, tzinfo=UTC),
        bookmakers=list(oah.LIVE_BOOKMAKERS),
    )
    assert oah.read_cached(p)["data"]["id"] == "6759b2bd86409429e5c8771cb8304b03"
    ledger = oah.read_ledger(subdir=oah.EVENT_SUBDIR)
    assert [e.get("error") for e in ledger] == [None, 404]
    assert ledger[0]["books"] == ["draftkings", "fanduel", "williamhill_us"]
    # second run: the cached event is skipped (the 404 one is retried, still free)
    n = len(seen)
    assert oddsapi_cli.main(argv) == 0
    assert all("6759b2bd" not in s for s in seen[n:])
