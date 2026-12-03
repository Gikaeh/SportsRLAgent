"""Part A of the bet-earlier pre-registration
(docs/results/2026-12-02-bet-earlier-preregistration.md): the held-out 2025-26 retrospective.
DESCRIPTIVE ONLY: the audit found it compromised, so it has no
pass/fail role; the verdict rests on Part B (`deepsports bet-earlier`).

- A1: C0 picks at WH's -1@18:00 line (base_side(DS, MB, L_18)), paired with WH at -1@21:00
  (same side).
- A2: C0 picks at the 15:00 book (WH, else DraftKings, else FanDuel), paired with WH at -1@21:00.
- A3: C0 picks at WH's -1@15:00 line, paired with WH at -1@21:00.
Inputs: the et-v2 inputs unchanged (work/et-v2-2026-11-23/scoring/lines.json, models.json; the
universe filter of its scoring with season = 2026) and the outcomes (final total, ESPN close) from
a warehouse COPY (`--db`, opened read-only) or an outcomes json ({game_id: {final, close}}).
Metrics are Part B's (`analysis/bet_earlier.py`): g, d, ROI at each end, CLV, splits by side.
Pre-stated reading: A1 mean g <= 0 or mean d <= 0 -> flagged as a contradiction with the lead.

Usage (from DeepSports/):
  uv run python tools/bet_earlier_part_a.py --models M --lines L --teams T.parquet --db COPY.duckdb
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from deepsports.analysis import bet_earlier as be
from deepsports.analysis.et_v2_score import base_side

WH, DK, FD = "williamhill_us", "draftkings", "fanduel"
K15, K18, K21 = "-1@15:00", "-1@18:00", "-1@21:00"
ARMS = {
    "A1": (K18, (WH,)),
    "A2": (K15, (WH, DK, FD)),
    "A3": (K15, (WH,)),
}
GRADED_AT = datetime(2026, 12, 2, tzinfo=UTC)  # a constant: rows carry no run time

OUTCOMES_SQL = """
SELECT g.game_id, g.home_score + g.away_score AS final,
       (SELECT arg_max(o.over_under, o.captured_at) FROM odds_snapshots o
         WHERE o.game_id = g.game_id AND o.source = 'closing'
           AND o.over_under BETWEEN 100 AND 220) AS close
FROM games g
WHERE g.league = 'ncaab' AND g.season_year = ? AND g.status = 'STATUS_FINAL'
"""


def universe(models: dict, outcomes: dict, listed: set[str], season: int) -> list[str]:
    """The et-v2 scoring universe filter, one season."""
    out = []
    for gid, m in models.items():
        if m.get("season") != season or m["season_type"] not in (2, 3):
            continue
        if m["home"] not in listed or m["away"] not in listed:
            continue
        if m["status"] in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            continue
        if datetime.fromisoformat(m["start"]) < datetime.fromisoformat(m["T"]) + timedelta(
            minutes=60
        ):
            continue
        if m.get("ds") is None or m.get("mb") is None or gid not in outcomes:
            continue
        out.append(gid)
    return sorted(out)


def arm_rows(arm: str, gids, models, lines, outcomes) -> tuple[list[dict], Counter]:
    """[{day, row, grade}] in Part B's form, plus the early book used per pick."""
    key, books = ARMS[arm]
    out, used = [], Counter()
    for gid in gids:
        m, lg = models[gid], lines.get(gid, {})
        early = lg.get(key, {})
        book = next((b for b in books if b in early), None)
        if book is None:
            continue
        q = early[book]
        side = base_side(m["ds"], m["mb"], q[0])
        if side is None:
            continue
        used[book] += 1
        w21 = lg.get(K21, {}).get(WH)
        row = {
            "day": m["day"],
            "game_id": gid,
            "side_t": side,
            "side_21": None,
            "wh_t": list(q[:3]),
            "wh_21": None if w21 is None else list(w21[:3]),
            "wh_15": None,
            "t_fallback": False,
            "l21_fallback": False,
        }
        o = outcomes[gid]
        out.append(
            {
                "day": m["day"],
                "row": row,
                "grade": be.grade_row(row, o["final"], o.get("close"), GRADED_AT),
            }
        )
    return out, used


def run(models, lines, outcomes, listed, season: int = 2026, reps: int = be.REPS) -> dict:
    gids = universe(models, outcomes, listed, season)
    res: dict[str, Any] = {"season": season, "universe": len(gids)}
    for arm in ARMS:
        j, used = arm_rows(arm, gids, models, lines, outcomes)
        res[arm] = {
            "book": dict(used),
            "H1": be.h1_test(j, reps, be.SEED),
            "H2": be.h2_test(j, reps, be.SEED),
            "over": be.h1_summary([x for x in j if x["row"]["side_t"] == "over"], reps, be.SEED),
            "under": be.h1_summary([x for x in j if x["row"]["side_t"] == "under"], reps, be.SEED),
        }
    return res


def render(res: dict) -> str:
    f = be._f
    lines = [
        f"bet-earlier Part A (season {res['season']}, universe {res['universe']}; descriptive,"
        " compromised, no pass/fail role)"
    ]
    for arm in ARMS:
        a = res[arm]
        h1, h2 = a["H1"], a["H2"]
        lines.append(f"{arm} (early book {a['book']}):")
        lines.append(
            f"  paired n {h1['n']}: g {f(h1['g_mean'], '+.3f')} [{f(h1['g_lo'], '+.3f')},"
            f" {f(h1['g_hi'], '+.3f')}], d {f(h1['d_mean'], '+.4f')} [{f(h1['d_lo'], '+.4f')},"
            f" {f(h1['d_hi'], '+.4f')}] p {f(h1['d_p'], '.4f')}"
        )
        lines.append(f"  early: {be._rec(h1['at_t'])}; WH 21:00: {be._rec(h1['at_21'])}")
        lines.append(f"  all early picks: {be._rec(h2)}")
        for side in ("over", "under"):
            s = a[side]
            g = "-" if not s.get("n") else f"g {f(s['g_mean'], '+.3f')} d {f(s['d_mean'], '+.4f')}"
            lines.append(f"  {side}: n {s.get('n', 0)} {g}")
    a1 = res["A1"]["H1"]
    if a1["n"] and (a1["g_mean"] <= 0 or a1["d_mean"] <= 0):
        lines.append(
            "NOTE: A1 mean g or mean d <= 0: a contradiction with the lead (flag it in Part B)."
        )
    return "\n".join(lines)


def load_outcomes(args, season: int) -> dict:
    if args.outcomes:
        return json.loads(Path(args.outcomes).read_text())
    import duckdb

    con = duckdb.connect(args.db, read_only=True)
    try:
        rows = con.execute(OUTCOMES_SQL, [season]).fetchall()
    finally:
        con.close()
    return {str(g): {"final": f, "close": c} for g, f, c in rows if f is not None}


def load_listed(args) -> set[str]:
    if args.listed:
        return set(args.listed.split(","))
    import duckdb

    q = f"SELECT team_id FROM '{args.teams}' WHERE listed"
    return {str(r[0]) for r in duckdb.connect().execute(q).fetchall()}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--models", required=True)
    p.add_argument("--lines", required=True)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--db", help="a warehouse COPY (opened read-only)")
    src.add_argument("--outcomes", help="json {game_id: {final, close}}")
    team = p.add_mutually_exclusive_group(required=True)
    team.add_argument("--teams", help="teams.parquet of the et-v2 work folder")
    team.add_argument("--listed", help="comma-separated listed team ids (tests)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--reps", type=int, default=be.REPS)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    models = json.loads(Path(args.models).read_text())
    lines = json.loads(Path(args.lines).read_text())
    res = run(
        models, lines, load_outcomes(args, args.season), load_listed(args), args.season, args.reps
    )
    print(json.dumps(res, indent=1, default=str) if args.json else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
