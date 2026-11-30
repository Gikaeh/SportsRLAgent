"""Daily models-only picks (watch-only): DeepSports' model and ManualBets' model vs today's lines.

Replaces the daily ensemble-agent vote (DECISIONS 2026-11-13). No agents, no prompt: a fixed rule
over the same slate the vote used (`ensemble_bets.load_slate` + `manualbets_context`).

For each game and market (spread, total) each model's edge is how far its number sits past the
line, in points, on the side it favours:
- spread: model home margin + home line (> 0 = home covers, < 0 = away covers)
- total:  model total - line (> 0 = over)

Tiers (both models must be on the same side):
- strong: both edges >= STRONG_PTS
- lean:   both edges >= LEAN_PTS (and not strong)
Top picks: up to TOP_N of the strong + lean bets, one per game, ranked by the smaller of the two
edges. College spreads with a line beyond BIG_DOG_LINE are left out of the top picks: early-season
models pull lopsided games toward the middle, so those edges are mostly a model quirk.

Lines (mp-v1.1, 2026-11-16): each side is judged at the best quote for the bettor among the
slate's DraftKings line and the Circa / William Hill quotes (`books grab`), so a pick's line,
price, edges and tier are where the owner can bet it. A game posted by an earlier run stays out of
the top picks, but is listed under "repriced" when its line has since moved in the bettor's favour.

Neither model has beaten the closing line; this is a recommendation list, never a placed bet.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

from deepsports import config
from deepsports.analysis.betting.grading import clv, profit_on_win
from deepsports.analysis.betting.loaders import load_odds, sane_lines
from deepsports.analysis.ensemble_bets import (
    _short_tip,
    as_made,
    grade_pick,
    label,
    load_finals,
    new_run_dir,
    summarize_graded,
)
from deepsports.books import LABELS as BOOK_LABELS

RUNS_DIR = config.REPORTS_DIR / "model-picks"
RULE_VERSION = "mp-v1.1"
STRONG_PTS = 4.0
LEAN_PTS = 3.0
TOP_N = 5
BIG_DOG_LINE = 15.0
MARKETS = ("spread", "total")
MAX_ROWS = 10  # per tier in the Discord message; the full list is in picks.json


def _model_number(model: Mapping[str, Any] | None, market: str) -> float | None:
    if not model:
        return None
    return model.get("home_margin" if market == "spread" else "total")


def _best_price(game: Mapping[str, Any], market: str, side: str, line: float) -> dict | None:
    """ManualBets' best price across books for this side, when it is at the same line or better."""
    best = (((game.get("manualbets") or {}).get("best_prices") or {}).get(market) or {}).get(side)
    if not best or best.get("point") is None or best["point"] < line:
        return None
    return {"price": best["price"], "point": best["point"], "book": best["book"]}


SIDES = {"spread": ("home", "away"), "total": ("over", "under")}


def _side_edge(market: str, side: str, number: float | None, line: float) -> float | None:
    """Edge in points toward `side` at `line` (the line from that side's view)."""
    if number is None:
        return None
    if market == "spread":
        return (number if side == "home" else -number) + line
    return number - line if side == "over" else line - number


def _book_index(books: Mapping[str, Mapping[str, Any] | None] | None) -> dict[tuple, list]:
    """(game_id, market, side) -> [(book, line, price)] from `books grab` payloads."""
    out: dict[tuple, list] = {}
    for book, data in sorted((books or {}).items()):
        for q in (data or {}).get("lines", []):
            if q.get("line") is None or q.get("price") is None:
                continue
            try:
                quote = (book, float(q["line"]), int(q["price"]))
            except (TypeError, ValueError):
                continue
            out.setdefault((str(q.get("game_id")), q.get("market"), q.get("side")), []).append(
                quote
            )
    return out


def _quote_key(market: str, side: str, line: float, price: int) -> tuple[float, float]:
    """Bigger = better for the bettor: the line first, then the price (as `best_book`)."""
    return (_line_value(market, side, line), profit_on_win(price, 1))


def find_picks(
    slate: Mapping[str, Any], books: Mapping[str, Mapping[str, Any] | None] | None = None
) -> list[dict[str, Any]]:
    """Every strong or lean bet on the slate, best first (pure).

    Each side is judged at the best quote for the bettor among the slate's DraftKings line and
    the `books` quotes (Circa, William Hill): line first, then price, DraftKings on a tie. A
    pick taken at a book's quote carries `book` plus the DraftKings `dk_line`/`dk_price`."""
    index = _book_index(books)
    picks = []
    for g in slate["games"]:
        mb_model = (g.get("manualbets") or {}).get("model")
        for market in MARKETS:
            m = g["markets"].get(market)
            if m is None:
                continue
            for side in SIDES[market]:
                dk_line = m[f"{side}_line"] if market == "spread" else m["line"]
                dk_price = m[f"{side}_price"]
                quotes = [(None, dk_line, dk_price)] if None not in (dk_line, dk_price) else []
                quotes += index.get((str(g["game_id"]), market, side), [])
                if not quotes:
                    continue
                book, line, price = quotes[0]
                for q in quotes[1:]:
                    if _quote_key(market, side, q[1], q[2]) > _quote_key(market, side, line, price):
                        book, line, price = q
                ds = _side_edge(market, side, _model_number(g.get("model"), market), line)
                mb = _side_edge(market, side, _model_number(mb_model, market), line)
                if ds is None or mb is None or min(ds, mb) < LEAN_PTS:
                    continue
                low = min(ds, mb)
                pick = {
                    "game_id": g["game_id"],
                    "league": g["league"],
                    "market": market,
                    "side": side,
                    "line": line,
                    "price": price,
                    "stake": 1,
                    "tier": "strong" if low >= STRONG_PTS else "lean",
                    "ds_edge": round(ds, 1),
                    "mb_edge": round(mb, 1),
                    "min_edge": round(low, 1),
                    "early": bool((g.get("manualbets") or {}).get("gated")),
                    "label": label(g, market, side, line),
                }
                if book:
                    pick |= {"book": book, "dk_line": dk_line, "dk_price": dk_price}
                best = _best_price(g, market, side, line) if market == "spread" else None
                if best:
                    pick["best"] = best
                picks.append(pick)
    picks.sort(key=lambda p: (p["tier"] != "strong", -p["min_edge"]))
    return picks


def top_picks(picks: Sequence[Mapping[str, Any]], n: int = TOP_N) -> list[dict[str, Any]]:
    """Up to n picks, one per game, skipping big college spreads (see module doc)."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in sorted(picks, key=lambda p: -p["min_edge"]):
        if p["game_id"] in seen:
            continue
        if p["league"] == "ncaab" and p["market"] == "spread" and abs(p["line"]) > BIG_DOG_LINE:
            continue
        out.append(dict(p))
        seen.add(p["game_id"])
        if len(out) == n:
            break
    return out


def attach_books(top: Sequence[dict], books: Mapping[str, Mapping[str, Any] | None]) -> None:
    """Add each book's line and price for the pick's game, market and side (pure; in place).
    `books`: book name -> that day's lines payload (`deepsports books grab`), or None."""
    for p in top:
        found = {}
        for book, data in books.items():
            for q in (data or {}).get("lines", []):
                if (
                    str(q.get("game_id")) == str(p["game_id"])
                    and q.get("market") == p["market"]
                    and q.get("side") == p["side"]
                ):
                    found[book] = {"line": q.get("line"), "price": q.get("price")}
                    break
        if found:
            p["books"] = found


def _book_quote(p: Mapping[str, Any]) -> str:
    """' | Circa -7.5 -110, WH -7 -105' (empty when no book has the pick)."""
    parts = []
    for book, q in (p.get("books") or {}).items():
        line = q.get("line")
        ln = "" if line is None else (f"{line:+g} " if p["market"] == "spread" else f"{line:g} ")
        parts.append(f"{BOOK_LABELS.get(book, book)} {ln}{q['price']:+d}")
    return " | " + ", ".join(parts) if parts else ""


def _table(rows: Sequence[Sequence[str]]) -> list[str]:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    fmt = lambda r: "  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip()  # noqa: E731
    return ["```", *(fmt(r) for r in rows), "```"]


def _row(p: Mapping[str, Any], games: Mapping[str, Mapping[str, Any]]) -> tuple[str, ...]:
    g = games[p["game_id"]]
    game = f"{g['away']['abbr']} @ {g['home']['abbr']}"
    return (
        p["label"] + ("*" if p["early"] else ""),
        f"{p['price']:+d}",
        game,
        _short_tip(g["tip_local"]),
        f"+{p['ds_edge']:g}",
        f"+{p['mb_edge']:g}",
    )


def _price_at(p: Mapping[str, Any]) -> str:
    """'-110' at DraftKings, '-110 Circa' at a book's quote."""
    book = p.get("book")
    return f"{p['price']:+d}" + (f" {BOOK_LABELS.get(book, book)}" if book else "")


def render(
    slate: Mapping[str, Any],
    picks: Sequence[Mapping[str, Any]],
    top: Sequence,
    repriced: Sequence[Mapping[str, Any]] = (),
) -> str:
    """Discord message: top picks, then the strong and lean tables, then games posted in an
    earlier run that now have a better line (`repriced`), then caveats (pure)."""
    games = {g["game_id"]: g for g in slate["games"]}
    head = ("Bet", "Odds", "Game", "Tip", "DS", "MB")
    when = datetime.fromisoformat(slate["created_at"]).astimezone(config.LOCAL_TZ)
    out = [
        f"Model picks, {when:%a %b %d} (DeepSports + ManualBets vs {when:%-I:%M %p} lines,"
        " watch-only)",
    ]
    mb = slate.get("manualbets") or {}
    if not mb.get("available"):
        out.append("ManualBets export missing today: no picks (the rule needs both models).")
        return "\n".join(out)
    for league, err in (mb.get("errors") or {}).items():
        out.append(f"ManualBets {league.upper()} missing today ({str(err)[:60]}).")
    if not picks and not repriced:
        out.append("No bet today: the two models don't agree 3+ points past any line.")
        return "\n".join(out)
    if picks:
        out.append(f"Top {len(top)} (1 unit each, one per game):")
    for p in top:
        g = games[p["game_id"]]
        best = p.get("best")
        shop = ""
        if best and (best["price"] > p["price"] or best["point"] > p["line"]):
            shop = f", best {best['point']:+g} {best['price']:+d} {best['book']}"
        out.append(
            f"- {p['label']} ({_price_at(p)}) {g['away']['abbr']} @ {g['home']['abbr']}"
            f" {_short_tip(g['tip_local'])}: DS +{p['ds_edge']:g}, MB +{p['mb_edge']:g}{shop}"
            f"{_book_quote(p)}"
        )
    for tier, title in (
        ("strong", f"Strong: both models {STRONG_PTS:g}+ pts past the line"),
        ("lean", f"Lean: both {LEAN_PTS:g}+ pts, one under {STRONG_PTS:g}"),
    ):
        rows = [_row(p, games) for p in picks if p["tier"] == tier]
        if rows:
            out.append(
                title + (f" (best {MAX_ROWS} of {len(rows)})" if len(rows) > MAX_ROWS else "")
            )
            out += _table([head, *rows[:MAX_ROWS]])
    if repriced:
        out.append("Posted earlier, now at a better line (not in the top 5):")
        for p in repriced:
            g = games[p["game_id"]]
            was = f"{p['was_line']:+g}" if p["market"] == "spread" else f"{p['was_line']:g}"
            out.append(
                f"- {p['label']} ({_price_at(p)}) {g['away']['abbr']} @ {g['home']['abbr']}"
                f" {_short_tip(g['tip_local'])}: was {was}; DS +{p['ds_edge']:g},"
                f" MB +{p['mb_edge']:g}{_book_quote(p)}"
            )
    notes = []
    if any(p["early"] for p in picks):
        notes.append("* early-season college game (ManualBets withholds its own bets)")
    if not any(p["league"] == "nba" for p in picks):
        notes.append("NBA: the models don't agree on any line today")
    notes.append(
        "Backtest (college 2025-26, both models walk-forward vs close): strong 50.6%, top 5 52.2%,"
        " at or below break-even. Watch-only; check the line before betting."
    )
    out += notes
    return "\n".join(out)


# ---------- run directory I/O and grading ----------


POSTED_HOURS = 36  # longest gap between runs is 30 h (Sunday 08:00 -> Monday 14:00)


def posted_picks(
    root: Path, now: datetime, hours: float = POSTED_HOURS
) -> dict[tuple[str, str, str], float]:
    """(game_id, market, side) -> the best line (for the bettor) posted for it by any run saved
    in the last `hours` (its picks, top and repriced lists)."""
    out: dict[tuple[str, str, str], float] = {}
    for f in root.glob("*/picks.json"):
        try:
            r = json.loads(f.read_text())
            created = datetime.fromisoformat(r["created_at"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not timedelta(0) <= now - created <= timedelta(hours=hours):
            continue
        for p in [*r.get("picks", []), *r.get("top", []), *r.get("repriced", [])]:
            key = (str(p["game_id"]), p["market"], p["side"])
            line = float(p["line"])
            if key not in out or _line_value(p["market"], p["side"], line) > _line_value(
                p["market"], p["side"], out[key]
            ):
                out[key] = line
    return out


def posted_games(root: Path, now: datetime, hours: float = POSTED_HOURS) -> set[str]:
    """game_ids in any run saved in the last `hours`, so a game is only ever in the top picks
    once even when two runs' windows overlap (e.g. the switch to weekend mornings)."""
    return {k[0] for k in posted_picks(root, now, hours)}


def better_than_posted(
    picks: Sequence[Mapping[str, Any]], posted: Mapping[tuple[str, str, str], float]
) -> list[dict[str, Any]]:
    """Picks on an already-posted game and side whose line now beats the best one posted
    (strictly, in the bettor's favour), one per game, with `was_line`; big college spreads
    left out as in `top_picks` (pure)."""
    out, seen = [], set()
    for p in sorted(picks, key=lambda p: -p["min_edge"]):
        was = posted.get((str(p["game_id"]), p["market"], p["side"]))
        if was is None or p["game_id"] in seen:
            continue
        if p["league"] == "ncaab" and p["market"] == "spread" and abs(p["line"]) > BIG_DOG_LINE:
            continue
        if _line_value(p["market"], p["side"], float(p["line"])) > _line_value(
            p["market"], p["side"], was
        ):
            out.append(dict(p) | {"was_line": was})
            seen.add(p["game_id"])
    return out


def write_run(
    slate: Mapping[str, Any],
    now: datetime,
    root: Path = RUNS_DIR,
    books: Mapping[str, Mapping[str, Any] | None] | None = None,
) -> tuple[Path, str]:
    posted = posted_picks(root, now)
    seen = {k[0] for k in posted}
    picks = find_picks(slate, books)
    repeats = {p["game_id"] for p in picks if str(p["game_id"]) in seen}
    repriced = better_than_posted([p for p in picks if p["game_id"] in repeats], posted)
    picks = [p for p in picks if p["game_id"] not in repeats]
    top = top_picks(picks)
    if books:
        attach_books(top, books)
        attach_books(repriced, books)
    run = new_run_dir(now, root)
    (run / "slate.json").write_text(json.dumps(slate, indent=1, default=str))
    payload = {
        "rule_version": RULE_VERSION,
        "created_at": slate["created_at"],
        "picks": picks,
        "top": top,
        "repriced": repriced,
    }
    (run / "picks.json").write_text(json.dumps(payload, indent=1))
    text = render(slate, picks, top, repriced)
    if repeats:
        n = len(repeats)
        text += f"\n{n} game{'s' if n > 1 else ''} already posted in an earlier run left out."
    (run / "message.txt").write_text(text + "\n")
    return run, text


def load_closes(con: duckdb.DuckDBPyConnection, game_ids: Sequence[str]) -> dict[str, dict]:
    """Latest `closing` odds row per game (spread_home, over_under), keyed by game_id."""
    if not game_ids:
        return {}
    return {r["game_id"]: r for r in load_odds(con, "closing", game_ids=list(game_ids))}


def pick_clv(pick: Mapping[str, Any], close: Mapping[str, Any] | None) -> float | None:
    """Closing-line value in points from the bet side's view (positive = the pick's line beat
    the close), via `betting.grading.clv`; None without a sane closing line."""
    if close is None:
        return None
    spread = pick["market"] == "spread"
    home_line = pick["line"] if pick["side"] == "home" else -pick["line"]
    row = sane_lines(
        {
            "league": pick["league"],
            "open_spread_home": home_line if spread else None,
            "close_spread_home": close.get("spread_home"),
            "open_total": None if spread else pick["line"],
            "close_total": close.get("over_under"),
        }
    )
    return clv({"timing": "open", "market": pick["market"], "side": pick["side"]}, row)


def _summary(graded: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """W-L-P / units / ROI (`summarize_graded`) plus CLV: n with a closing line, coverage,
    mean, % positive."""
    out = summarize_graded(graded)
    clvs = [g["clv"] for g in graded if g.get("clv") is not None]
    out["clv_n"] = len(clvs)
    out["clv_coverage"] = None if not graded else round(len(clvs) / len(graded), 3)
    out["clv_mean"] = None if not clvs else round(sum(clvs) / len(clvs), 2)
    out["clv_pct_positive"] = None if not clvs else round(sum(c > 0 for c in clvs) / len(clvs), 3)
    return out


def _line_value(market: str, side: str, line: float) -> float:
    """Bigger = better for the bettor: spread lines are from the bet side's view (higher is
    better), an over wants a lower total, an under a higher one."""
    return -line if (market == "total" and side == "over") else line


def best_book(pick: Mapping[str, Any]) -> dict[str, Any] | None:
    """The better of the pick's book quotes (`attach_books`): best line for the bettor first, then
    the better price. {"book", "line", "price"}, or None without a usable quote. Chosen from the
    quotes alone (known when the run was made), never from the result."""
    best, key = None, None
    for book, q in sorted((pick.get("books") or {}).items()):
        line, price = q.get("line"), q.get("price")
        if line is None or price is None:
            continue
        try:
            k = (_line_value(pick["market"], pick["side"], float(line)), profit_on_win(price, 1))
        except ValueError:
            continue
        if key is None or k > key:
            best, key = {"book": book, "line": float(line), "price": int(price)}, k
    return best


def _as_made_close(close: Mapping[str, Any] | None, swapped: bool | None) -> dict | None:
    """The closing row (current home/away) in the pick-time orientation (`as_made`)."""
    if close is None or not swapped:
        return None if close is None else dict(close)
    from deepsports.odds_orient import flip_values

    return flip_values(close)


TOP_GROUPS = ("top", "top_books", "top_books_dk")


def grade_picks(
    con: duckdb.DuckDBPyConnection, runs: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Grade runs ({"run", "picks", "top"[, "created_at"]}) at each pick's line and price, 1 unit
    per pick, with CLV vs the closing row. With `created_at`, finals and closes are read in the
    home/away orientation of that time (`as_made`: ESPN swaps some neutral-site games later).
    Groups: top, strong, lean; also per league and per run. Unfinished games count as pending.

    Bettable price: `top_books` grades each top pick that has a Circa/William Hill quote at the
    better of those quotes (`best_book`: line and price); `top_books_dk` is the same picks at the
    run's own (DraftKings) line and price, for a paired comparison. `book_quotes` counts top picks
    with a quote (pending ones included). The `top` record is unchanged."""
    groups: dict[str, list[dict]] = {k: [] for k in (*TOP_GROUPS, "strong", "lean")}
    leagues: dict[str, dict[str, list[dict]]] = {}
    per_run = []
    pending = 0
    quotes = {"top_picks": 0, "with_quote": 0, "by_book": {}}
    for r in runs:
        ids = sorted({p["game_id"] for p in r["picks"]} | {p["game_id"] for p in r["top"]})
        finals = as_made(con, load_finals(con, ids), r.get("created_at"))
        closes = load_closes(con, ids)
        mine: dict[str, list[dict]] = {"top": [], "all": [], "top_books": []}
        for name, ps in (("top", r["top"]), ("all", r["picks"])):
            for p in ps:
                bb = best_book(p) if name == "top" else None
                if name == "top":
                    quotes["top_picks"] += 1
                    if bb:
                        quotes["with_quote"] += 1
                        quotes["by_book"][bb["book"]] = quotes["by_book"].get(bb["book"], 0) + 1
                if p["game_id"] not in finals:
                    pending += name == "all"
                    continue
                final = finals[p["game_id"]]
                close = _as_made_close(closes.get(p["game_id"]), final.get("swapped"))
                g = grade_pick(p, final)
                g["clv"] = pick_clv(p, close)
                graded = [(name if name == "top" else p["tier"], g)]
                if bb:
                    at_book = {**p, "line": bb["line"], "price": bb["price"]}
                    gb = grade_pick(at_book, final) | {"graded_at": bb["book"]}
                    gb["clv"] = pick_clv(at_book, close)
                    gdk = g
                    if p.get("book") and p.get("dk_line") is not None:  # picked at a book's quote
                        at_dk = {**p, "line": p["dk_line"], "price": p["dk_price"]}
                        gdk = grade_pick(at_dk, final)
                        gdk["clv"] = pick_clv(at_dk, close)
                    graded += [("top_books", gb), ("top_books_dk", gdk)]
                    mine["top_books"].append(gb)
                lg = leagues.setdefault(p["league"], {k: [] for k in groups})
                for key, x in graded:
                    groups[key].append(x)
                    lg[key].append(x)
                mine[name].append(g)
        per_run.append(
            {"run": r.get("run"), "picks": len(r["picks"]), "top_n": len(r["top"])}
            | {k: _summary(v) for k, v in mine.items()}
        )
    return {
        "runs": len(runs),
        "pending_picks": pending,
        "book_quotes": quotes,
        **{k: _summary(v) for k, v in groups.items()},
        "by_league": {
            lg: {k: _summary(v) for k, v in gs.items()} for lg, gs in sorted(leagues.items())
        },
        "per_run": per_run,
    }


def slate_run(slate: Mapping[str, Any], run: str | None = None) -> dict[str, Any]:
    """Apply the rule to a saved slate (pure): {"run", "picks", "top"} for `grade_picks`.
    Used to retro-grade slates saved before the rule existed (e.g. ensemble-bets runs)."""
    picks = find_picks(slate)
    return {"run": run, "picks": picks, "top": top_picks(picks)}


def grade_runs(con: duckdb.DuckDBPyConnection, root: Path = RUNS_DIR) -> dict[str, Any]:
    """Graded record of every saved run (see `grade_picks`)."""
    runs = []
    for f in sorted(root.glob("*/picks.json")):
        r = json.loads(f.read_text())
        runs.append({"run": f.parent.name, "picks": r["picks"], "top": r["top"],
                     "created_at": r.get("created_at")})  # fmt: skip
    return grade_picks(con, runs)
