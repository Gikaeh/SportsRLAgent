"""Momentum forward test grading (docs/results/2026-11-23-momentum-forward-preregistration.md +
Amendment 1): T fallback, quote filters, opener, momentum sign, arms, H3 best line, grading,
Holm, halves and the verdict gate. Synthetic captures only."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest

from deepsports.analysis import momentum_forward as mf

D = date(2026, 12, 1)  # night D-1 = Nov 30 (PST, UTC-8)
NIGHT = D - timedelta(days=1)


def at(hh: int, mm: int = 0, sec: int = 5, day: date = NIGHT) -> datetime:
    return mf.at_pt(day, time(hh, mm)) + timedelta(seconds=sec)


def cap(t: datetime, slot: datetime | None = None, data=None) -> dict:
    return {"ts": t, "slot": slot, "scope": None, "data": data or []}


def iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def event(eid, commence, books, home="Home U", away="Away St"):
    """books: {key: (over_point, under_point, over_price, under_price, last_update)}."""
    bms = []
    for key, (po, pu, op, up, upd) in books.items():
        bms.append(
            {
                "key": key,
                "last_update": iso(upd),
                "markets": [
                    {
                        "key": "totals",
                        "last_update": iso(upd),
                        "outcomes": [
                            {"name": "Over", "point": po, "price": op},
                            {"name": "Under", "point": pu, "price": up},
                        ],
                    }
                ],
            }
        )
    return {
        "id": eid,
        "commence_time": iso(commence),
        "home_team": home,
        "away_team": away,
        "bookmakers": bms,
    }


# ---------------------------------------------------------------- T


def test_pick_t_prefers_1900_then_1830_then_1930():
    c19, c1830, c1930 = cap(at(19)), cap(at(18, 30)), cap(at(19, 30))
    assert mf.pick_t([c1830, c19, c1930], D) == (c19, "1900", False)
    assert mf.pick_t([c1930, c1830], D) == (c1830, "1830", True)
    assert mf.pick_t([c1930], D) == (c1930, "1930", True)
    assert mf.pick_t([cap(at(18))], D) is None


def test_pick_t_request_window_is_ten_minutes():
    late = cap(at(19, 0, sec=11 * 60))  # 19:11: not "the 19:00 capture"
    fb = cap(at(18, 30))
    assert mf.pick_t([late, fb], D)[1] == "1830"
    assert mf.pick_t([late], D) is None


# ---------------------------------------------------------------- quotes


def test_quote_filters():
    t = at(19)
    tip = at(21)
    ok = (150.5, 150.5, -110, -110, t - timedelta(minutes=5))
    data = [
        event(
            "e1",
            tip,
            {
                "williamhill_us": ok,
                "draftkings": (150.5, 151.0, -110, -110, t),  # points differ
                "fanduel": (95.0, 95.0, -110, -110, t),  # total out of range
                "betmgm": (150.0, 150.0, -110, -110, t + timedelta(seconds=1)),  # future update
                "circa": ok,  # not one of the 10 books
            },
        ),
        event("e2", t - timedelta(minutes=1), {"williamhill_us": ok}),  # already started
    ]
    q = mf.valid_quotes(cap(t, data=data))
    assert [(r["event_id"], r["book"]) for r in q] == [("e1", "williamhill_us")]


# ---------------------------------------------------------------- inputs at T


def test_pick_ds_order_and_cut():
    t = at(19)
    rows = [
        {"model_version": "ncaab-v1", "pred_total": 150, "created_at": iso(t + timedelta(1))},
        {"model_version": "ncaab-v1-early", "pred_total": 140, "created_at": iso(t)},
    ]
    assert mf.pick_ds(rows, t)["version"] == "ncaab-v1-early"  # v1 row made after T
    rows[0]["created_at"] = iso(t - timedelta(hours=2))
    assert mf.pick_ds(rows, t) == {
        "version": "ncaab-v1",
        "total": 150.0,
        "created_at": mf._iso(t - timedelta(hours=2)),
    }
    assert mf.pick_ds([], t) is None


def test_mb_fresh_window():
    t = at(19)
    exp = {"created_at": iso(t - timedelta(hours=5)), "ncaab": {"games": [
        {"game_id": "g1", "model": {"total": 160.0}}]}}  # fmt: skip
    assert mf.mb_totals(exp, t) == {"g1": 160.0}
    assert mf.mb_totals(exp | {"created_at": iso(t - timedelta(hours=37))}, t) is None
    assert mf.mb_totals(exp | {"created_at": iso(t + timedelta(minutes=1))}, t) is None


# ---------------------------------------------------------------- opener + momentum


def test_opener_wh_first_then_dk():
    w = [{"g": {"betonlineag": (150, -110, -110)}}, {"g": {"draftkings": (151, -110, -110)}},
         {"g": {"williamhill_us": (152, -110, -110)}}]  # fmt: skip
    wts = [at(12), at(13), at(14)]
    assert mf.opener("g", w, wts, {"williamhill_us": (153,)}) == ("williamhill_us", 152, at(14))
    no_wh = w[:2]
    assert mf.opener("g", no_wh, wts[:2], {"draftkings": (150,)}) == ("draftkings", 151, at(13))
    assert mf.opener("g", no_wh, wts[:2], {"williamhill_us": (150,)}) is None  # DK not at T
    assert mf.opener("g", [], [], {"williamhill_us": (150,)}) is None


def test_opener_window_is_0900_to_t_minus_60():
    t = at(19)
    caps = [cap(at(8, 30)), cap(at(9, 0)), cap(at(18, 0, sec=0)), cap(at(18, 30))]
    got = mf.opener_window(caps, D, t)
    assert [c["ts"] for c in got] == [at(9, 0), at(18, 0, sec=0)]


def test_momentum_sign_over_and_under():
    # Over: line up from O to T = with the pick; under: line down = with the pick.
    assert mf.momentum("over", 150.0, 152.0) == 2.0
    assert mf.momentum("over", 150.0, 148.5) == -1.5
    assert mf.momentum("under", 150.0, 148.0) == 2.0
    assert mf.momentum("under", 149.5, 151.5) == -2.0


def test_arms_m_zero_and_amendment_gate():
    before, after = date(2026, 11, 29), date(2026, 11, 30)
    assert mf.arms_for(before, "over", 0.0) == ["REF", "H1", "H2", "H3"]  # m = 0 counts as >= 0
    assert mf.arms_for(before, "under", -1.0) == ["REF"]
    assert mf.arms_for(before, "under", None) == ["REF"]  # no H5 before 2026-11-30
    assert mf.arms_for(after, "over", 0.0) == ["REF", "H1", "H2", "H3", "H5"]  # H4 strict
    assert mf.arms_for(after, "under", 1.0) == ["REF", "H1", "H3", "H4", "H5"]
    assert mf.arms_for(after, "over", -0.5) == ["REF"]  # H5 skips "against"
    assert mf.arms_for(after, "over", None) == ["REF", "H5"]  # H5 keeps undefined m


def test_best_line_tie_breaks():
    q = {
        "williamhill_us": (150.5, -110, -110),
        "fanduel": (150.0, -115, -105),
        "betmgm": (150.0, -105, -115),
        "bovada": (150.0, -105, -120),
    }
    # over: lowest total; tie -> best over price (-105); tie -> book name
    assert mf.best_line("over", q) == ("betmgm", 150.0, -105)
    # under: highest total
    assert mf.best_line("under", q) == ("williamhill_us", 150.5, -110)
    # missing price counts as -110
    q2 = {"a_book": (150.0, None, None), "pinnacle": (150.0, -112, -108)}
    q2 = {"draftkings": q2["a_book"], "pinnacle": q2["pinnacle"]}
    assert mf.best_line("over", q2) == ("draftkings", 150.0, None)


# ---------------------------------------------------------------- one night end to end


def _games():
    team = {"abbr": "X", "display_name": "Home U", "location": "Home", "name": "U"}
    away = {"abbr": "Y", "display_name": "Away St", "location": "Away", "name": "St"}
    return [{"game_id": "g1", "tip": at(21), "start_time_utc": at(21), "home": team,
             "away": away}]  # fmt: skip


def test_evaluate_night_end_to_end():
    t = at(19)
    tq = {"g1": {"williamhill_us": (150.0, -112, None), "draftkings": (149.5, -110, -110)}}
    win = [{"g1": {"williamhill_us": (148.0, -110, -110)}}]
    ds = {"g1": [{"model_version": "ncaab-v1", "pred_total": 156.0, "created_at": iso(at(14))}]}
    bets, counts = mf.evaluate_night(
        D, cap(t), "1900", False, tq, win, [at(12)], _games(), ds, {"g1": 155.0}
    )
    assert counts["base"] == 1
    b = bets[0]
    assert (b["side"], b["line"], b["price"]) == ("over", 150.0, -112)
    assert (b["o_book"], b["o_line"], b["m"]) == ("williamhill_us", 148.0, 2.0)
    assert b["arms"] == ["REF", "H1", "H2", "H3", "H4", "H5"]
    assert (b["best_book"], b["best_line"]) == ("draftkings", 149.5)


def test_evaluate_night_needs_wh_and_lead():
    t = at(19)
    g = _games()
    ds = {"g1": [{"model_version": "ncaab-v1", "pred_total": 160.0, "created_at": iso(at(14))}]}
    no_wh = {"g1": {"draftkings": (150.0, -110, -110)}}
    assert mf.evaluate_night(D, cap(t), "1900", False, no_wh, [], [], g, ds, {"g1": 160})[0] == []
    soon = [g[0] | {"tip": t + timedelta(minutes=59)}]
    tq = {"g1": {"williamhill_us": (150.0, -110, -110)}}
    bets, counts = mf.evaluate_night(D, cap(t), "1900", False, tq, [], [], soon, ds, {"g1": 160})
    assert bets == [] and counts["too_soon"] == 1


def test_game_quotes_matches_events():
    t = at(19)
    ok = (150.5, 150.5, -110, -110, t - timedelta(minutes=5))
    c = cap(t, data=[event("e1", at(21), {"williamhill_us": ok})])
    assert mf.game_quotes(c, _games()) == {"g1": {"williamhill_us": (150.5, -110, -110)}}
    dup = cap(t, data=[event("e1", at(21), {"williamhill_us": ok}),
                       event("e2", at(21, 30), {"draftkings": ok})])  # fmt: skip
    assert mf.game_quotes(dup, _games()) == {}  # two events on one game -> dropped


# ---------------------------------------------------------------- grading


def _bet(**kw):
    b = {"day": "2026-12-01", "game_id": "g1", "side": "over", "line": 150.0, "price": None,
         "best_line": 149.5, "best_price": -105, "arms": ["REF", "H1", "H3"], "m": 0.0,
         "tip_utc": mf._iso(at(21))}  # fmt: skip
    return b | kw


def test_grade_push_and_default_price():
    g = mf.grade_bet(_bet(), 150.0, 151.0, 149.0, at(23))
    assert g["wh"]["pnl"] == 0.0 and g["wh"]["win"] is None  # push at WH
    assert g["wh"]["price"] == -110  # missing price -> -110
    assert g["best"]["win"] == 1 and g["best"]["pnl"] == pytest.approx(100 / 105, abs=1e-6)
    assert g["wh"]["clv_close"] == 1.0 and g["wh"]["clv_0900"] == -1.0
    u = mf.grade_bet(_bet(side="under", price=-120), 140.0, 148.0, None, at(23))
    assert u["wh"]["pnl"] == pytest.approx(100 / 120, abs=1e-6)
    assert u["wh"]["clv_close"] == 2.0 and u["wh"]["clv_0900"] is None


def test_arm_rows_h3_at_best_and_h4_gate():
    bets = [_bet(), _bet(day="2026-11-29", game_id="g0", arms=["REF", "H1", "H3", "H4"])]
    grades = {(b["day"], b["game_id"]): mf.grade_bet(b, 150.0, None, None, at(23)) for b in bets}
    h3 = mf.arm_rows(bets, grades, "H3")
    assert {r["line"] for r in h3} == {149.5}
    assert mf.arm_rows(bets, grades, "H4") == []  # 2026-11-29 < 2026-11-30
    assert len(mf.arm_rows(bets, grades, "H1", cutoff=date(2026, 11, 30))) == 1


# ---------------------------------------------------------------- statistics


def test_holm_adjusted():
    adj = mf.holm_adjusted({"H1": 0.01, "H2": 0.04, "H3": 0.03})
    assert adj["H1"] == pytest.approx(0.03)
    assert adj["H3"] == pytest.approx(0.06)
    assert adj["H2"] == pytest.approx(0.06)  # monotone: max(0.06, 0.04)
    assert mf.holm_adjusted({"H4": float("nan"), "H5": 0.01}) == {"H5": 0.02, "H4": 1.0}


def test_date_halves():
    rows = [{"day": d, "pnl": 1} for d in ["a", "a", "b", "c", "c", "c"]]
    first, second = mf.date_halves(rows)
    assert {r["day"] for r in first} == {"a", "b"} and len(second) == 3
    assert mf.date_halves([{"day": "a"}]) is None


def test_boot_roi_p_and_seed():
    days = [f"d{i}" for i in range(20) for _ in range(5)]
    win = mf.boot_roi(days, [0.9] * 100, reps=500)
    assert win["p"] == 0.0 and win["roi_lo"] > 0
    lose = mf.boot_roi(days, [-1.0] * 100, reps=500)
    assert lose["p"] == 1.0
    mix = [0.91 if i % 2 else -1.0 for i in range(100)]
    assert mf.boot_roi(days, mix, reps=500) == mf.boot_roi(days, mix, reps=500)


# ---------------------------------------------------------------- verdict gate


def _many(n_nights, per, arms=("REF", "H1", "H3"), start=date(2026, 11, 24)):
    out = []
    for i in range(n_nights):
        d = start + timedelta(days=i)
        for j in range(per):
            out.append({"day": d.isoformat(), "game_id": f"{d}-{j}", "side": "over",
                        "line": 150.0, "price": -110, "best_line": 150.0, "best_price": -110,
                        "arms": list(arms), "m": 0.5, "o_book": "williamhill_us",
                        "avg_edge": 5.0,
                        "tip_utc": mf._iso(mf.at_pt(d, time(17)))})  # fmt: skip
    return out


def _grade_all(bets, final=160.0):
    return {(b["day"], b["game_id"]): mf.grade_bet(b, final, None, None, at(23)) for b in bets}


def test_verdict_refused_early():
    bets = _many(10, 10)  # 100 H1 bets
    now = datetime(2026, 12, 10, tzinfo=UTC)
    ok, cutoff, why = mf.verdict_ready(bets, _grade_all(bets), now)
    assert not ok and cutoff is None and "100/400" in why


def test_verdict_at_400_whole_night_and_pending():
    bets = _many(30, 15)  # 15 H1 a night: 400 reached on night 27 (405)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    ok, cutoff, _ = mf.verdict_ready(bets, _grade_all(bets), now)
    assert ok and cutoff == date(2026, 11, 24) + timedelta(days=26)
    grades = _grade_all(bets[:-20])  # night 29/30 partly ungraded but past the cutoff
    assert mf.verdict_ready(bets, grades, now)[0]
    grades = _grade_all([b for b in bets if b["game_id"] != bets[0]["game_id"]])
    recent = datetime(2026, 11, 25, tzinfo=UTC)  # bet 0 still pending at this `now`
    ok, _, why = mf.verdict_ready(bets, grades, recent)
    assert not ok


def test_verdict_final_and_date_cap():
    bets = _many(5, 4)
    now = datetime(2026, 12, 30, tzinfo=UTC)
    assert not mf.verdict_ready(bets, _grade_all(bets), now)[0]
    ok, cutoff, _ = mf.verdict_ready(bets, _grade_all(bets), now, final=True)
    assert ok and cutoff == date(2026, 11, 28)
    late = datetime(2027, 3, 9, tzinfo=UTC)
    ok, cutoff, _ = mf.verdict_ready(bets, _grade_all(bets), late)
    assert ok and cutoff == mf.VERDICT_CAP


def test_no_result_after_48h_does_not_block():
    bets = _many(2, 2)
    grades = _grade_all(bets[1:])
    now = datetime(2026, 12, 30, tzinfo=UTC)
    assert mf.bet_state(bets[0], False, now) == "no_result"
    assert mf.verdict_ready(bets, grades, now, final=True)[0]


def test_run_test_pass_rule():
    bets = _many(30, 15, arms=("REF", "H1", "H2", "H3", "H4", "H5"), start=date(2026, 11, 30))
    res = mf.run_test(bets, _grade_all(bets, final=170.0), date(2026, 12, 29), reps=300)
    for a in ("H1", "H2", "H3", "H4", "H5"):
        assert res["arms"][a]["pass"], a  # every over wins: ROI +90.9%, p 0
    lose = mf.run_test(bets, _grade_all(bets, final=140.0), date(2026, 12, 29), reps=300)
    assert lose["arms"]["H1"]["verdict"] == "FAIL"
    assert not lose["arms"]["H3"]["pass"]
    small = _many(4, 5, arms=("REF", "H1", "H3"), start=date(2026, 11, 30))
    res = mf.run_test(small, _grade_all(small, final=170.0), date(2026, 12, 3), reps=300)
    assert res["arms"]["H1"]["verdict"] == "inconclusive (underpowered)"  # n 20 < 150
    assert "Secondary" in mf.render_verdict(res)


def test_h3_counts_only_if_h1_roi_positive():
    bets = [
        b | {"line": 160.0, "best_line": 140.0}
        for b in _many(30, 15, arms=("REF", "H1", "H3"), start=date(2026, 11, 30))
    ]
    res = mf.run_test(bets, _grade_all(bets, final=150.0), date(2026, 12, 29), reps=300)
    assert res["arms"]["H3"]["roi"] > 0 and res["arms"]["H3"]["p_holm"] < mf.ALPHA
    assert res["arms"]["H1"]["roi"] < 0
    assert not res["arms"]["H3"]["pass"]


def test_status_text_has_no_roi_or_win_pct(tmp_path):
    from deepsports.analysis.momentum_forward_cli import status_text

    bets = _many(2, 3, arms=("REF", "H1", "H3"))
    for b in bets:
        b["best_book"] = "draftkings"
    infos = [{"day": d, "t_slot": "1900", "t_fallback": False, "ready": True, "frozen_ds": True,
              "frozen_mb": True, "mb_fresh": True, "status": "ok", "missing_slots": [],
              "has_0900": True, "counts": {"games": 5, "wh": 4, "all_inputs": 4}}
             for d in ("2026-11-24", "2026-11-25")]  # fmt: skip
    finals = {b["game_id"]: 160.0 for b in bets}
    closes = {b["game_id"]: 151.0 for b in bets}
    txt = status_text([], infos, bets, finals, closes, datetime(2026, 12, 1, tzinfo=UTC), tmp_path)
    assert "H1     6 /    6" in txt and "CLV +1.00" in txt
    low = txt.replace(str(tmp_path), "").replace("(no ROI / win % before then)", "").lower()
    assert "roi" not in low and "win" not in low
