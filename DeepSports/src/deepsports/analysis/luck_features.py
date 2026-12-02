"""Shooting-luck model features for every game of a league, in one pass (the `ncaab-v1.1luck`
shadow's inputs; backtest docs/results/2026-11-30-ncaab-luck-shadow-backtest.md).

Same definition as `shooting_luck.game_total_luck` (the F4 parlay input; that module is left
unchanged): each team's luck over its last 5 games before the game's ESPN date (US/Eastern), from
completed non-preseason games of the same season with both box scores, norms shrunk to the team's
previous season. Per game, both teams summed:
  luck_tot = home + away `shoot_luck_tot` (own 3s + opp 3s + own FTs + opp FTs)
  luck_3p  = the 3-point parts (own 3s + opp 3s)
  luck_ft  = the free-throw parts (own FTs + opp FTs)
A game where either team has < 5 such games gets no entry (the model's imputer fills NaN).
Only games already final count, so a scheduled game's value uses nothing after its tip-off.
Read-only on the warehouse.
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

import duckdb

from deepsports.analysis import shooting_luck as SL
from deepsports.analysis.et_v2_lines import ET, ts

LUCK_FEATURES = ["luck_tot", "luck_3p", "luck_ft"]

# Every team-game with both box scores (as shooting_luck.TEAM_SQL, all teams at once).
ALL_SQL = """
SELECT g.game_id, g.season_year, g.start_time_utc, g.home_team_id, g.away_team_id,
       h.fg3m, h.fg3a, h.ftm, h.fta, a.fg3m, a.fg3a, a.ftm, a.fta
FROM games g
JOIN team_game_stats h ON h.game_id = g.game_id AND h.team_id = g.home_team_id
JOIN team_game_stats a ON a.game_id = g.game_id AND a.team_id = g.away_team_id
WHERE g.league = ? AND g.completed AND g.season_type <> 1 AND g.home_score IS NOT NULL
  AND h.fg3a IS NOT NULL AND a.fg3a IS NOT NULL
ORDER BY g.start_time_utc, g.game_id
"""

TARGET_SQL = """
SELECT game_id, season_year, start_time_utc, home_team_id, away_team_id
FROM games WHERE league = ? AND start_time_utc IS NOT NULL
"""


def luck_parts(
    prior_games: Sequence[Mapping[str, Any]], prev: Mapping[str, float]
) -> dict[str, float] | None:
    """`shooting_luck.shoot_luck_tot` split into its 3-point and free-throw parts (same norms and
    window); None below 5 games. `p3 + ft` equals `shoot_luck_tot` up to float rounding."""
    if len(prior_games) < SL.MIN_GAMES:
        return None
    last5 = prior_games[-5:]

    def cum(k):
        return sum(g[k] for g in prior_games)

    def s(k):
        return sum(g[k] for g in last5)

    n3 = SL.rate(cum("f3m"), cum("f3a"), prev["f3"], SL.SHRINK_3PA)
    no3 = SL.rate(cum("o3m"), cum("o3a"), prev["o3"], SL.SHRINK_OPP3PA)
    nft = SL.rate(cum("ftm"), cum("fta"), prev["ft"], SL.SHRINK_FTA)
    noft = SL.rate(cum("oftm"), cum("ofta"), prev["oft"], SL.SHRINK_FTA * 2)
    p3 = (s("f3m") - n3 * s("f3a")) * 3 / 5 + (s("o3m") - no3 * s("o3a")) * 3 / 5
    ft = (s("ftm") - nft * s("fta")) / 5 + (s("oftm") - noft * s("ofta")) / 5
    return {"tot": p3 + ft, "p3": p3, "ft": ft}


def _team_games(rows: Sequence[Sequence[Any]]) -> dict[tuple[str, int], list[dict[str, Any]]]:
    """(team, season) -> that team's games in time order, own/opp stats as STAT_KEYS."""
    out: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for gid, sy, start, home, away, h3m, h3a, hftm, hfta, a3m, a3a, aftm, afta in rows:
        day = ts(start).astimezone(ET).date()
        hs = tuple(v or 0 for v in (h3m, h3a, hftm, hfta))
        as_ = tuple(v or 0 for v in (a3m, a3a, aftm, afta))
        for team, own, opp in ((home, hs, as_), (away, as_, hs)):
            out[(str(team), int(sy))].append(
                {
                    "game_id": str(gid),
                    "day": day,
                    **dict(zip(("f3m", "f3a", "ftm", "fta"), own, strict=True)),
                    **dict(zip(("o3m", "o3a", "oftm", "ofta"), opp, strict=True)),
                }
            )
    return out


def load_luck_features(
    con: duckdb.DuckDBPyConnection, league: str = "ncaab"
) -> dict[str, dict[str, float]]:
    """game_id -> {luck_tot, luck_3p, luck_ft} for every game of `league` (completed or
    scheduled) where both teams have >= 5 earlier games this season. Read-only queries."""
    games = _team_games(con.execute(ALL_SQL, [league]).fetchall())
    days = {k: [g["day"] for g in v] for k, v in games.items()}
    priors: dict[tuple[str, int], dict[str, float]] = {}
    cache: dict[tuple[str, int, Any], dict[str, float] | None] = {}

    def team(t: str, sy: int, d) -> dict[str, float] | None:
        key = (t, sy, d)
        if key not in cache:
            cur = games.get((t, sy), [])
            n = bisect.bisect_left(days.get((t, sy), []), d)  # games with ESPN date < d
            if (t, sy) not in priors:
                priors[(t, sy)] = SL.prior_rates(games.get((t, sy - 1), []), league)
            cache[key] = luck_parts(cur[:n], priors[(t, sy)])
        return cache[key]

    out: dict[str, dict[str, float]] = {}
    for gid, sy, start, home, away in con.execute(TARGET_SQL, [league]).fetchall():
        d = ts(start).astimezone(ET).date()
        a = team(str(home), int(sy), d)
        b = None if a is None else team(str(away), int(sy), d)
        if a is None or b is None:
            continue
        out[str(gid)] = {
            "luck_tot": a["tot"] + b["tot"],
            "luck_3p": a["p3"] + b["p3"],
            "luck_ft": a["ft"] + b["ft"],
        }
    return out


def attach_luck(
    rows: list[dict[str, Any]], feats: Mapping[str, Mapping[str, float]], names: Sequence[str]
) -> list[dict[str, Any]]:
    """Copies of `rows` (own `features` dict; inputs unchanged) with the luck features `names`
    added; games without a value get NaN (the imputer fills them)."""
    out = []
    for r in rows:
        f = feats.get(r["game_id"], {})
        out.append({**r, "features": {**r["features"], **{k: f.get(k, math.nan) for k in names}}})
    return out
