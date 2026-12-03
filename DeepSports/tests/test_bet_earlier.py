"""Bet-earlier test of et-v1 (docs/results/2026-12-02-bet-earlier-preregistration.md): slot
fallbacks, pairing, leak guard, qualification at T, grading (g, d, missing price), the write-once
T log, counts-only status and the verdict gate. Synthetic captures and freezes only."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from deepsports.analysis import bet_earlier as be
from deepsports.analysis import bet_earlier_cli as cli
from deepsports.analysis import momentum_forward as mf
from deepsports.analysis.early_totals_cli import read_jsonl
from deepsports.store import Store

D = date(2026, 12, 3)  # night D-1 = Dec 2 (PST, UTC-8)
NIGHT = D - timedelta(days=1)
TIP = mf.at_pt(D, time(16, 0))  # 19:00 ET on D
HOME = {"abbr": "X", "display_name": "Home U", "location": "Home", "name": "U"}
AWAY = {"abbr": "Y", "display_name": "Away St", "location": "Away", "name": "St"}


def at(hh: int, mm: int = 0, sec: int = 5, day: date = NIGHT) -> datetime:
    return mf.at_pt(day, time(hh, mm)) + timedelta(seconds=sec)


def iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def cap(t: datetime, data=None, file=None) -> dict:
    return {"ts": t, "slot": None, "scope": None, "data": data or [], "file": file}


def event(eid, commence, books, home="Home U", away="Away St"):
    """books: {key: (point, over_price, under_price, last_update)}."""
    bms = []
    for key, (pt, op, up, upd) in books.items():
        outs = [{"name": "Over", "point": pt, "price": op}, {"name": "Under", "point": pt}]
        if up is not None:
            outs[1]["price"] = up
        bms.append(
            {
                "key": key,
                "last_update": iso(upd),
                "markets": [{"key": "totals", "last_update": iso(upd), "outcomes": outs}],
            }
        )
    return {
        "id": eid,
        "commence_time": iso(commence),
        "home_team": home,
        "away_team": away,
        "bookmakers": bms,
    }


def wh_cap(t: datetime, point: float, op=-110, up=-110, gid_tip=TIP) -> dict:
    return cap(
        t, [event("e1", gid_tip, {"williamhill_us": (point, op, up, t - timedelta(minutes=3))})]
    )


def game(gid="g1", tip=TIP, **kw) -> dict:
    return {
        "game_id": gid,
        "tip": tip,
        "start_time_utc": tip,
        "home": HOME,
        "away": AWAY,
        "d1": True,
        "status": "STATUS_SCHEDULED",
    } | kw


def src(ds_total=160.0, mb_total=158.0, made=None, mb_made=None, name="1830") -> dict:
    made = made or at(14, 1)
    mb_made = mb_made or made
    return {
        "name": name,
        "ds": {
            "g1": [{"model_version": "ncaab-v1", "pred_total": ds_total, "created_at": iso(made)}]
        },
        "mb": [
            {
                "created_at": iso(mb_made),
                "ncaab": {"games": [{"game_id": "g1", "model": {"total": mb_total}}]},
            }
        ],
    }


# ---------------------------------------------------------------- slots


def test_t_slot_1800_then_1730_flagged():
    c18, c1730 = cap(at(18)), cap(at(17, 30))
    assert be.t_capture([c1730, c18], D) == (c18, "1800", False)
    assert be.t_capture([c1730], D) == (c1730, "1730", True)
    assert be.t_capture([cap(at(18, 0, sec=11 * 60))], D) is None  # 18:11: outside the window
    assert be.t_capture([cap(at(18, 30))], D) is None  # night out


def test_l21_slot_2100_then_2130_then_2030():
    c21, c2130, c2030 = cap(at(21)), cap(at(21, 30)), cap(at(20, 30))
    assert be.l21_capture([c2030, c2130, c21], D) == (c21, "2100", False)
    assert be.l21_capture([c2030, c2130], D) == (c2130, "2130", True)
    assert be.l21_capture([c2030], D) == (c2030, "2030", True)
    assert be.l21_capture([cap(at(20))], D) is None


def test_eligibility_tip_cutoff_d1_status():
    assert be.eligible(game(), D)
    cutoff = mf.at_pt(NIGHT, time(22, 0))
    assert be.tip_cutoff(D) == cutoff
    assert not be.eligible(game(tip=mf.at_pt(D, time(0, 0)) - timedelta(hours=3)), D)  # Dec 2 ET
    assert not be.eligible(game(d1=False), D)
    assert not be.eligible(game(status="STATUS_POSTPONED"), D)
    assert not be.eligible(game(tip=TIP + timedelta(days=1)), D)


# ---------------------------------------------------------------- one night


def _night(t_line, l21_line, sources, p_t=(-110, -110), p21=(-110, -110), l21=True):
    t = at(18)
    tq = {"g1": {"williamhill_us": (t_line, *p_t)}} if t_line is not None else {}
    q21 = {"g1": {"williamhill_us": (l21_line, *p21)}} if l21_line is not None else {}
    l21c = (cap(at(21)), "2100", False) if l21 else None
    return be.evaluate_night(
        D, cap(t), "1800", False, tq, [game()], sources, l21c, q21 if l21 else None
    )


def test_pairing_and_qualification_at_t_not_2100():
    # avg edge at T: (6 + 4) / 2 = 5 -> over; at 21:00 (156.5): (3.5 + 1.5) / 2 < 4
    rows, c = _night(154.0, 156.5, [src()])
    assert len(rows) == 1 and c["picks_t"] == 1 and c["paired"] == 1 and c["over"] == 1
    r = rows[0]
    assert (r["side_t"], r["side_21"]) == ("over", None)  # still a T pick
    assert r["wh_t"] == [154.0, -110, -110] and r["wh_21"] == [156.5, -110, -110]
    assert r["l21_slot"] == "2100" and r["t_slot"] == "1800" and r["ds_source"] == "1830"
    # qualifies only at 21:00 -> a 21:00 pick, not a T pick
    rows, c = _night(157.0, 154.0, [src()])
    assert (rows[0]["side_t"], rows[0]["side_21"]) == (None, "over") and c["picks_t"] == 0
    # no 21:00 quote -> unpaired T pick
    rows, c = _night(154.0, None, [src()])
    assert rows[0]["wh_21"] is None and c["paired"] == 0 and c["picks_t"] == 1


def test_leak_guard_inputs_after_t():
    late = at(18, 0, sec=60)
    rows, c = _night(154.0, 154.0, [src(made=late)])
    assert rows == [] and c["ds"] == 0 and c["all_inputs"] == 0
    rows, c = _night(154.0, 154.0, [src(mb_made=late)])
    assert rows == [] and c["mb"] == 0
    # a later source with valid inputs is used; the first one's row made after T is skipped
    rows, _ = _night(154.0, 154.0, [src(made=late, name="1830"), src(name="tlog")])
    assert rows[0]["ds_source"] == "tlog"


def test_input_source_order():
    rows, _ = _night(154.0, 154.0, [src(ds_total=161.0, name="1830"), src(name="1900")])
    assert rows[0]["ds_total"] == 161.0 and rows[0]["ds_source"] == "1830"


def test_build_night_leak_guard_night_out(tmp_path):
    folder = tmp_path / D.isoformat() / "1830"
    folder.mkdir(parents=True)
    late = iso(at(18, 5))
    (folder / "ds_predictions.json").write_text(
        json.dumps(
            {
                "games": [
                    {
                        "game_id": "g1",
                        "start_time_utc": iso(TIP),
                        "predictions": [
                            {"model_version": "ncaab-v1", "pred_total": 160.0, "created_at": late}
                        ],
                    }
                ]
            }
        )
    )
    (folder / "manualbets-export.json").write_text(
        json.dumps(
            {"created_at": late, "ncaab": {"games": [{"game_id": "g1", "model": {"total": 158.0}}]}}
        )
    )
    caps = [wh_cap(at(18), 154.0), wh_cap(at(21), 154.0)]
    g = game()
    g.pop("tip")
    now = at(23)
    info, rows = cli.build_night(D, caps, [g], tmp_path, [], now)
    assert info["status"] == "out: no inputs as of T" and rows == []
    # with no freeze and no T log the night is out too
    info, rows = cli.build_night(D, caps, [g], tmp_path / "none", [], now)
    assert info["status"].startswith("out: no inputs") and rows == []
    # the T log as the input source
    tlog = [
        {
            "day": D.isoformat(),
            "game_id": "g1",
            "tip_utc": iso(TIP),
            "ds_total": 160.0,
            "ds_version": "ncaab-v1",
            "ds_created_at": iso(at(14, 1)),
            "mb_total": 158.0,
            "mb_created_at": iso(at(14, 2)),
        }
    ]
    info, rows = cli.build_night(D, caps, [g], tmp_path / "none", tlog, now)
    assert info["status"] == "ok" and rows[0]["side_t"] == "over" and rows[0]["ds_source"] == "tlog"
    assert info["ready"] and info["l21_slot"] == "2100"


# ---------------------------------------------------------------- grading


def _row(side="over", wt=(154.0, -110, -110), w21=(155.0, -110, -110), w15=None, **kw):
    return {
        "day": D.isoformat(),
        "game_id": "g1",
        "side_t": side,
        "side_21": None,
        "wh_t": list(wt),
        "wh_21": None if w21 is None else list(w21),
        "wh_15": None if w15 is None else list(w15),
        "tip_utc": iso(TIP),
        "t_fallback": False,
        "l21_fallback": False,
        "segment": "oddsapi",
    } | kw


def test_g_and_d_over_and_under():
    g = be.grade_row(_row(), 154.5, 156.0, at(23))  # over 154 wins, over 155 loses
    assert g["g"] == 1.0 and g["t"]["win"] == 1 and g["t21"]["win"] == 0
    assert g["d"] == pytest.approx(100 / 110 + 1)
    assert g["t"]["clv_close"] == 2.0
    u = be.grade_row(_row("under", (156.0, -110, -110), (155.0, -110, -110)), 155.0, None, at(23))
    assert u["g"] == 1.0 and u["t21"]["win"] is None and u["d"] == pytest.approx(100 / 110)
    assert u["t"]["clv_close"] is None


def test_missing_price_is_minus_110():
    g = be.grade_row(_row(wt=(154.0, None, None), w21=(154.0, -120, -100)), 160.0, None, at(23))
    assert g["t"]["price"] == -110 and g["t"]["pnl"] == pytest.approx(100 / 110)
    assert g["price_gain"] > 0  # -120 at 21:00 costs more than -110 at T
    assert be.side_price([150.0, None, -105], "over") is None


def test_unpaired_pick_has_no_g():
    g = be.grade_row(_row(w21=None), 150.0, None, at(23))
    assert g["t"] is not None and g["t21"] is None and g["g"] is None and g["d"] is None


# ---------------------------------------------------------------- statistics + verdict


def _many(n_nights, per, start=date(2026, 12, 3), w21=(155.0, -110, -110), final=160.0):
    rows, grades = [], {}
    for i in range(n_nights):
        day = (start + timedelta(days=i)).isoformat()
        tip = mf.at_pt(start + timedelta(days=i), time(16, 0))
        for k in range(per):
            r = _row(w21=w21, day=day, game_id=f"{day}-{k}", tip_utc=iso(tip))
            rows.append(r)
            grades[(day, r["game_id"])] = be.grade_row(r, final, None, at(23))
    return rows, grades


def test_h1_verdict_rules():
    base = {"n": 600, "g_lo": 0.1, "g_hi": 0.5, "d_mean": 0.01, "d_p": 0.01}
    assert be.h1_verdict(base) == ("PASS", True)
    assert be.h1_verdict(base | {"d_p": 0.2}) == ("PASS", False)
    assert be.h1_verdict(base | {"d_mean": -0.01}) == ("inconclusive", False)
    assert be.h1_verdict(base | {"g_lo": -0.5, "g_hi": -0.1}) == ("REVERSED", False)
    assert be.h1_verdict(base | {"n": 499}) == ("inconclusive (underpowered)", False)


def test_run_test_h1_h2():
    rows, grades = _many(10, 3, final=154.5)  # T over 154 wins, 21:00 over 155 loses
    res = be.run_test(rows, grades, date(2027, 3, 14), reps=200)
    h1 = res["H1"]
    assert h1["n"] == 30 and h1["g_mean"] == 1.0 and h1["g_lo"] == 1.0
    assert h1["d_mean"] > 0 and h1["verdict"] == "inconclusive (underpowered)"
    assert res["H2"]["n"] == 30 and res["H2"]["roi"] > 0 and res["H2"]["halves_ok"]
    assert res["splits"]["over"]["H1"]["n"] == 30 and res["splits"]["under"]["H1"] == {"n": 0}
    assert res["policy"]["nights"] == 10
    assert "H1 (paired" in be.render_verdict(res)


def test_verdict_gate():
    rows, grades = _many(3, 2)
    before = datetime(2027, 3, 14, 20, tzinfo=UTC)
    ok, _, why = be.verdict_ready(rows, grades, before)
    assert not ok and "2027-03-14" in why
    after = datetime(2027, 3, 16, 20, tzinfo=UTC)
    ok, cut, why = be.verdict_ready(rows, grades, after)  # n 6 < 500 -> extended once
    assert not ok and cut == be.EXTEND_DAY and "extended" in why
    ok, cut, _ = be.verdict_ready(rows, grades, datetime(2027, 4, 7, tzinfo=UTC))
    assert ok and cut == be.EXTEND_DAY
    ok, cut, _ = be.verdict_ready(rows, grades, before, final=True)
    assert ok and cut == date(2026, 12, 5)
    # a pending pick blocks
    pend = rows + [_row(day="2026-12-05", game_id="p", tip_utc=iso(before - timedelta(hours=1)))]
    ok, _, why = be.verdict_ready(pend, grades, before, final=True)
    assert not ok and "pending" in why


def test_verdict_at_500_paired_on_selection_sunday():
    rows, grades = _many(100, 5)  # 500 pairs, nights Dec 3 .. Mar 12
    ok, cut, _ = be.verdict_ready(rows, grades, datetime(2027, 3, 16, tzinfo=UTC))
    assert ok and cut == be.VERDICT_DAY


def test_nights_before_first_day_never_count():
    rows, grades = _many(2, 2, start=date(2026, 12, 1))
    assert be.joined(rows, grades) == []


def test_status_text_counts_only():
    rows, _ = _many(2, 3)
    rows[0]["side_t"] = "under"
    infos = [
        {
            "day": d,
            "t_slot": "1800",
            "t_fallback": d == "2026-12-04",
            "l21_slot": "2100",
            "l21_fallback": False,
            "status": "ok",
            "sources": {"1830": 1},
            "counts": {"eligible": 9, "wh_t": 6},
        }
        for d in ("2026-12-03", "2026-12-04")
    ]
    infos.append({"day": "2026-12-05", "status": "out: no 18:00/17:30 capture"})
    states = {(r["day"], r["game_id"]): "graded" for r in rows}
    txt = be.status_text(infos, rows, states)
    assert "T picks 6 (5 over / 1 under), paired 6" in txt and "1 T fallback" in txt
    low = txt.lower().replace("no outcome statistics", "")
    for word in ("roi", "win", "clv", "gain", "units", "pnl"):
        assert word not in low


# ---------------------------------------------------------------- the T log (write-once)


@pytest.fixture
def warehouse(tmp_path):
    db = Store(tmp_path / "w.duckdb")
    for tid, abbr, disp, loc, name in (
        ("h", "X", "Home U", "Home", "U"),
        ("a", "Y", "Away St", "Away", "St"),
    ):
        db.con.execute(
            "INSERT INTO teams (team_id, league, abbreviation, display_name, location, name,"
            " listed, updated_at) VALUES (?, 'ncaab', ?, ?, ?, ?, true, now())",
            [tid, abbr, disp, loc, name],
        )
    db.con.execute(
        "INSERT INTO games (game_id, league, season_year, season_type, start_time_utc, status,"
        " state, completed, home_team_id, away_team_id, updated_at) VALUES ('g1', 'ncaab', 2027,"
        " 2, ?, 'STATUS_SCHEDULED', 'pre', false, 'h', 'a', now())",
        [TIP],
    )
    db.con.execute(
        "INSERT INTO predictions (game_id, model, model_version, created_at, pred_total)"
        " VALUES ('g1', 'v1', 'ncaab-v1', ?, 160.0)",
        [at(14, 1)],
    )
    yield db
    db.close()


class _NoClose:
    def __init__(self, db):
        self.con = db.con

    def close(self):
        pass


def _mb(tmp_path, made) -> Path:
    p = tmp_path / "mb.json"
    p.write_text(
        json.dumps(
            {
                "created_at": iso(made),
                "ncaab": {"games": [{"game_id": "g1", "model": {"total": 158.0}}]},
            }
        )
    )
    return p


def test_log_appends_once_first_row_wins(tmp_path, warehouse):
    out = tmp_path / "be"
    now = at(18, 2)
    caps = [wh_cap(at(18), 154.0, op=None)]
    mb = _mb(tmp_path, at(14, 2))
    code, line = cli.run_log(D, now, caps, out, lambda: _NoClose(warehouse), mb, real_dir=True)
    assert code == 0 and "1 picks (1 over / 0 under), 1 new" in line
    picks = read_jsonl(out / "picks.jsonl")
    assert len(picks) == 1
    p = picks[0]
    assert (p["side"], p["line_t"], p["price_t"], p["t_slot"]) == ("over", 154.0, None, "1800")
    assert p["ds_version"] == "ncaab-v1" and p["mb_sha256"] and p["away"] == "Away St"
    # a second run (different line) adds nothing: first row per game wins
    caps2 = [wh_cap(at(18), 150.0)]
    code, line = cli.run_log(D, now, caps2, out, lambda: _NoClose(warehouse), mb, real_dir=True)
    assert "0 new" in line and len(read_jsonl(out / "picks.jsonl")) == 1
    assert read_jsonl(out / "picks.jsonl")[0]["line_t"] == 154.0
    assert [r["status"] for r in read_jsonl(out / "runs.jsonl")] == ["ok", "ok"]


def test_log_leak_guard_and_outcomes(tmp_path, warehouse):
    out = tmp_path / "be"
    now = at(18, 2)
    caps = [wh_cap(at(18), 154.0)]
    late_mb = _mb(tmp_path, at(18, 1))  # export written after T
    _, line = cli.run_log(D, now, caps, out, lambda: _NoClose(warehouse), late_mb, real_dir=False)
    assert "0 picks" in line and "MB not fresh" in line
    # busy warehouse, no capture, waiting, refusals: one runs.jsonl line each, no picks
    mb = _mb(tmp_path, at(14, 2))
    assert cli.run_log(D, now, caps, out, lambda: None, mb, False)[0] == cli.BUSY_EXIT
    assert "waiting" in cli.run_log(D, at(17, 50), [], out, lambda: None, mb, False)[1]
    assert "night out" in cli.run_log(D, at(18, 20), [], out, lambda: None, mb, False)[1]
    code, line = cli.run_log(D, at(21, 1), caps, out, lambda: None, mb, real_dir=True)
    assert code == cli.REFUSED_EXIT and "21:00" in line
    code, _ = cli.run_log(D + timedelta(days=1), now, caps, out, lambda: None, mb, True)
    assert code == cli.REFUSED_EXIT
    statuses = [r["status"] for r in read_jsonl(out / "runs.jsonl")]
    assert statuses == [
        "MB not fresh at T: no picks",
        "busy",
        "waiting for T",
        "no capture",
        "refused",
        "refused",
    ]
    assert read_jsonl(out / "picks.jsonl") == []


def test_log_uses_1730_fallback_only_after_1800_window(tmp_path, warehouse):
    out = tmp_path / "be"
    mb = _mb(tmp_path, at(14, 2))
    caps = [wh_cap(at(17, 30), 154.0)]
    _, line = cli.run_log(D, at(18, 20), caps, out, lambda: _NoClose(warehouse), mb, False)
    assert "17:30 fallback" in line
    assert read_jsonl(out / "picks.jsonl")[0]["t_fallback"] is True


# ---------------------------------------------------------------- Part A script (synthetic)


def _load_part_a():
    path = Path(__file__).resolve().parents[1] / "tools" / "bet_earlier_part_a.py"
    spec = importlib.util.spec_from_file_location("bet_earlier_part_a", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _part_a_inputs(tmp_path):
    models, lines, outc = {}, {}, {}
    for i in range(6):
        gid = f"g{i}"
        day = f"2026-01-{10 + i:02d}"
        models[gid] = {
            "season": 2026,
            "season_type": 2,
            "status": "STATUS_FINAL",
            "day": day,
            "start": f"{day}T16:00:00-08:00",
            "T": f"{day}T05:00:00+00:00",
            "home": "h",
            "away": "a",
            "ds": 160.0,
            "mb": 158.0,
        }
        lines[gid] = {
            "-1@15:00": {"draftkings": [153.0, -110, -110]},
            "-1@18:00": {"williamhill_us": [154.0, -110, -110]},
            "-1@21:00": {"williamhill_us": [155.0, -110, -110]},
        }
        outc[gid] = {"final": 154.5, "close": 155.5}
    models["g9"] = models["g0"] | {"season": 2025}  # another season: out
    lines["g9"] = lines["g0"]
    for name, obj in (("models", models), ("lines", lines), ("outcomes", outc)):
        (tmp_path / f"{name}.json").write_text(json.dumps(obj))
    return tmp_path


def test_part_a_on_synthetic_data(tmp_path):
    pa = _load_part_a()
    d = _part_a_inputs(tmp_path)
    res = pa.run(
        json.loads((d / "models.json").read_text()),
        json.loads((d / "lines.json").read_text()),
        json.loads((d / "outcomes.json").read_text()),
        listed={"h", "a"},
        reps=100,
    )
    a1, a2, a3 = res["A1"], res["A2"], res["A3"]
    assert a1["H1"]["n"] == 6 and a1["H1"]["g_mean"] == 1.0 and a1["H1"]["d_mean"] > 0
    assert a2["H1"]["n"] == 6 and a2["book"] == {"draftkings": 6}
    assert a3["H1"]["n"] == 0  # no WH quote at 15:00
    assert "contradiction" not in pa.render(res)


def test_part_a_cli_runs(tmp_path):
    d = _part_a_inputs(tmp_path)
    path = Path(__file__).resolve().parents[1] / "tools" / "bet_earlier_part_a.py"
    r = subprocess.run(
        [
            sys.executable,
            str(path),
            "--models",
            str(d / "models.json"),
            "--lines",
            str(d / "lines.json"),
            "--outcomes",
            str(d / "outcomes.json"),
            "--listed",
            "h,a",
            "--reps",
            "50",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "A1" in r.stdout


def test_grade_writes_rows_prints_counts_and_refuses_verdict(tmp_path, monkeypatch, capsys):
    import argparse

    rows, _ = _many(2, 2)
    infos = [
        {"day": d, "t_slot": "1800", "t_fallback": False, "status": "ok", "ready": True}
        for d in ("2026-12-03", "2026-12-04")
    ]
    finals = {r["game_id"]: 160.0 for r in rows}
    monkeypatch.setattr(cli, "evaluate_all", lambda a, now: (infos, rows, finals, {}))
    monkeypatch.setattr(cli, "_tz_now", lambda: datetime(2026, 12, 6, tzinfo=UTC))
    args = argparse.Namespace(
        out_dir=str(tmp_path),
        verdict=True,
        final=False,
        json=False,
        owner_bets=str(tmp_path / "none.jsonl"),
    )
    assert cli.cmd_grade(args) == cli.REFUSED_EXIT
    out = capsys.readouterr().out
    assert "REFUSED" in out and "4 new grades" in out
    low = out.lower().replace("no outcome statistics", "")
    assert "roi" not in low and "win" not in low and "clv" not in low
    assert len(read_jsonl(tmp_path / "grades.jsonl")) == 4
    assert cli.cmd_grade(args) == cli.REFUSED_EXIT  # idempotent: nothing new appended
    assert len(read_jsonl(tmp_path / "grades.jsonl")) == 4
    assert len(read_jsonl(tmp_path / "bets.jsonl")) == 4


def test_load_t_captures_reads_only_the_t_windows(tmp_path):
    import gzip

    for t in (at(17, 0, 0), at(17, 30, 0), at(18, 0, 0), at(18, 30, 0)):
        name = t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") + ".json.gz"
        with gzip.open(tmp_path / name, "wt") as fh:
            json.dump({"timestamp": iso(t + timedelta(seconds=5)), "data": []}, fh)
    caps = cli.load_t_captures(tmp_path, D)
    assert [c["file"][9:13] for c in caps] == ["0130", "0200"]  # 17:30 and 18:00 PST in UTC


def test_grade_verdict_once_records_and_posts_a_single_time(tmp_path, monkeypatch, capsys):
    import argparse

    rows, _ = _many(1, 1)
    infos = [
        {"day": "2026-12-03", "t_slot": "1800", "t_fallback": False, "status": "ok", "ready": True}
    ]
    finals = {r["game_id"]: 160.0 for r in rows}
    monkeypatch.setattr(cli, "evaluate_all", lambda a, now: (infos, rows, finals, {}))
    monkeypatch.setattr(cli, "_tz_now", lambda: datetime(2027, 3, 20, tzinfo=UTC))
    monkeypatch.setattr(cli.be, "verdict_ready", lambda *a, **k: (True, "2027-03-14", "test"))
    monkeypatch.setattr(cli.be, "run_test", lambda *a, **k: {"h1": "inconclusive"})
    monkeypatch.setattr(cli.be, "render_verdict", lambda r: "VERDICT TEXT")
    args = argparse.Namespace(
        out_dir=str(tmp_path), verdict=True, final=False, once=True, json=False,
        owner_bets=str(tmp_path / "none.jsonl"),
    )  # fmt: skip
    assert cli.cmd_grade(args) == 0
    assert "VERDICT TEXT" in capsys.readouterr().out
    assert json.loads((tmp_path / "verdict.json").read_text())["h1"] == "inconclusive"
    assert cli.cmd_grade(args) == cli.ALREADY_EXIT
    assert "VERDICT TEXT" not in capsys.readouterr().out
