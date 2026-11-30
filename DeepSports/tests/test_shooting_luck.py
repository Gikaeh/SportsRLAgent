"""Shooting luck (parlay forward test F4) reproduces the research code.

`tests/fixtures/research/form_lib_2026_11_29.py.txt` is a byte-for-byte copy of
reports/research/2026-11-29-parlay/form/form_lib.py (the pre-registered sha256, checked below;
stored as .txt so ruff never reformats it). The reference driver below follows that folder's
build.py (row filter, previous-season priors, strictly earlier games). On 2026-11-29 the port also
matched the research output `games_ncaab.json` exactly on 400 sampled real games (291 with a value).
"""

from __future__ import annotations

import hashlib
import importlib.util
import random
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

from deepsports.analysis import shooting_luck as sl
from deepsports.store import Store

FORM_LIB = Path(__file__).parent / "fixtures" / "research" / "form_lib_2026_11_29.py.txt"
FORM_LIB_SHA = "ba7eb9c7f7af349b01fb8ddee4bd45b043504dabec0ff15cef2f3a8f86edd32c"
DEFAULT = {  # build.py's DEFAULT
    "nba": {"f3": 0.36, "o3": 0.36, "ft": 0.78, "oft": 0.78, "tov": 13.5, "otov": 13.5},
    "ncaab": {"f3": 0.34, "o3": 0.34, "ft": 0.71, "oft": 0.71, "tov": 12.5, "otov": 12.5},
}


def form_lib():
    loader = SourceFileLoader("form_lib_2026_11_29", str(FORM_LIB))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_vendored_copy_is_the_preregistered_file():
    assert hashlib.sha256(FORM_LIB.read_bytes()).hexdigest() == FORM_LIB_SHA


def build_fixture(league: str = "ncaab"):
    """Two seasons of random games among 6 teams, plus rows the filter must drop."""
    rnd = random.Random(7)
    store = Store(":memory:")
    con = store.con
    now = datetime(2026, 11, 29, tzinfo=UTC)
    teams = [f"T{i}" for i in range(6)]
    for t in teams:
        con.execute(
            "INSERT INTO teams (team_id, league, abbreviation, display_name, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            [t, league, t, t, now],
        )
    gid = 0
    starts = {
        2026: datetime(2025, 11, 5, 23, tzinfo=UTC),
        2027: datetime(2026, 11, 4, 23, tzinfo=UTC),
    }
    for season, start in starts.items():
        for day in range(40):
            order = teams[:]
            rnd.shuffle(order)
            for k in range(0, 6, 2):
                gid += 1
                h, a = order[k], order[k + 1]
                st = start + timedelta(days=day, minutes=30 * k)
                stype, completed, null3 = 2, True, False
                if day == 0 and k == 0:
                    stype = 1  # preseason: dropped
                if season == 2027 and day == 39:
                    completed = False  # not final yet
                if day == 10 and k == 2:
                    null3 = True  # no box: dropped
                hs, as_ = rnd.randint(55, 95), rnd.randint(55, 95)
                con.execute(
                    "INSERT INTO games (game_id, league, season_year, season_type, start_time_utc,"
                    " status, state, completed, home_team_id, away_team_id, home_score,"
                    " away_score, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [str(gid), league, season, stype, st,
                     "STATUS_FINAL" if completed else "STATUS_SCHEDULED",
                     "post" if completed else "pre", completed, h, a,
                     hs if completed else None, as_ if completed else None, now],
                )  # fmt: skip
                if not completed:
                    continue
                for t in (h, a):
                    f3a = rnd.randint(12, 32)
                    fta = rnd.randint(8, 30)
                    con.execute(
                        "INSERT INTO team_game_stats (game_id, team_id, fg3m, fg3a, ftm, fta,"
                        " tov, updated_at, league) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [str(gid), t, rnd.randint(2, f3a), None if null3 else f3a,
                         rnd.randint(3, fta), fta, rnd.randint(6, 18), now, league],
                    )  # fmt: skip
    return store


def reference_luck(con, league: str = "ncaab") -> dict[str, float | None]:
    """build.py's loop with form_lib.team_features: game_id -> home + away shoot_luck_tot."""
    F = form_lib()
    rows = con.execute(
        """
        SELECT g.game_id, g.season_year, g.home_team_id, g.away_team_id, g.home_score,
               g.away_score, h.fg3m, h.fg3a, h.ftm, h.fta, h.tov, a.fg3m, a.fg3a, a.ftm, a.fta,
               a.tov
        FROM games g
        JOIN team_game_stats h ON h.game_id=g.game_id AND h.team_id=g.home_team_id
        JOIN team_game_stats a ON a.game_id=g.game_id AND a.team_id=g.away_team_id
        WHERE g.league=? AND g.completed AND g.season_type <> 1
          AND g.home_score IS NOT NULL AND h.fg3a IS NOT NULL AND a.fg3a IS NOT NULL
        ORDER BY g.start_time_utc, g.game_id
        """,
        [league],
    ).fetchall()
    season_tot = defaultdict(lambda: defaultdict(float))
    for (
        _gid,
        sy,
        hid,
        aid,
        _hs,
        _as,
        h3m,
        h3a,
        hftm,
        hfta,
        htov,
        a3m,
        a3a,
        aftm,
        afta,
        atov,
    ) in rows:
        for tm, own, opp in (
            (hid, (h3m, h3a, hftm, hfta, htov), (a3m, a3a, aftm, afta, atov)),
            (aid, (a3m, a3a, aftm, afta, atov), (h3m, h3a, hftm, hfta, htov)),
        ):
            d = season_tot[(sy, tm)]
            for k, v in zip(("f3m", "f3a", "ftm", "fta", "tov"), own, strict=True):
                d[k] += v or 0
            for k, v in zip(("o3m", "o3a", "oftm", "ofta", "otov"), opp, strict=True):
                d[k] += v or 0
            d["n"] += 1

    def prev_rates(sy, tm):
        d = season_tot.get((sy - 1, tm))
        if not d or d["n"] < 10:
            return DEFAULT[league]
        return {"f3": d["f3m"] / d["f3a"], "o3": d["o3m"] / d["o3a"], "ft": d["ftm"] / d["fta"],
                "oft": d["oftm"] / d["ofta"], "tov": d["tov"] / d["n"],
                "otov": d["otov"] / d["n"]}  # fmt: skip

    hist = defaultdict(list)
    out = {}
    for gid, sy, hid, aid, hs, as_, h3m, h3a, hftm, hfta, htov, a3m, a3a, aftm, afta, atov in rows:
        fh = F.team_features(hist[(sy, hid)], prev_rates(sy, hid), league)
        fa = F.team_features(hist[(sy, aid)], prev_rates(sy, aid), league)
        a, b = fh.get("shoot_luck_tot"), fa.get("shoot_luck_tot")
        out[str(gid)] = None if a is None or b is None else a + b
        common = dict(ot=False, cover=None, tres=None)
        hist[(sy, hid)].append(dict(pts=hs, opp=as_, f3m=h3m, f3a=h3a, o3m=a3m, o3a=a3a,
                                    ftm=hftm, fta=hfta, oftm=aftm, ofta=afta, tov=htov or 0,
                                    otov=atov or 0, **common))  # fmt: skip
        hist[(sy, aid)].append(dict(pts=as_, opp=hs, f3m=a3m, f3a=a3a, o3m=h3m, o3a=h3a,
                                    ftm=aftm, fta=afta, oftm=hftm, ofta=hfta, tov=atov or 0,
                                    otov=htov or 0, **common))  # fmt: skip
    return out


@pytest.mark.parametrize("league", ["ncaab", "nba"])
def test_game_total_luck_matches_form_lib(league):
    store = build_fixture(league)
    try:
        ref = reference_luck(store.con, league)
        assert len(ref) > 150
        valued = 0
        for gid, want in ref.items():
            got = sl.game_total_luck(store.con, gid)
            if want is None:
                assert got is None, gid
            else:
                valued += 1
                assert got == pytest.approx(want, abs=1e-9), gid
        assert valued > 100
        # the unfinished game also gets a value (it is scored from games before its date)
        last = store.con.execute("SELECT game_id FROM games WHERE NOT completed").fetchone()[0]
        assert sl.game_total_luck(store.con, last) is not None
        assert sl.game_total_luck(store.con, "no-such-game") is None
    finally:
        store.close()


def test_luck_uses_only_games_before_the_date():
    store = build_fixture()
    try:
        con = store.con
        gid, home = con.execute(
            "SELECT game_id, home_team_id FROM games WHERE season_year = 2027 AND completed"
            " ORDER BY start_time_utc DESC LIMIT 1"
        ).fetchone()
        before = sl.game_total_luck(con, gid)
        # a box score of this very game must not move the value
        con.execute("UPDATE team_game_stats SET fg3m = 0 WHERE game_id = ?", [gid])
        assert sl.game_total_luck(con, gid) == pytest.approx(before, abs=1e-12)
    finally:
        store.close()


def test_fewer_than_five_games_is_undefined():
    store = build_fixture()
    try:
        early = store.con.execute(
            "SELECT game_id FROM games WHERE season_year = 2027 ORDER BY start_time_utc LIMIT 3"
        ).fetchall()
        assert all(sl.game_total_luck(store.con, g) is None for (g,) in early)
    finally:
        store.close()


def test_luck_disagrees_cuts():
    assert sl.LUCK_OVER_DISAGREE == 5.95 and sl.LUCK_UNDER_DISAGREE == -4.20
    assert sl.luck_disagrees("over", 5.95) and not sl.luck_disagrees("over", 5.94)
    assert sl.luck_disagrees("under", -4.20) and not sl.luck_disagrees("under", -4.19)
    assert not sl.luck_disagrees("over", -10) and not sl.luck_disagrees("under", 10)
    assert not sl.luck_disagrees("over", None) and not sl.luck_disagrees("under", None)
