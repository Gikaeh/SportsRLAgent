"""To The Moon, parlay helper: a short watch-only note posted after the 21:00 lotto card.

Owner-approved 2026-11-29 (root docs/DECISIONS.md). It lists, for tomorrow's college games, the
parlay-leg ideas from the 2026-11-29 parlay investigation (`docs/results/2026-11-29-parlay-*.md`),
each with its evidence level:
1. altitude overs (venue >= 1,200 m; solid in history, forward test F1 in
   `2026-11-29-parlay-forward-preregistration.md`), with WH's night-before total if known;
2. et-v1 legs whose shooting luck disagrees (lead, F4), only when
   `deepsports.analysis.shooting_luck` is installed;
3. cheap padding legs: college moneyline favorites at -1000 or shorter (market behavior: about
   -1% per leg, lowers the house edge, not an edge), only when the night-before file has them;
4. fixed rules of thumb.
These are ideas, not bets: nothing here sizes, places or logs a bet (root AGENTS.md rule 1), and
nothing is written anywhere. `build` and `render` are pure; the CLI (`deepsports moon helper`)
reads the files and one brief read-only warehouse open.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from deepsports.moon.lotto import _local_tip

ALT_MIN_M = 1200  # F1's rule
ALT_HIGH_M = 1500  # F1 secondary: >= 1,500 m
PAD_MAX_PRICE = -1000  # moneyline favorites at -1000 or shorter
DISCORD_LIMIT = 1900  # under Discord's 2,000 characters, with room for the embed title
SPLIT = "<<<split>>>"  # line between Discord parts in `--format discord` output

RULES_OF_THUMB = [
    "No boost: singles beat parlays. A profit boost: a 2-leg ticket.",
    "College 20+ spreads: pair fav + over or dog + under (they move together).",
    "Avoid favorites of 12-25 and big ML dogs (the worst-priced legs).",
]


def names_map(*payloads: Mapping[str, Any] | None) -> dict[str, tuple[str, str]]:
    """game_id -> (away, home) as the book shows them; earlier payloads win (pass the WH
    screenshot lines first, then the Caesars early grab)."""
    out: dict[str, tuple[str, str]] = {}
    for p in payloads:
        for x in (p or {}).get("lines", []) or []:
            if isinstance(x, Mapping) and x.get("game_id") and x.get("away") and x.get("home"):
                out.setdefault(str(x["game_id"]), (str(x["away"]), str(x["home"])))
    return out


def _line(lines: Mapping[str, Any] | None, gid: str, market: str, side: str) -> dict | None:
    for x in (lines or {}).get("lines", []) or []:
        if (
            isinstance(x, Mapping)
            and str(x.get("game_id")) == gid
            and x.get("market") == market
            and x.get("side") == side
        ):
            return dict(x)
    return None


def _tip_key(g: Mapping[str, Any]) -> tuple[str, str]:
    t = g.get("tip_utc")
    t = t.isoformat() if isinstance(t, datetime) else str(t or "")
    try:
        t = datetime.fromisoformat(t).timestamp()
        t = f"{t:015.1f}"
    except ValueError:
        pass
    return (t, str(g.get("game_id")))


def _tip(t: Any) -> str:
    return _local_tip(t.isoformat() if isinstance(t, datetime) else t)


def build(
    game_date: str,
    games: Sequence[Mapping[str, Any]],
    *,
    lines: Mapping[str, Any] | None = None,
    names: Mapping[str, tuple[str, str]] | None = None,
    et_legs: Sequence[Mapping[str, Any]] = (),
    luck: Mapping[str, tuple[float | None, bool]] | None = None,
) -> dict[str, Any]:
    """The helper's content as data.

    games: tomorrow's college games, each {game_id, tip_utc, away, home (full names), away_d1,
      home_d1, venue, elevation_m, away_home_elev_m, home_home_elev_m}.
    lines: the night-before WH lines (screenshots merged over the Caesars feed), or None.
    names: game_id -> (away, home) app names (`names_map`); falls back to the full names.
    et_legs: `lotto.legs_for(...)` for the date (rank = the lotto card's rank).
    luck: game_id -> (luck, disagrees) for the et-v1 legs, or None when the shooting-luck
      module is unavailable (item 2 is left out).
    """
    names = names or {}
    by_id = {str(g["game_id"]): g for g in games}

    def who(gid: str, g: Mapping[str, Any] | None = None) -> tuple[str, str]:
        if gid in names:
            return names[gid]
        g = by_id.get(gid) or g or {}
        return (str(g.get("away") or "?"), str(g.get("home") or "?"))

    altitude = []
    for g in sorted(games, key=_tip_key):
        elev = g.get("elevation_m")
        if elev is None or elev < ALT_MIN_M or not (g.get("away_d1") and g.get("home_d1")):
            continue
        gid = str(g["game_id"])
        over = _line(lines, gid, "total", "over")
        both = all((g.get(k) or 0) >= ALT_MIN_M for k in ("away_home_elev_m", "home_home_elev_m"))
        altitude.append({
            "game_id": gid, "teams": who(gid, g), "tip_utc": g.get("tip_utc"),
            "venue": g.get("venue"), "elevation_m": int(elev), "high": elev >= ALT_HIGH_M,
            "both_altitude": both,
            "total": None if over is None or over.get("line") is None else float(over["line"]),
            "price": None if over is None else over.get("price"),
        })  # fmt: skip

    luck_items = None
    if luck is not None:
        luck_items = {"checked": 0, "unknown": 0, "disagree": []}
        for lg in sorted(et_legs, key=_tip_key):
            gid = str(lg["game_id"])
            value, disagrees = luck.get(gid, (None, False))
            if value is None:
                luck_items["unknown"] += 1
                continue
            luck_items["checked"] += 1
            if disagrees:
                luck_items["disagree"].append({
                    "game_id": gid, "rank": lg.get("rank"), "teams": who(gid, lg),
                    "tip_utc": (by_id.get(gid) or lg).get("tip_utc"), "side": lg["side"],
                    "line": lg["line"],
                    "luck": round(float(value), 1),
                })  # fmt: skip

    padding = None
    ml = [
        x
        for x in (lines or {}).get("lines", []) or []
        if isinstance(x, Mapping) and x.get("market") == "moneyline" and x.get("league") == "ncaab"
    ]
    if ml:
        padding = []
        for x in ml:
            gid = str(x.get("game_id"))
            price = x.get("price")
            if gid not in by_id or price is None or int(price) > PAD_MAX_PRICE:
                continue
            away, home = who(gid)
            padding.append({
                "game_id": gid, "teams": (away, home), "tip_utc": by_id[gid].get("tip_utc"),
                "team": away if x.get("side") == "away" else home, "price": int(price),
            })  # fmt: skip
        padding.sort(key=_tip_key)

    return {
        "game_date": game_date,
        "n_games": len(games),
        "altitude": altitude,
        "luck": luck_items,
        "padding": padding,
        "rules": list(RULES_OF_THUMB),
    }


def _game(teams: Sequence[str], tip: Any) -> str:
    return f"{teams[0]} @ {teams[1]} ({_tip(tip)} PT)"


def render(h: Mapping[str, Any], fmt: str = "text") -> str:
    day = datetime.fromisoformat(h["game_date"]).strftime("%a %b %d").replace(" 0", " ")
    head = "🧩 " if fmt == "discord" else ""
    out = [
        f"{head}Parlay helper {day}: college parlay-leg ideas. "
        "Watch-only, not picks; you decide and place."
    ]
    count = iter(range(1, 5))

    def n() -> int:
        return next(count)

    out.append("")
    out.append(f"{n()}. Altitude overs (solid in history, forward test F1): venue 1,200 m+")
    if h["altitude"]:
        for a in h["altitude"]:
            tags = [f"{a['elevation_m']:,} m"]
            if a["high"]:
                tags.append("1,500 m+")
            if a["both_altitude"]:
                tags.append("both teams altitude")
            if a["total"] is not None:
                price = f" {int(a['price']):+d}" if a.get("price") is not None else ""
                ln = f"WH O{a['total']:g}{price}"
            else:
                ln = "no WH total yet"
            out.append(f"- {_game(a['teams'], a['tip_utc'])}: {ln}; {', '.join(tags)}")
    else:
        out.append("- none")
    if h["luck"] is not None:
        lk = h["luck"]
        out.append("")
        out.append(f"{n()}. Shooting-luck flag on et-v1 legs (lead, forward test F4)")
        for d in lk["disagree"]:
            side = "Over" if d["side"] == "over" else "Under"
            out.append(
                f"- leg {d['rank']}: {_game(d['teams'], d['tip_utc'])} {side} {d['line']:g}, "
                f"luck {d['luck']:+.1f}: consider leaving out of parlays"
            )
        if not lk["disagree"]:
            k = lk["checked"]
            out.append(f"- none of {k} et-v1 leg{'s' * (k != 1)} checked" if k else "- no legs")
        if lk["unknown"]:
            out.append(f"- luck unknown for {lk['unknown']} leg(s)")
    if h["padding"] is not None:
        out.append("")
        out.append(f"{n()}. Cheapest padding legs: college ML favorites at -1000 or shorter")
        out.append("(~-1% per leg, lowers house edge, not an edge)")
        for p in h["padding"]:
            out.append(f"- {p['team']} ML {p['price']:+d}: {_game(p['teams'], p['tip_utc'])}")
        if not h["padding"]:
            out.append("- none at WH tomorrow")
    out.append("")
    out.append(f"{n()}. Rules of thumb (history, not edges)")
    out += [f"- {r}" for r in h["rules"]]
    return "\n".join(out)


def split(text: str, limit: int = DISCORD_LIMIT) -> list[str]:
    """Discord-sized parts, cut at line breaks (blank lines first); no part exceeds `limit`
    unless a single line does (then it is hard-cut)."""
    parts: list[str] = []
    cur: list[str] = []
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append("\n".join(cur).strip("\n"))
                cur = []
            parts.append(line[:limit])
            line = line[limit:]
        if len("\n".join([*cur, line])) > limit:
            parts.append("\n".join(cur).strip("\n"))
            cur = []
        cur.append(line)
    if cur:
        parts.append("\n".join(cur).strip("\n"))
    return [p for p in parts if p]
