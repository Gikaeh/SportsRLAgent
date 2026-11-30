"""Home/away orientation of stored odds rows (pure). docs/DATA_MODEL.md, `odds_snapshots`.

ESPN sometimes swaps a neutral-site game's home and away after we captured its pregame lines
(56 college games in November 2026, some of them swapped back and forth). `odds_snapshots`
keeps every row's values (spread_home, moneylines, spread prices) on the game's CURRENT
`games.home_team_id`; `home_team_id` on the row records which team ESPN called home when the row
was captured. `Store` flips rows when a swap shows up; this module holds the pure pieces:

- `flip_values`: a row's values from the other team's view (totals unchanged).
- `capture_swapped`: for a legacy row (no `home_team_id`), whether ESPN's `details` ("LSU -6.5",
  favorite by abbreviation, orientation-free) contradicts the sign of `spread_home` under the
  game's current home/away, i.e. the row was captured with home and away the other way round.
- `infer_swapped`: the same per row of one game, filling rows without evidence (no details,
  pick'em) from the nearest row in time that has some.
- `as_of_final`: a final's scores in the orientation ESPN used at some earlier time (grading a
  pick whose `side` was chosen before a swap).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

FLIP_PAIRS = (("home_moneyline", "away_moneyline"), ("spread_home_price", "spread_away_price"))


def flip_values(row: Mapping[str, Any]) -> dict[str, Any]:
    """The row with spread_home negated and the home/away moneylines and spread prices swapped.
    `details`, totals and the capture stamp stay."""
    out = dict(row)
    if out.get("spread_home") is not None:
        out["spread_home"] = -out["spread_home"] or 0.0
    for a, b in FLIP_PAIRS:
        out[a], out[b] = row.get(b), row.get(a)
    return out


def favorite(details: str | None) -> str | None:
    """The abbreviation in an ESPN `details` string ("M-OH -1.5" -> "M-OH"), or None."""
    if not details or " " not in details.strip():
        return None
    fav, num = details.strip().rsplit(" ", 1)
    try:
        float(num)
    except ValueError:
        return None
    return fav


def capture_swapped(
    details: str | None, spread_home: float | None, home_abbr: str | None, away_abbr: str | None
) -> bool | None:
    """True when the row's spread sign says the other team is favored than `details` does
    (captured with home/away swapped), False when they agree, None without evidence."""
    fav = favorite(details)
    if fav is None or not spread_home or home_abbr == away_abbr:
        return None
    if fav == home_abbr:
        return spread_home > 0
    if fav == away_abbr:
        return spread_home < 0
    return None


def infer_swapped(evidence: Sequence[bool | None]) -> list[bool]:
    """Per row of one game, oldest first: the evidence where present, else the previous row's
    call, else the next one's, else False (no evidence at all: assume the current orientation)."""
    out: list[bool | None] = list(evidence)
    last = None
    for i, e in enumerate(out):
        if e is None:
            out[i] = last
        else:
            last = e
    nxt = None
    for i in range(len(out) - 1, -1, -1):
        if evidence[i] is not None:
            nxt = evidence[i]
        if out[i] is None:
            out[i] = nxt
    return [bool(x) for x in out]


def as_of_final(final: Mapping[str, Any], home_then: str | None) -> dict[str, Any]:
    """`final` (game_id, home_score, away_score, home_team_id, away_team_id) with the scores
    swapped when `home_then` (ESPN's home team at the earlier time) is the current away team.
    Adds `swapped`. A pick's `side` and line refer to the orientation at that time."""
    swapped = bool(
        home_then is not None
        and final.get("away_team_id") == home_then
        and final.get("home_team_id") != home_then
    )
    out = dict(final) | {"swapped": swapped}
    if swapped:
        out["home_score"], out["away_score"] = final.get("away_score"), final.get("home_score")
        out["home_team_id"], out["away_team_id"] = final.get("away_team_id"), home_then
    return out
