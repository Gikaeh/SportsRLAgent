"""Shooting luck of a game's two teams before tip-off (the F4 input of the parlay forward test).

Port of the shooting-luck part of the 2026-11-29 form study
(`reports/research/2026-11-29-parlay/form/form_lib.py`, sha256
ba7eb9c7f7af349b01fb8ddee4bd45b043504dabec0ff15cef2f3a8f86edd32c, `team_features` ->
`shoot_luck_tot`, with the inputs built as in that folder's `build.py`). Contract:
docs/results/2026-11-29-parlay-forward-preregistration.md (F4). Read-only on the warehouse.

A team's luck over its last 5 games, in points per game above a norm:
  own 3s:  (3PM - norm3 * 3PA) * 3 / 5      norm3  = season-to-date 3P%, shrunk 300 3PA to the prior
  opp 3s:  (o3PM - normo3 * o3PA) * 3 / 5   normo3 = 3P% allowed, shrunk 600 3PA
  own FTs: (FTM - normft * FTA) / 5         normft = FT%, shrunk 150 FTA
  opp FTs: (oFTM - normoft * oFTA) / 5      normoft = opponents' FT%, shrunk 300 FTA
`shoot_luck_tot` = the sum (luck that raised the game's total). The prior is the team's previous
season (games with box stats, n >= 10), else a league default. Games counted: same league and
season, completed, not preseason, both teams' box stats present (as `build.py`), ESPN date (US/
Eastern) before the game's date. A team with < 5 such games has no luck value.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from deepsports.analysis.et_v2_lines import ET, ts

LUCK_OVER_DISAGREE = 5.95  # discovery p80 of the game signal: an over "disagrees" at or above
LUCK_UNDER_DISAGREE = -4.20  # discovery p20: an under "disagrees" at or below
MIN_GAMES = 5
PRIOR_MIN_GAMES = 10
SHRINK_3PA = 300.0
SHRINK_OPP3PA = 600.0
SHRINK_FTA = 150.0
DEFAULT_PRIOR = {
    "nba": {"f3": 0.36, "o3": 0.36, "ft": 0.78, "oft": 0.78},
    "ncaab": {"f3": 0.34, "o3": 0.34, "ft": 0.71, "oft": 0.71},
}
STAT_KEYS = ("f3m", "f3a", "o3m", "o3a", "ftm", "fta", "oftm", "ofta")

GAME_SQL = """
SELECT league, season_year, start_time_utc, home_team_id, away_team_id
FROM games WHERE game_id = ?
"""

# Every game of `team` in seasons (S-1, S) with both box scores, as form/build.py selects them.
TEAM_SQL = """
SELECT g.game_id, g.season_year, g.start_time_utc, g.home_team_id = ? AS is_home,
       h.fg3m, h.fg3a, h.ftm, h.fta, a.fg3m, a.fg3a, a.ftm, a.fta
FROM games g
JOIN team_game_stats h ON h.game_id = g.game_id AND h.team_id = g.home_team_id
JOIN team_game_stats a ON a.game_id = g.game_id AND a.team_id = g.away_team_id
WHERE g.league = ? AND g.completed AND g.season_type <> 1 AND g.home_score IS NOT NULL
  AND h.fg3a IS NOT NULL AND a.fg3a IS NOT NULL
  AND g.season_year IN (?, ?) AND ? IN (g.home_team_id, g.away_team_id)
ORDER BY g.start_time_utc, g.game_id
"""


def rate(made: float, att: float, prior: float, k: float) -> float:
    return (made + k * prior) / (att + k)


def prior_rates(prev_games: Sequence[Mapping[str, Any]], league: str) -> dict[str, float]:
    """Norm priors from the team's previous-season games (league default below 10 games)."""
    if len(prev_games) < PRIOR_MIN_GAMES:
        return dict(DEFAULT_PRIOR[league])
    s = {k: sum(g[k] or 0 for g in prev_games) for k in STAT_KEYS}
    return {
        "f3": s["f3m"] / s["f3a"],
        "o3": s["o3m"] / s["o3a"],
        "ft": s["ftm"] / s["fta"],
        "oft": s["oftm"] / s["ofta"],
    }


def shoot_luck_tot(prior_games: Sequence[Mapping[str, Any]], prev: Mapping[str, float]):
    """form_lib.team_features(...)["shoot_luck_tot"]: `prior_games` = this team's completed games
    of the season so far, in order (dicts with STAT_KEYS); None below 5 games."""
    n = len(prior_games)
    if n < MIN_GAMES:
        return None
    last5 = prior_games[-5:]

    def cum(k):
        return sum(g[k] for g in prior_games)

    def s(k):
        return sum(g[k] for g in last5)

    n3 = rate(cum("f3m"), cum("f3a"), prev["f3"], SHRINK_3PA)
    no3 = rate(cum("o3m"), cum("o3a"), prev["o3"], SHRINK_OPP3PA)
    nft = rate(cum("ftm"), cum("fta"), prev["ft"], SHRINK_FTA)
    noft = rate(cum("oftm"), cum("ofta"), prev["oft"], SHRINK_FTA * 2)
    off3 = (s("f3m") - n3 * s("f3a")) * 3 / 5
    def3 = (s("o3m") - no3 * s("o3a")) * 3 / 5
    ft = (s("ftm") - nft * s("fta")) / 5
    oft = (s("oftm") - noft * s("ofta")) / 5
    return off3 + ft + def3 + oft


def _team_rows(rows: Sequence[Sequence[Any]]) -> list[dict[str, Any]]:
    out = []
    for gid, sy, start, is_home, h3m, h3a, hftm, hfta, a3m, a3a, aftm, afta in rows:
        own, opp = ((h3m, h3a, hftm, hfta), (a3m, a3a, aftm, afta))[:: 1 if is_home else -1]
        out.append(
            {
                "game_id": str(gid),
                "season_year": int(sy),
                "day": ts(start).astimezone(ET).date(),
                **dict(zip(("f3m", "f3a", "ftm", "fta"), (v or 0 for v in own), strict=True)),
                **dict(zip(("o3m", "o3a", "oftm", "ofta"), (v or 0 for v in opp), strict=True)),
            }
        )
    return out


def team_luck(con, league: str, team_id: str, season_year: int, before: date) -> float | None:
    """`shoot_luck_tot` of one team from its games of `season_year` with ESPN date < `before`."""
    rows = con.execute(
        TEAM_SQL, [team_id, league, season_year - 1, season_year, team_id]
    ).fetchall()
    games = _team_rows(rows)
    prev = [g for g in games if g["season_year"] == season_year - 1]
    cur = [g for g in games if g["season_year"] == season_year and g["day"] < before]
    return shoot_luck_tot(cur, prior_rates(prev, league))


def game_total_luck(con, game_id: str) -> float | None:
    """Home + away `shoot_luck_tot` from games final before this game's ESPN date; None if the
    game is unknown or either team has < 5 games."""
    row = con.execute(GAME_SQL, [str(game_id)]).fetchone()
    if row is None:
        return None
    league, sy, start, home, away = row
    start = ts(start)
    if start is None or league not in DEFAULT_PRIOR:
        return None
    d = start.astimezone(ET).date()
    a = team_luck(con, league, str(home), int(sy), d)
    if a is None:
        return None
    b = team_luck(con, league, str(away), int(sy), d)
    return None if b is None else a + b


def luck_disagrees(side: str, luck: float | None) -> bool:
    """An over with luck >= +5.95 or an under with luck <= -4.20; False when luck is None."""
    if luck is None:
        return False
    if side == "over":
        return luck >= LUCK_OVER_DISAGREE
    if side == "under":
        return luck <= LUCK_UNDER_DISAGREE
    return False
