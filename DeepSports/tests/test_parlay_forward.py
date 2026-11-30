"""Parlay forward test F1-F4 grading (docs/results/2026-11-29-parlay-forward-preregistration.md):
rules, grading, the verdict gate, the test itself, and an end-to-end `grade` / `status` run on a
synthetic warehouse, Circa grab file, Odds API capture and et-v1 log."""

from __future__ import annotations

import argparse
import gzip
import json
import random
from datetime import UTC, date, datetime, timedelta

import pytest

from deepsports.analysis import parlay_forward as pf
from deepsports.analysis import parlay_forward_cli as pfc

D = date(2026, 12, 1)


# ---------------------------------------------------------------- rules


def test_f1_elevation_and_d1():
    assert pf.f1_qualifies(True, True, 1200)
    assert not pf.f1_qualifies(True, True, 1199)
    assert not pf.f1_qualifies(True, False, 2000)
    assert not pf.f1_qualifies(True, True, None)


def test_f2_is_n05():
    """Rest in days between games (B2B = 1); min(rest, 4) - min(opp, 4) >= 2, opp <= 2 days."""
    assert pf.f2_side(3, 1) == "home"
    assert pf.f2_side(1, 3) == "away"
    assert pf.f2_side(4, 2) == "home"
    assert pf.f2_side(7, 2) == "home"  # clipped: 4 - 2
    assert pf.f2_side(4, 3) is None  # opponent 3 days: out (N05), gap 1 anyway
    assert pf.f2_side(7, 3) is None  # gap 1 after the clip, opponent 3 days
    assert pf.f2_side(2, 1) is None  # gap 1
    assert pf.f2_side(None, 1) is None
    assert pf.rest_edge(9, 1) == 3 and pf.rest_edge(None, 1) is None


def test_f3_one_point_better():
    assert pf.f3_side(140.0, 141.0) == "over"
    assert pf.f3_side(142.0, 141.0) == "under"
    assert pf.f3_side(140.5, 141.0) is None
    assert pf.f3_side(140.0, None) is None


def test_slot_of_floors_to_half_hour():
    t = datetime(2026, 11, 24, 22, 4, 49, tzinfo=UTC)
    assert pf.slot_of(t) == datetime(2026, 11, 24, 22, 0, tzinfo=UTC)
    assert pf.slot_of(t.replace(minute=47)) == datetime(2026, 11, 24, 22, 30, tzinfo=UTC)


def test_circa_totals_needs_both_equal_sides():
    lines = [
        {"game_id": "1", "market": "total", "side": "over", "line": 140, "price": -105},
        {"game_id": "1", "market": "total", "side": "under", "line": 140, "price": None},
        {"game_id": "2", "market": "total", "side": "over", "line": 150, "price": -110},
        {"game_id": "2", "market": "total", "side": "under", "line": 150.5, "price": -110},
        {"game_id": "3", "market": "total", "side": "over", "line": 150, "price": -110},
        {"game_id": "4", "market": "spread", "side": "home", "line": -3, "price": -110},
    ]
    assert pf.circa_totals(lines) == {"1": (140.0, -105, -110)}


def _ev(eid, start, home, away, books):
    return {"id": eid, "commence_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "home_team": home,
            "away_team": away, "bookmakers": [
                {"key": k, "markets": [{"key": "totals", "outcomes": [
                    {"name": "Over", "point": p, "price": po},
                    {"name": "Under", "point": p, "price": pu}]}]}
                for k, (p, po, pu) in books.items()]}  # fmt: skip


def test_pinnacle_totals_rules():
    snap = datetime(2026, 11, 24, 22, 0, 5, tzinfo=UTC)
    tip = snap + timedelta(hours=3)
    games = [{"game_id": "g1", "start_time_utc": tip}, {"game_id": "g2", "start_time_utc": tip}]

    def match(e, cands):
        gid = {"A": "g1", "B": "g2", "A2": "g1"}.get(e["home_team"])
        return (gid, False) if any(g["game_id"] == gid for g in cands) else (None, False)

    data = [
        _ev("e1", tip, "A", "x", {"draftkings": (141.0, -110, -110)}),  # claims g1, no Pinnacle
        _ev("e2", tip, "A2", "x", {"pinnacle": (140.0, -110, -110)}),  # 2nd event for g1: ignored
        _ev("e3", tip, "B", "x", {"pinnacle": (150.0, -110, None)}),  # one price missing
        _ev("e4", snap - timedelta(minutes=1), "B", "x", {"pinnacle": (150.0, -110, -110)}),
    ]
    assert pf.pinnacle_totals({"ts": snap, "data": data}, games, match) == {}
    data[2] = _ev("e3", tip, "B", "x", {"pinnacle": (250.0, -110, -110)})  # insane total
    assert pf.pinnacle_totals({"ts": snap, "data": data}, games, match) == {}
    data[2] = _ev("e3", tip, "B", "x", {"pinnacle": (150.0, -110, -110)})
    assert pf.pinnacle_totals({"ts": snap, "data": data}, games, match) == {"g2": 150.0}
    far = [{"game_id": "g2", "start_time_utc": tip + timedelta(hours=6)}]
    assert pf.pinnacle_totals({"ts": snap, "data": data}, far, match) == {}


def test_f4_groups():
    assert pf.f4_group("over", 6.0) == "disagree"
    assert pf.f4_group("under", -5.0) == "disagree"
    assert pf.f4_group("over", -5.0) == "keep"
    assert pf.f4_group("under", None) == "keep"


def test_period():
    assert pf.in_period("ncaab", date(2026, 12, 1))
    assert not pf.in_period("ncaab", date(2026, 11, 30))
    assert not pf.in_period("ncaab", date(2027, 3, 9))
    assert pf.in_period("nba", date(2027, 4, 11))


# ---------------------------------------------------------------- grading


def test_grade_spread_sides_push_and_price():
    # home -3.5 wins by 5
    g = pf.grade_spread("home", -3.5, -110, 80, 75)
    assert g["win"] == 1 and g["pnl"] == pytest.approx(100 / 110, abs=1e-6)
    assert pf.grade_spread("away", 3.5, None, 80, 75)["win"] == 0
    push = pf.grade_spread("home", -5, -105, 80, 75)
    assert push["win"] is None and push["pnl"] == 0
    assert pf.grade_spread("away", 6, +120, 80, 75)["pnl"] == pytest.approx(1.2)
    assert pf.grade_spread("away", 6, None, 80, 75)["price"] == -110


def test_lines_from_odds_rows():
    row = {"spread_home": -4.0, "spread_home_price": -115, "spread_away_price": -105,
           "over_under": 150.5, "over_price": -108, "under_price": None}  # fmt: skip
    assert pf.spread_line(row, "home") == (-4.0, -115)
    assert pf.spread_line(row, "away") == (4.0, -105)
    assert pf.total_line(row, "under") == (150.5, None)
    assert pf.total_line({"over_under": None}, "over") is None
    assert pf.spread_line(None, "home") is None


def test_leg_state():
    tip = datetime(2026, 12, 1, 2, tzinfo=UTC)
    fin = {"home": 70, "away": 60}
    assert pf.leg_state(tip, fin, {"pnl": 1}, tip) == "graded"
    assert pf.leg_state(tip, fin, None, tip) == "no_close"
    assert pf.leg_state(tip, None, None, tip + timedelta(hours=47)) == "pending"
    assert pf.leg_state(tip, None, None, tip + timedelta(hours=48)) == "no_result"


# ---------------------------------------------------------------- verdict + test


def test_verdict_gate():
    early = datetime(2027, 4, 11, 23, tzinfo=UTC)  # still Apr 11 ET
    ok, why = pf.verdict_ready(0, early)
    assert not ok and "2027-04-11" in why
    late = datetime(2027, 4, 12, 12, tzinfo=UTC)
    assert pf.verdict_ready(0, late)[0]
    assert not pf.verdict_ready(3, late)[0]
    assert pf.verdict_ready(3, early, final=True)[0]


def _legs(test, n, win_rate, start=D, seed=1, **tags):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        win = rnd.random() < win_rate
        out.append({
            "test": test, "day": (start + timedelta(days=i * 60 // n)).isoformat(),
            "game_id": f"{test}{seed}-{i}", "side": tags.get("side", "over"), "state": "graded",
            "main": {"line": 140, "price": -110, "pnl": 100 / 110 if win else -1.0,
                     "win": int(win), "be": 0.5238},
            "alt": {}, "tags": dict(tags),
        })  # fmt: skip
    return out


def test_run_test_pass_fail_and_inconclusive():
    legs = (
        _legs("F1", 240, 0.75)
        + _legs("F2", 60, 0.75, seed=2)
        + _legs("F3", 150, 0.45, seed=3)
        + _legs("F4", 300, 0.6, seed=4, group="keep")
        + _legs("F4", 60, 0.35, seed=5, group="disagree")
    )
    res = pf.run_test(legs, reps=2000)
    t = res["tests"]
    assert t["F1"]["verdict"] == "PASS" and t["F1"]["p_holm"] < 0.05
    assert t["F2"]["verdict"] == "inconclusive (underpowered)"  # n 60 < 100
    assert t["F3"]["verdict"] == "FAIL"
    assert t["F4"]["disagree"]["n"] == 60 and t["F4"]["effect"] > 0
    assert t["F4"]["verdict"] == "PASS"
    assert "F1 at the opener" in res["secondary"]
    assert "PASS" in pf.render_verdict(res)


def test_f4_underpowered_below_40_disagreeing():
    legs = _legs("F4", 300, 0.6, seed=4, group="keep") + _legs(
        "F4", 30, 0.2, seed=5, group="disagree"
    )
    s = pf.run_test(legs, reps=500)["tests"]["F4"]
    assert s["verdict"] == "inconclusive (underpowered)"


def test_boot_diff_same_days_and_seed():
    keep = [{"day": f"d{i % 10}", "pnl": 1.0} for i in range(50)]
    dis = [{"day": f"d{i % 10}", "pnl": -1.0} for i in range(20)]
    r = pf.boot_diff(keep, dis, reps=500)
    assert r["p"] == 0.0 and r["diff_lo"] == pytest.approx(2.0)
    assert pf.boot_diff(keep, dis, reps=500) == r
    assert pf.boot_diff([], dis)["p"] != pf.boot_diff([], dis)["p"]  # NaN


def test_first_by_key_keeps_first_row():
    rows = [{"test": "F1", "day": "2026-12-01", "game_id": "1", "v": 1},
            {"test": "F1", "day": "2026-12-01", "game_id": "1", "v": 2},
            {"test": "F2", "day": "2026-12-01", "game_id": "1", "v": 3}]  # fmt: skip
    got = pf.first_by_key(rows)
    assert len(got) == 2 and got[("F1", "2026-12-01", "1")]["v"] == 1


# ---------------------------------------------------------------- end to end


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_world(tmp_path):
    """Warehouse + files for D = 2026-12-01: an altitude college game (F1, F3, F4 with luck), a
    low-altitude college game (F4), and an NBA rest-edge game (F2)."""
    from deepsports.store import Store

    db_path = tmp_path / "wh.duckdb"
    st = Store(db_path)
    con = st.con
    now = datetime(2026, 11, 29, tzinfo=UTC)
    for lg, tid, abbr, disp, loc, name in [
        ("ncaab", "1", "WYO", "Wyoming Cowboys", "Wyoming", "Cowboys"),
        ("ncaab", "2", "IDHO", "Idaho Vandals", "Idaho", "Vandals"),
        ("ncaab", "3", "DUKE", "Duke Blue Devils", "Duke", "Blue Devils"),
        ("ncaab", "4", "UNC", "North Carolina Tar Heels", "North Carolina", "Tar Heels"),
        ("ncaab", "5", "ACU", "Abilene Christian Wildcats", "Abilene Christian", "Wildcats"),
        ("ncaab", "6", "BU", "Baylor Bears", "Baylor", "Bears"),
        ("nba", "10", "DEN", "Denver Nuggets", "Denver", "Nuggets"),
        ("nba", "11", "BOS", "Boston Celtics", "Boston", "Celtics"),
        ("nba", "12", "MIA", "Miami Heat", "Miami", "Heat"),
    ]:
        con.execute(
            "INSERT INTO teams (team_id, league, abbreviation, display_name, location, name,"
            " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [tid, lg, abbr, disp, loc, name, now],
        )
    for vid, elev in (("v-hi", 2184), ("v-lo", 120), ("v-nba", 1609)):
        con.execute(
            "INSERT INTO venues (venue_id, elevation_m, games, neutral_games, updated_at)"
            " VALUES (?, ?, 0, 0, ?)",
            [vid, elev, now],
        )

    def game(gid, lg, sy, tip, h, a, hs, as_, venue, final=True):
        con.execute(
            "INSERT INTO games (game_id, league, season_year, season_type, start_time_utc,"
            " status, state, completed, home_team_id, away_team_id, home_score, away_score,"
            " venue_id, updated_at) VALUES (?, ?, ?, 2, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [gid, lg, sy, tip, "STATUS_FINAL" if final else "STATUS_SCHEDULED",
             "post" if final else "pre", final, h, a, hs if final else None,
             as_ if final else None, venue, now],
        )  # fmt: skip

    rnd = random.Random(3)
    # college history: 6 prior games each for teams 1 and 2 (luck defined), box scores
    for i in range(6):
        for h, a, gid in (("1", "5", f"h1-{i}"), ("2", "6", f"h2-{i}")):
            tip = datetime(2026, 11, 10 + 2 * i, 0, tzinfo=UTC)
            game(gid, "ncaab", 2027, tip, h, a, 70, 65, "v-lo")
            for t in (h, a):
                con.execute(
                    "INSERT INTO team_game_stats (game_id, team_id, fg3m, fg3a, ftm, fta,"
                    " updated_at, league) VALUES (?, ?, ?, ?, ?, ?, ?, 'ncaab')",
                    [gid, t, rnd.randint(8, 14), 24, rnd.randint(10, 18), 20, now],
                )
    tip_hi = datetime(2026, 12, 2, 2, tzinfo=UTC)  # Dec 1 21:00 ET
    tip_lo = datetime(2026, 12, 2, 0, tzinfo=UTC)
    game("g-hi", "ncaab", 2027, tip_hi, "1", "2", 80, 75, "v-hi")
    game("g-lo", "ncaab", 2027, tip_lo, "3", "4", 60, 58, "v-lo")
    # NBA (venue without tz -> UTC-5): DEN last played Nov 28, BOS Nov 30 -> on Dec 1 DEN 3 days,
    # BOS 1 day (back-to-back): edge 2
    game("n-a", "nba", 2027, datetime(2026, 11, 29, 1, tzinfo=UTC), "10", "12", 100, 99, "v-nba")
    game("n-b", "nba", 2027, datetime(2026, 12, 1, 0, tzinfo=UTC), "11", "12", 100, 99, "v-nba")
    game("n-c", "nba", 2027, datetime(2026, 12, 2, 2, tzinfo=UTC), "10", "11", 110, 100, "v-nba")
    for gid, ou, sh in (("g-hi", 150.0, -3.0), ("n-c", 220.0, -6.0)):
        for src, cap in (("opening", now), ("closing", tip_hi - timedelta(minutes=5))):
            con.execute(
                "INSERT INTO odds_snapshots (game_id, source, captured_at, spread_home,"
                " over_under, spread_home_price, spread_away_price, over_price, under_price)"
                " VALUES (?, ?, ?, ?, ?, -110, -110, -105, -115)",
                [gid, src, cap, sh, ou + (0 if src == "closing" else -2)],
            )
    st.close()

    circa = tmp_path / "circa"
    circa.mkdir()
    lines = [
        {"game_id": "g-hi", "league": "ncaab", "away": "IDAHO", "home": "WYOMING",
         "market": "total", "side": s, "line": 148.0, "price": -110, "rotation": None}
        for s in ("over", "under")
    ]  # fmt: skip
    (circa / "2026-12-01.json").write_text(
        json.dumps(
            {
                "date": "2026-12-01",
                "grabbed_at": "2026-12-01T14:05:00-08:00",
                "book": "circa",
                "lines": lines,
            }
        )  # fmt: skip
    )
    live = tmp_path / "live"
    live.mkdir()
    cap_t = datetime(2026, 12, 1, 22, 0, 4, tzinfo=UTC)
    upd = _iso(cap_t - timedelta(minutes=5))
    env = {
        "timestamp": _iso(cap_t),
        "data": [{
            "id": "e1", "commence_time": _iso(tip_hi), "home_team": "Wyoming Cowboys",
            "away_team": "Idaho Vandals",
            "bookmakers": [{"key": "pinnacle", "last_update": upd, "markets": [{
                "key": "totals", "last_update": upd,
                "outcomes": [{"name": "Over", "point": 149.5, "price": -105},
                             {"name": "Under", "point": 149.5, "price": -115}]}]}],
        }],
    }  # fmt: skip
    with gzip.open(live / "20261201T220000Z.json.gz", "wt") as fh:
        json.dump(env, fh)
    et = tmp_path / "bets.jsonl"
    et.write_text(
        "\n".join(
            json.dumps(r)
            for r in [
                {
                    "rule_version": "et-v1",
                    "game_id": "g-hi",
                    "side": "under",
                    "line": 152.5,
                    "price": -110,
                    "tip_utc": _iso(tip_hi),
                    "book": "williamhill",
                    "line_source": "screenshot",
                },
                {
                    "rule_version": "et-v1",
                    "game_id": "g-hi",
                    "side": "over",
                    "line": 1.0,
                    "price": -110,
                    "tip_utc": _iso(tip_hi),
                },
                {
                    "rule_version": "et-v1",
                    "game_id": "g-lo",
                    "side": "over",
                    "line": 120.5,
                    "price": -110,
                    "tip_utc": _iso(tip_lo),
                },
            ]
        )  # fmt: skip
        + "\n"
    )
    return db_path, argparse.Namespace(
        out_dir=str(tmp_path / "out"), live_dir=str(live), circa_dir=str(circa),
        et_bets=str(et), lock_wait=1.0, retry_after=0.0, verdict=False, final=False,
        json=False,
    )  # fmt: skip


def test_grade_end_to_end_idempotent(tmp_path, monkeypatch, capsys):
    from deepsports import config

    db_path, args = build_world(tmp_path)
    monkeypatch.setattr(config, "DB_PATH", db_path)
    assert pfc.cmd_grade(args) == 0
    legs = [json.loads(x) for x in (tmp_path / "out" / "legs.jsonl").read_text().splitlines()]
    by = {(r["test"], r["game_id"]): r for r in legs}
    assert set(by) == {("F1", "g-hi"), ("F2", "n-c"), ("F3", "g-hi"), ("F4", "g-hi"),
                       ("F4", "g-lo")}  # fmt: skip
    f1 = by[("F1", "g-hi")]
    assert f1["side"] == "over" and f1["main"]["line"] == 150.0 and f1["main"]["win"] == 1
    assert f1["main"]["price"] == -105 and f1["alt"]["opener"]["line"] == 148.0
    assert f1["tags"]["elev_hi"] and f1["alt"]["wh2100"] is None
    f2 = by[("F2", "n-c")]
    assert f2["side"] == "home" and f2["tags"] == {"rest": 3, "opp_rest": 1, "gap": 2}
    assert f2["main"]["line"] == -6.0 and f2["main"]["win"] == 1  # won by 10
    f3 = by[("F3", "g-hi")]
    assert f3["side"] == "over" and f3["tags"]["pinnacle"] == 149.5
    assert f3["main"]["line"] == 148.0 and f3["tags"]["slot"].startswith("2026-12-01T22:00")
    f4 = by[("F4", "g-hi")]
    assert f4["side"] == "under" and f4["main"]["line"] == 152.5  # first row per game
    assert f4["tags"]["luck_defined"] and f4["tags"]["group"] in ("keep", "disagree")
    assert by[("F4", "g-lo")]["tags"]["luck_defined"] is False  # teams 3/4: no history
    days_file = tmp_path / "out" / "days.jsonl"
    days = [json.loads(x) for x in days_file.read_text().splitlines()] if days_file.exists() else []
    if datetime.now(UTC).astimezone(pf.ET).date() > D:  # a day row only once D has passed
        assert days[0]["day"] == "2026-12-01" and days[0]["legs"] == 1
    else:
        assert days == []
    # second run appends nothing
    assert pfc.cmd_grade(args) == 0
    assert len((tmp_path / "out" / "legs.jsonl").read_text().splitlines()) == len(legs)
    # verdict refused (before 2027-04-12), no ROI printed
    args.verdict = True
    capsys.readouterr()
    assert pfc.cmd_grade(args) == pfc.REFUSED_EXIT
    assert "REFUSED" in capsys.readouterr().out


def test_status_counts_only(tmp_path, monkeypatch, capsys):
    from deepsports import config

    db_path, args = build_world(tmp_path)
    monkeypatch.setattr(config, "DB_PATH", db_path)
    pfc.cmd_grade(args)
    capsys.readouterr()
    assert pfc.cmd_status(args) == 0
    out = capsys.readouterr().out
    body = [ln for ln in out.splitlines() if not ln.startswith("verdict:")]
    assert "F1:" in out and "F3 sources:" in out
    bad = [ln for ln in body if "ROI" in ln or "win" in ln.lower() or "%" in ln]
    assert not bad, bad
