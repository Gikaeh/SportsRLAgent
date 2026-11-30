"""Match book screenshot lines (Circa, William Hill) to warehouse games by team names. Pure,
apart from `load_candidates`, `game_teams` and `reorient_payload` (read-only warehouse opens).

Two guards keep spreads on the matched ESPN game's home/away: `check_spreads` (at match time:
pairs must mirror, and a home spread that looks sign-flipped against ESPN's DraftKings line is
dropped with its moneyline) and `reorient` (at read time: ESPN can swap a neutral-site game's
home and away after the match, so stored lines are re-matched by their team names).

Circa's rotation numbers aren't in the warehouse, so they can't name a game by themselves. They
group the board instead: a game's two teams share the rotation pair (2k-1, 2k), so every line of
that pair gets the game matched for any of them.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from typing import Any

from deepsports import config

_TOKEN_MAP = {
    "STATE": "ST",
    "SAINT": "ST",
    "UNIVERSITY": "U",
    "UNIV": "U",
    "MOUNT": "MT",
    "FORT": "FT",
    "INTERNATIONAL": "INTL",
}
_FIRST_TOKEN = {
    "N": "NORTH",
    "S": "SOUTH",
    "E": "EAST",
    "W": "WEST",
    "C": "CENTRAL",
    "NE": "NORTHEAST",
    "NW": "NORTHWEST",
    "SE": "SOUTHEAST",
    "SW": "SOUTHWEST",
}


# Book shorthands that can't be derived word by word (keys and values are `norm` forms).
_BOOK_ALIASES = {
    "JAX ST": "JACKSONVILLE ST",
    "MID TENN ST": "MIDDLE TENNESSEE",
    "MIDDLE TENN ST": "MIDDLE TENNESSEE",
    "SOUTH HOUSTON ST": "SAM HOUSTON",  # "S HOUSTON ST" after the first-token rule
    "SAM HOUSTON ST": "SAM HOUSTON",
    "SOUTHERN METHODIST": "SMU",
    "CONNECTICUT": "UCONN",
    "LOUISIANA ST": "LSU",
    "VIRGINIA COMMONWEALTH": "VCU",
}


def norm(name: str) -> str:
    # Drop accents first (San José State -> SAN JOSE ST), else the é splits the word.
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Z0-9 ]", " ", name.upper().replace("&", " ").replace("'", ""))
    toks = s.split()
    if toks and toks[0] in _FIRST_TOKEN and len(toks) > 1:
        toks[0] = _FIRST_TOKEN[toks[0]]
    return " ".join(_TOKEN_MAP.get(t, t) for t in toks)


def _aliases(team: dict) -> set[str]:
    out = set()
    for key in ("abbr", "display_name", "location", "name"):
        v = team.get(key)
        if v:
            out.add(norm(v))
    loc, nm = team.get("location") or "", team.get("name") or ""
    if loc.upper() == "LOS ANGELES" and nm:
        out.add(norm(f"LA {nm}"))
    if team.get("abbr") and nm:
        out.add(norm(f"{team['abbr']} {nm}"))
    out.discard("")
    return out


def _subseq(short: str, word: str) -> bool:
    it = iter(word)
    return all(ch in it for ch in short)


def abbrev_match(c: str, a: str) -> bool:
    """Word-by-word shorthand of an alias, same number of words, each word equal or a shortening
    that starts with the same letter: BOWLING GRN ~ BOWLING GREEN, WILL MARY ~ WILLIAM MARY,
    NO IOWA ~ NORTHERN IOWA, CAL BAPTIST ~ CALIFORNIA BAPTIST."""
    cw, aw = c.split(), a.split()
    if len(cw) != len(aw) or c == a:
        return False
    return all(
        x == y or (len(x) >= 2 and x[0] == y[0] and len(x) < len(y) and _subseq(x, y))
        for x, y in zip(cw, aw, strict=True)
    )


def side_score(circa: str, team: dict) -> float:
    """2 = an alias matches exactly, 1 = close (prefix, word shorthand or fuzzy), 0 = no match."""
    c = norm(circa)
    c = _BOOK_ALIASES.get(c, c)
    aliases = _aliases(team)
    if c in aliases:
        return 2.0
    best = 0.0
    for a in aliases:
        if (
            len(c) >= 4
            and (a.startswith(c + " ") or c.startswith(a + " "))
            or abbrev_match(c, a)
            or difflib.SequenceMatcher(None, c, a).ratio() >= 0.86
        ):
            best = max(best, 1.0)
    return best


def match_game(away: str, home: str, candidates: list[dict], league: str | None = None):
    """(game, swapped) for the one best candidate where both names match, else (None, False).
    `swapped` means Circa's away/home is the warehouse's home/away."""
    scored = []
    for g in candidates:
        if league and g["league"] != league:
            continue
        straight = (side_score(away, g["away"]), side_score(home, g["home"]))
        flipped = (side_score(away, g["home"]), side_score(home, g["away"]))
        for pair, swapped in ((straight, False), (flipped, True)):
            if min(pair) > 0:
                scored.append((sum(pair), swapped, g))
    if not scored:
        return None, False
    scored.sort(key=lambda t: -t[0])
    if len(scored) > 1 and scored[1][0] == scored[0][0] and scored[1][2] is not scored[0][2]:
        return None, False  # ambiguous
    return scored[0][2], scored[0][1]


def _rot_pair(rot: str | None) -> int | None:
    return (int(rot) + 1) // 2 if rot else None


_FLIP = {"home": "away", "away": "home", "over": "over", "under": "under"}


def match_lines(lines: list[dict], candidates: list[dict]) -> list[dict]:
    """Fill game_id and league; orient away/home (and the side) to the warehouse game."""
    by_names: dict[tuple, tuple] = {}
    by_rot: dict[int, tuple] = {}
    for ln in lines:
        key = (ln["away"], ln["home"], ln["league"])
        if key not in by_names:
            by_names[key] = match_game(ln["away"], ln["home"], candidates, ln["league"])
        rp = _rot_pair(ln["rotation"])
        if by_names[key][0] is not None and rp is not None:
            by_rot.setdefault(rp, by_names[key])
    out = []
    for ln in lines:
        ln = dict(ln)
        game, swapped = by_names[(ln["away"], ln["home"], ln["league"])]
        if game is None and ln["rotation"]:
            hit = by_rot.get(_rot_pair(ln["rotation"]))
            if hit is not None:
                game, swapped = hit  # same rotation pair as a matched line: same game
        if game is not None:
            ln["game_id"], ln["league"] = game["game_id"], game["league"]
            if swapped:
                ln["away"], ln["home"] = ln["home"], ln["away"]
                ln["side"] = _FLIP[ln["side"]]
        out.append(ln)
    return out


# A book's home spread is taken as sign-flipped when the favorites differ, the mirrored number is
# closer to ESPN's DraftKings line, and the gap is at least this many points.
FLIP_MARGIN = 5.0


def flipped_vs_ref(home_line: float | None, ref: float | None) -> bool:
    if home_line is None or ref is None:
        return False
    gap = abs(home_line - ref)
    return gap >= FLIP_MARGIN and abs(home_line + ref) < gap


# A moneyline names a favorite when the two sides' implied probabilities differ by this much.
ML_GAP = 0.05


def _implied(price: int) -> float:
    return -price / (-price + 100) if price < 0 else 100 / (price + 100)


def ml_home_favored(home_price: int | None, away_price: int | None) -> bool | None:
    """True / False when the same book's moneyline clearly favors home / away, else None."""
    if home_price is None or away_price is None:
        return None
    d = _implied(home_price) - _implied(away_price)
    return None if abs(d) < ML_GAP else d > 0


def check_spreads(lines: list[dict], games: dict[str, dict]) -> tuple[list[dict], list[str]]:
    """(kept lines, problems). Per matched game: a spread pair that doesn't mirror is dropped, and
    so is one whose favorite contradicts the same book's moneyline; a home spread that looks
    sign-flipped against the game's `ref_spread_home` (`flipped_vs_ref`) drops that game's spread
    and moneyline lines, since both rest on the same home/away call. Totals always stay."""
    spreads: dict[str, dict[str, float]] = {}
    mls: dict[str, dict[str, int]] = {}
    for ln in lines:
        if ln.get("game_id") and ln["market"] in ("spread", "moneyline"):
            into = spreads if ln["market"] == "spread" else mls
            val = ln["line"] if ln["market"] == "spread" else ln["price"]
            into.setdefault(str(ln["game_id"]), {})[ln["side"]] = val
    drop: dict[str, tuple[str, ...]] = {}
    problems = []
    for gid, sp in spreads.items():
        home, away = sp.get("home"), sp.get("away")
        if home is not None and away is not None and home != -away:
            drop[gid] = ("spread",)
            problems.append(f"dropped spread pair {gid}: {home:+g} / {away:+g} don't mirror")
            continue
        if home is None and away is not None:
            home = -away
        ml = mls.get(gid) or {}
        fav = ml_home_favored(ml.get("home"), ml.get("away"))
        if home and fav is not None and (home < 0) != fav:
            drop[gid] = ("spread",)
            problems.append(f"dropped spread {gid}: home {home:+g} but the moneyline favors "
                            f"{'home' if fav else 'away'}")  # fmt: skip
            continue
        ref = (games.get(gid) or {}).get("ref_spread_home")
        if flipped_vs_ref(home, ref):
            drop[gid] = ("spread", "moneyline")
            problems.append(f"dropped spread + moneyline {gid}: home {home:+g} vs DraftKings "
                            f"{ref:+g}, looks home/away flipped")  # fmt: skip
    kept = [q for q in lines if q["market"] not in drop.get(str(q.get("game_id")), ())]
    return kept, problems


def reorient(lines: list, games: dict[str, dict]) -> tuple[list, int]:
    """(lines oriented to each game's CURRENT home/away, lines flipped). ESPN sometimes swaps a
    neutral-site game's home and away after the lines were matched (seen from the night before to
    after the final). A stored line keeps its team names, so when those now match the warehouse
    game the other way round, its names and side are flipped; line and price stay (they are from
    the side's view). `games`: game_id -> {"home", "away"} team dicts (`game_teams`)."""
    out, n = [], 0
    for ln in lines:
        gid = ln.get("game_id") if isinstance(ln, dict) else None
        g = games.get(str(gid)) if gid else None
        if g is not None and ln.get("away") and ln.get("home"):
            hit, swapped = match_game(str(ln["away"]), str(ln["home"]), [g])
            if hit is not None and swapped:
                ln = {**ln, "away": ln["home"], "home": ln["away"],
                      "side": _FLIP.get(ln.get("side"), ln.get("side"))}  # fmt: skip
                n += 1
        out.append(ln)
    return out, n


def window(day: date) -> tuple[datetime, datetime]:
    """Today + tomorrow, local time."""
    start = datetime.combine(day, time(0), config.LOCAL_TZ)
    return start, start + timedelta(days=2)


# The latest pregame ESPN `details` ("LSU -6.5") names the favorite by abbreviation, so it says
# who is favored even when ESPN later swaps a neutral-site game's home and away.
CANDIDATES_SQL = """
    SELECT g.game_id, g.league, g.start_time_utc,
           h.abbreviation, h.display_name, h.location, h.name,
           a.abbreviation, a.display_name, a.location, a.name,
           (SELECT o.details FROM odds_snapshots o
             WHERE o.game_id = g.game_id AND o.source = 'pregame' AND o.details IS NOT NULL
             ORDER BY o.captured_at DESC LIMIT 1) AS ref_details
    FROM games g
    JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
    JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
    WHERE g.state = 'pre' AND g.start_time_utc >= ? AND g.start_time_utc < ?
    ORDER BY g.start_time_utc, g.game_id
"""

_KEYS = ("abbr", "display_name", "location", "name")


def ref_home_spread(details: str | None, home_abbr: str | None, away_abbr: str | None):
    """The home team's spread from an ESPN `details` string ("LSU -6.5", "M-OH -1.5"), or None
    when the favorite isn't one of the two abbreviations or the format is something else."""
    if not details or " " not in details.strip():
        return None
    fav, num = details.strip().rsplit(" ", 1)
    try:
        n = abs(float(num))
    except ValueError:
        return None
    if fav == home_abbr:
        return -n
    if fav == away_abbr:
        return n
    return None


def candidates_from_rows(rows: list[tuple]) -> list[dict[str, Any]]:
    """`CANDIDATES_SQL` rows -> candidate games. `ref_spread_home` (None when unknown) is ESPN's
    DraftKings home spread for `check_spreads`; the trailing details column is optional."""
    out = []
    for gid, lg, start, *rest in rows:
        h = dict(zip(_KEYS, rest[:4], strict=True))
        a = dict(zip(_KEYS, rest[4:8], strict=True))
        ref = ref_home_spread(rest[8], h["abbr"], a["abbr"]) if len(rest) > 8 else None
        out.append({"game_id": gid, "league": lg, "start_time_utc": start, "home": h, "away": a,
                    "ref_spread_home": ref})  # fmt: skip
    return out


def load_candidates(day: date, lock_wait: float = 20.0, db_path=None) -> list[dict[str, Any]]:
    """Not-started games today + tomorrow (local), both leagues. A brief read-only open that waits
    up to 20 s for a writer's lock (the 300 s script cap > Claude's 240 s + this). Raises duckdb
    errors to the caller, which keeps the lines with game_id null."""
    from deepsports.store import Store

    start, end = window(day)
    db = Store(db_path or config.DB_PATH, read_only=True, lock_wait=lock_wait)
    try:
        return candidates_from_rows(db.con.execute(CANDIDATES_SQL, [start, end]).fetchall())
    finally:
        db.close()


GAME_TEAMS_SQL = """
    SELECT g.game_id, g.league, h.abbreviation, h.display_name, h.location, h.name,
           a.abbreviation, a.display_name, a.location, a.name
    FROM games g
    JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
    JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
    WHERE list_contains(?::VARCHAR[], g.game_id)
"""


def game_teams(con, game_ids) -> dict[str, dict]:
    """game_id -> {"game_id", "league", "home", "away"} for `reorient`, as the warehouse has it."""
    out = {}
    for gid, lg, *t in con.execute(GAME_TEAMS_SQL, [sorted(set(game_ids))]).fetchall():
        h, a = dict(zip(_KEYS, t[:4], strict=True)), dict(zip(_KEYS, t[4:], strict=True))
        out[str(gid)] = {"game_id": gid, "league": lg, "home": h, "away": a}
    return out


def reorient_payload(data: dict | None, con=None, lock_wait: float = 5.0, db_path=None):
    """A lines payload (screenshots or `books grab`) with its lines re-oriented to the warehouse's
    current home/away (`reorient`), then `check_spreads` (without the DraftKings reference) so
    a stored spread that contradicts its own moneyline or doesn't mirror is dropped. Adds
    `"reoriented"` and `"dropped"` counts. Readers that pair a stored `side` with a warehouse game
    call this. Best effort: without a warehouse (locked, missing) the payload comes back
    unchanged. Read-only; pass `con` to reuse an open one."""
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        return data
    ids = {str(q["game_id"]) for q in data["lines"] if isinstance(q, dict) and q.get("game_id")}
    if not ids:
        return data
    try:
        if con is not None:
            games = game_teams(con, ids)
        else:
            from deepsports.store import Store

            db = Store(db_path or config.DB_PATH, read_only=True, lock_wait=lock_wait)
            try:
                games = game_teams(db.con, ids)
            finally:
                db.close()
    except Exception:  # warehouse busy or missing: keep the stored orientation
        return data
    lines, n = reorient(data["lines"], games)
    ok = [q for q in lines if isinstance(q, dict) and q.get("market")]
    kept, bad = check_spreads(ok, games)  # stored before the 2026-11-29 checks existed
    return {**data, "lines": kept, "reoriented": n, "dropped": len(ok) - len(kept)}
