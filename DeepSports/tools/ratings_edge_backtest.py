"""Extended ratings-edge backtest (Torvik vs early/soft lines, spreads, season phase, line moves).

Pre-registration: docs/results/2026-12-02-ratings-edge-extended-preregistration.md. Read-only: reuses the
et-v2 phase-2 inputs and the first Torvik test's universe/index code (tools/torvik_totals_backtest.py), the
Odds API historical files and a COPY of the warehouse. Writes only under OUT on the external drive.

  uv run python tools/ratings_edge_backtest.py spreads   # lines only: spread lines per game x key x book
  uv run python tools/ratings_edge_backtest.py features  # NO outcomes: Torvik join, ESPN lines, coverage, counts
  uv run python tools/ratings_edge_backtest.py outcomes  # final scores from the warehouse copy
  uv run python tools/ratings_edge_backtest.py score     # the results doc numbers
"""

from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import duckdb
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torvik_totals_backtest as TB  # noqa: E402

from deepsports.analysis import et_v2_lines as L  # noqa: E402
from deepsports.analysis import et_v2_score as S  # noqa: E402
from deepsports.analysis import ratings_edge as RE  # noqa: E402
from deepsports.analysis import torvik_totals as TT  # noqa: E402

OUT = Path("/Volumes/ExFATStorag/DeepSports/work/ratings-edge-2026-12-02")
DB = OUT / "warehouse_copy.duckdb"
COMBO = Path(
    "/Volumes/ExFATStorag/DeepSports/data/raw/oddsapi/historical/basketball_ncaab/totals,spreads/"
    "books=betmgm,betonlineag,betrivers,bovada,draftkings,espnbet,fanduel,lowvig,pinnacle,williamhill_us"
)
GRADED = TB.GRADED  # [2023, 2024, 2025]
OPENER_SEASONS = [2024, 2025]
HCA_PLACEHOLDER = 3.0  # counts before outcomes only (Amendment 1); scoring fits hca walk-forward
REPS, SEED = 10_000, 0


# ---------------------------------------------------------------- step 1: spread lines (lines only)


def spreads() -> None:
    con = duckdb.connect()
    et2 = TB.ET2
    teams = {
        r[0]: {"abbr": r[1], "display_name": r[2], "location": r[3], "name": r[4]}
        for r in con.execute(
            f"SELECT team_id, abbreviation, display_name, location, name FROM '{et2}/teams.parquet'"
        ).fetchall()
    }
    games = []
    for gid, start, hid, aid in con.execute(
        f"SELECT game_id, start_time_utc, home_team_id, away_team_id FROM '{et2}/games.parquet'"
    ).fetchall():
        start = L.ts(start)
        games.append(
            {
                "game_id": gid,
                "start_time_utc": start,
                "day": L.game_day(start),
                "home": teams.get(hid, {"display_name": hid}),
                "away": teams.get(aid, {"display_name": aid}),
            }
        )
    by_hour = defaultdict(list)
    for g in games:
        by_hour[int(g["start_time_utc"].timestamp() // 3600)].append(g)
    gday = {g["game_id"]: g["day"] for g in games}

    def cands(start):
        h = int(start.timestamp() // 3600)
        return [g for k in range(h - 4, h + 5) for g in by_hour.get(k, [])]

    serves = defaultdict(list)
    for d in sorted({g["day"] for g in games}):
        for key in L.TIMES:
            serves[L.file_stamp(L.requested_ts(d, key)) + ".json.gz"].append((d, key))
    cache: dict = {}
    lines: dict = defaultdict(lambda: defaultdict(dict))
    stats: Counter = Counter()
    t0 = time.time()
    for i, path in enumerate(sorted(COMBO.glob("*.json.gz"))):
        if i % 500 == 0:
            print(i, round(time.time() - t0), flush=True)
        sv = serves.get(path.name, [])
        if not sv:
            stats["file_unused"] += 1
            continue
        resp = L.load_snapshot(path)
        if not L.timestamp_ok(L.requested_ts(*sv[0]), L.ts(resp.get("timestamp"))):
            stats["file_ts_fail"] += 1
            continue
        rows_by_ev = defaultdict(list)
        for r in RE.book_spreads(resp):
            if r["point"] is None:
                stats["row_dropped"] += 1
                continue
            rows_by_ev[r["event_id"]].append(r)
        per_gid = defaultdict(list)
        for eid, rs in rows_by_ev.items():
            ev = {k: rs[0][k] for k in ("commence_time", "home_team", "away_team")}
            ck = (eid, ev["commence_time"], ev["home_team"], ev["away_team"])
            if ck not in cache:
                cache[ck] = L.match_event(ev, cands(ev["commence_time"]))
            gid, swapped = cache[ck]
            if gid is None:
                stats["event_unmatched"] += 1
                continue
            per_gid[gid].append((swapped, rs))
        for gid, evs in per_gid.items():
            keys = [k for d, k in sv if d == gday[gid]]
            if not keys:
                continue
            if len(evs) > 1:
                stats["dup_events_same_game"] += 1
            swapped, rs = evs[0]
            stats["swapped_rows"] += swapped * len(rs)
            for key in keys:
                for r in rs:
                    lines[gid][key][r["book"]] = list(RE.espn_oriented(r, swapped))
    print(dict(stats), len(lines), round(time.time() - t0))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "spreads.json").write_text(json.dumps(lines))
    (OUT / "spreads_stats.json").write_text(json.dumps(dict(stats)))


# ---------------------------------------------------------------- step 2: features (no outcomes)


def espn_lines() -> dict:
    """ESPN opening total and closing total/spread per game from the warehouse COPY (no scores)."""
    con = duckdb.connect(str(DB), read_only=True)
    rows = con.execute(
        """
        SELECT o.game_id, o.source,
               arg_max(CASE WHEN o.over_under BETWEEN 100 AND 220 THEN o.over_under END, o.captured_at),
               arg_max(CASE WHEN abs(o.spread_home) <= 60 THEN o.spread_home END, o.captured_at)
        FROM odds_snapshots o JOIN games g ON g.game_id = o.game_id
        WHERE g.league = 'ncaab' AND g.season_year BETWEEN 2022 AND 2025
          AND o.source IN ('opening', 'closing')
        GROUP BY ALL
        """
    ).fetchall()
    out: dict = defaultdict(dict)
    for gid, src, tot, spr in rows:
        out[gid][src] = {"total": tot, "spread": spr}
    return out


def features() -> None:
    games = TB.universe()
    idx = TB.torvik_index()
    tl = json.loads((TB.SC / "lines.json").read_text())
    sp = json.loads((OUT / "spreads.json").read_text())
    neutral = {
        r[0]: bool(r[1])
        for r in duckdb.connect()
        .execute(f"SELECT game_id, neutral_site FROM '{TB.ET2}/games.parquet'")
        .fetchall()
    }
    esp = espn_lines()
    feat = {}
    for g in games:
        gid = g["game_id"]
        d = date.fromisoformat(g["day"])
        e = esp.get(gid, {})
        feat[gid] = {
            "tv": idx.total(g["home"], g["away"], g["season"], d, TT.LAG_DAYS),
            "tm0": RE.margin0(idx, g["home"], g["away"], g["season"], d, TT.LAG_DAYS),
            "tm0_1": RE.margin0(idx, g["home"], g["away"], g["season"], d, 1),
            "neutral": neutral.get(gid, False),
            "tot": tl.get(gid, {}),
            "spr": sp.get(gid, {}),
            "opener": (e.get("opening") or {}).get("total"),
            "close_tot": (e.get("closing") or {}).get("total"),
            "close_spr": (e.get("closing") or {}).get("spread"),
        }
    (OUT / "features.json").write_text(json.dumps(feat))
    attach(games, feat)
    for g in games:  # counts only: bias 0, placeholder home court
        g["tvc"] = g["tv"]
        g["tm"] = None if g["tm0"] is None else g["tm0"] + (0 if g["neutral"] else HCA_PLACEHOLDER)
    coverage(games)


def attach(games, feat):
    for g in games:
        g.update(feat[g["game_id"]])


def coverage(games):
    print(
        "season | universe | +TV | WH tot E | WH tot T | WH spr E | WH spr T | >=3 books tot E | opener"
    )
    for s in [2022, *GRADED]:
        gs = [g for g in games if g["season"] == s]

        def c(f, gs=gs):
            return sum(1 for g in gs if f(g))

        print(
            s,
            len(gs),
            c(lambda g: g["tv"] is not None),
            c(lambda g: RE.WH in g["tot"].get(RE.E, {})),
            c(lambda g: RE.WH in g["tot"].get(RE.T, {})),
            c(lambda g: RE.WH in g["spr"].get(RE.E, {})),
            c(lambda g: RE.WH in g["spr"].get(RE.T, {})),
            c(lambda g: len(g["tot"].get(RE.E, {})) >= RE.MIN_BOOKS),
            c(lambda g: g["opener"] is not None),
        )
    # spread line sanity vs ESPN close (lines only): WH at N vs -close spread
    for s in GRADED:
        d = [
            g["spr"][RE.N][RE.WH][0] - (-g["close_spr"])
            for g in games
            if g["season"] == s and RE.WH in g["spr"].get(RE.N, {}) and g["close_spr"] is not None
        ]
        if d:
            print(
                f"  {s} WH spread at N vs ESPN close (M form): n {len(d)}, mean {np.mean(d):+.2f}, "
                f"mean abs {np.mean(np.abs(d)):.2f}, |diff|>3 {np.mean(np.abs(np.array(d)) > 3):.1%}"
            )
        o = [
            (g["opener"], g["close_tot"])
            for g in games
            if g["season"] == s and g["opener"] is not None and g["close_tot"] is not None
        ]
        if o:
            print(
                f"  {s} ESPN opener == close total: {np.mean([a == b for a, b in o]):.1%} of {len(o)}"
            )
    rules = [*RE.RULES, *sorted(set(RE.BASELINE.values()))]
    print("counts (no outcomes; bias 0, hca placeholder 3.0):")
    for r in rules:
        cnt = [sum(1 for g in games if g["season"] == s and RE.pick(r, g)) for s in GRADED]
        print(f"  {r}: {cnt}")


# ---------------------------------------------------------------- step 3: outcomes


def outcomes() -> None:
    con = duckdb.connect(str(DB), read_only=True)
    rows = con.execute(
        """
        SELECT game_id, home_score + away_score, home_score - away_score FROM games
        WHERE league = 'ncaab' AND season_year BETWEEN 2022 AND 2025 AND status = 'STATUS_FINAL'
          AND home_score IS NOT NULL AND away_score IS NOT NULL
        """
    ).fetchall()
    (OUT / "outcomes.json").write_text(
        json.dumps({g: {"final": t, "margin": m} for g, t, m in rows})
    )
    print(len(rows))


# ---------------------------------------------------------------- step 4: score


def load_scored(lag_key: str = "tm0"):
    outc = json.loads((OUT / "outcomes.json").read_text())
    feat = json.loads((OUT / "features.json").read_text())
    games = TB.universe(require=outc)
    attach(games, feat)
    for g in games:
        g.update(outc[g["game_id"]])
    fits = {}
    for s in GRADED:
        prior = [g for g in games if g["season"] < s]
        bias = TT.fit_bias((g["tv"], g["final"]) for g in prior if g["tv"] is not None)
        hca = RE.fit_hca(
            [
                (g[lag_key], g["margin"])
                for g in prior
                if g[lag_key] is not None and not g["neutral"]
            ]
        )
        fits[s] = {"bias": bias, "hca": hca}
        for g in games:
            if g["season"] == s:
                g["tvc"] = None if g["tv"] is None else g["tv"] + bias
                g["tm"] = None if g[lag_key] is None else g[lag_key] + (0 if g["neutral"] else hca)
    return [g for g in games if g["season"] in GRADED], fits


def is_spread(rule):
    return rule in ("R4", "R5", "HOME@T", "HOME@E")


def bets_for(rule, games):
    out = []
    for g in games:
        b = RE.pick(rule, g)
        if b is None:
            continue
        sp = is_spread(rule)
        final = g["margin"] if sp else g["final"]
        pnl, win, be = S.grade(b["side"], b["line"], b["price"], final)
        close = (None if g["close_spr"] is None else -g["close_spr"]) if sp else g["close_tot"]
        n_q = (g["spr"] if sp else g["tot"]).get(RE.N, {}).get(b["book"]) if b["book"] else None
        out.append(
            {
                "season": g["season"],
                "day": g["day"],
                "side": b["side"],
                "line": b["line"],
                "pnl": pnl,
                "win": win,
                "be": be,
                "clv": None if close is None else S.toward(b["side"], b["line"], close),
                "clv09": None if n_q is None else S.toward(b["side"], b["line"], n_q[0]),
                "cwin": None,
                "price_missing": b["price"] is None,
                "played_d1": g["played_d1"],
                "novdec": RE.novdec(g["day"]),
                "fav": (b["line"] > 0) == (b["side"] == "over") if sp else None,
            }
        )
    return out


def rule_block(b, seasons):
    blk = {
        "per_season": {s: TB.season_metrics([x for x in b if x["season"] == s]) for s in seasons},
        "pooled": TB.season_metrics(b),
    }
    for name, f in (
        ("over", lambda x: x["side"] == "over"),
        ("under", lambda x: x["side"] == "under"),
        ("novdec", lambda x: x["novdec"]),
        ("janmar", lambda x: not x["novdec"]),
        ("no_d1", lambda x: not x["played_d1"]),
        ("fav", lambda x: x["fav"] is True),
        ("dog", lambda x: x["fav"] is False),
    ):
        blk[name] = TB.season_metrics([x for x in b if f(x)], boot=False)
    return blk


def score() -> None:
    games, fits = load_scored()
    print("fits:", fits, "games:", Counter(g["season"] for g in games))
    res: dict = {"fits": fits, "rules": {}, "baselines": {}}
    for r in RE.RULES:
        seasons = OPENER_SEASONS if r == "R3" else GRADED
        b = [x for x in bets_for(r, games) if x["season"] in seasons]
        res["rules"][r] = rule_block(b, seasons)
    for base in sorted(set(RE.BASELINE.values())) + ["T1"]:
        seasons = OPENER_SEASONS if base == "C0@open" else GRADED
        b = [x for x in bets_for(base, games) if x["season"] in seasons]
        res["baselines"][base] = rule_block(b, seasons)
    hr = S.holm({r: res["rules"][r]["pooled"]["p"] for r in RE.RULES})
    verdict = {}
    for r in RE.RULES:
        per = res["rules"][r]["per_season"]
        ns = len(per)
        pos = sum(1 for v in per.values() if v["n"] and v["roi"] > 0)
        season_ok = all(v["n"] >= 100 for v in per.values()) and pos >= (2 if ns == 3 else ns)
        beats = res["rules"][r]["pooled"]["roi"] > res["baselines"][RE.BASELINE[r]]["pooled"]["roi"]
        verdict[r] = {
            "season_rule": season_ok,
            "holm": hr[r],
            "beats_baseline": beats,
            "pass": season_ok and hr[r] and beats,
            "practical": all(v["n"] >= 150 for v in per.values()),
        }
    res["verdict"] = verdict
    res["moves"] = moves(games)
    res["books_R1"] = books_r1(games)
    res["spread_info"] = spread_info(games)
    lag1, fits1 = load_scored("tm0_1")
    res["lag1"] = {
        r: {
            "fits": fits1,
            "pooled": TB.season_metrics(bets_for(r, lag1), boot=False),
            "per_season": {
                s: TB.season_metrics([x for x in bets_for(r, lag1) if x["season"] == s], boot=False)
                for s in GRADED
            },
        }
        for r in ("R4", "R5")
    }
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    report(res)


def moves(games):
    """Q4: slope of the WH move E -> N (and E -> ESPN close, E -> T) on Torvik's gap at E."""
    out = {}
    for name, mk, num, thr, close_key, sign in (
        ("M1_totals", "tot", "tvc", RE.TOT_THR, "close_tot", 1),
        ("M2_spreads", "spr", "tm", RE.SPR_THR, "close_spr", -1),
    ):
        res = {}
        for target in ("N", "close", "T"):
            per = {}
            for s in [*GRADED, "pooled"]:
                xs, ys, ds = [], [], []
                for g in games:
                    if s != "pooled" and g["season"] != s:
                        continue
                    q = g[mk]
                    keys = (RE.E,) if target == "close" else (RE.E, RE.N if target == "N" else RE.T)
                    bk = RE.e_book(q, keys)  # one book for both ends (Amendment 1)
                    if bk is None or g[num] is None:
                        continue
                    e = q[RE.E][bk]
                    if target == "close":
                        c = g[close_key]
                        end = None if c is None else sign * c
                    else:
                        end = q[keys[1]][bk][0]
                    if end is None:
                        continue
                    xs.append(g[num] - e[0])
                    ys.append(end - e[0])
                    ds.append(g["day"])
                st = RE.move_slope(xs, ys, ds, REPS, SEED)
                st["dir_n"], st["dir_share"] = RE.direction_share(xs, ys, thr)
                st["moved_share"] = float(np.mean([y != 0 for y in ys])) if ys else math.nan
                per[str(s)] = st
            res[target] = per
        prim = res["N"]
        res["pass"] = all(prim[str(s)]["b"] > 0 for s in GRADED) and prim["pooled"]["p"] < 0.025
        out[name] = res
    return out


def books_r1(games):
    """R1's rule at -1@15:00 graded at each book (descriptive)."""
    books = sorted({b for g in games for b in g["tot"].get(RE.E, {})})
    out = {}
    for bk in books:
        rows = []
        for g in games:
            q = g["tot"].get(RE.E, {}).get(bk)
            if q is None:
                continue
            side = RE.torvik_side(g["tvc"], q[0], RE.TOT_THR)
            if side is None:
                continue
            pnl, win, be = S.grade(side, q[0], q[1] if side == "over" else q[2], g["final"])
            rows.append({"pnl": pnl, "win": win, "be": be, "season": g["season"]})
        out[bk] = {
            "pooled": S.summarize(rows),
            "per_season": {s: S.summarize([x for x in rows if x["season"] == s]) for s in GRADED},
        }
    return out


def spread_info(games):
    out = {}
    for s in GRADED:
        gs = [
            g
            for g in games
            if g["season"] == s and RE.WH in g["spr"].get(RE.T, {}) and g["tm"] is not None
        ]
        m = np.array([g["spr"][RE.T][RE.WH][0] for g in gs])
        tm = np.array([g["tm"] for g in gs])
        y = np.array([g["margin"] for g in gs], float)
        b, lo, hi = TT.clustered_ols((tm - m)[:, None], y - m, [g["day"] for g in gs])
        out[s] = {
            "n": len(gs),
            "mae_line": float(np.mean(np.abs(y - m))),
            "mae_torvik": float(np.mean(np.abs(y - tm))),
            "corr_gap_resid": float(np.corrcoef(tm - m, y - m)[0, 1]),
            "partial_b": float(b[0]),
            "lo": float(lo[0]),
            "hi": float(hi[0]),
        }
    return out


def pct(v):
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:+.1%}"


def line(name, blk):
    p = blk["pooled"]
    seas = " | ".join(
        f"{s}: {x['n']} {x['w']}-{x['l']}-{x['push']} {pct(x['roi'])} [{pct(x.get('roi_lo'))},{pct(x.get('roi_hi'))}] "
        f"clv {x.get('clv', math.nan):+.2f}"
        for s, x in blk["per_season"].items()
        if x["n"]
    )
    print(
        f"  {name}: pooled n {p['n']} win {p.get('win', math.nan):.3f} be {p.get('be', math.nan):.3f} "
        f"ROI {pct(p['roi'])} [{pct(p.get('roi_lo'))},{pct(p.get('roi_hi'))}] p {p.get('p', math.nan):.3f} "
        f"clv {p.get('clv', math.nan):+.2f} ({p.get('clv_pos', math.nan):.0%}>0) clv09 {p.get('clv09', math.nan):+.2f} "
        f"price_missing {p.get('price_missing')}"
    )
    print(f"      {seas}")
    print(
        "      "
        + " | ".join(
            f"{k} {blk[k]['n']} {pct(blk[k]['roi'])}"
            for k in ("over", "under", "novdec", "janmar", "no_d1", "fav", "dog")
            if blk[k]["n"]
        )
    )


def report(res):
    print("\n=== fits", res["fits"])
    print("\n=== rules")
    for r, blk in res["rules"].items():
        line(r, blk)
    print("\n=== baselines")
    for r, blk in res["baselines"].items():
        line(r, blk)
    print("\n=== verdict")
    for r, v in res["verdict"].items():
        print(f"  {r}: {v}")
    print("\n=== Q4 moves")
    for name, v in res["moves"].items():
        print(f"  {name}: PASS {v['pass']}")
        for target in ("N", "close", "T"):
            for s, st in v[target].items():
                print(
                    f"    {target} {s}: n {st['n']} slope {st['b']:+.4f} [{st['lo']:+.4f},{st['hi']:+.4f}] "
                    f"p {st['p']:.4f} dir {st['dir_n']} {st['dir_share']} moved {st['moved_share']:.2f}"
                )
    print("\n=== R1 rule by book at E")
    for bk, v in res["books_R1"].items():
        p = v["pooled"]
        print(
            f"  {bk}: n {p['n']} ROI {pct(p['roi'])} | "
            + " ".join(f"{s}:{x['n']} {pct(x['roi'])}" for s, x in v["per_season"].items())
        )
    print("\n=== spread info")
    for s, v in res["spread_info"].items():
        print(f"  {s}: {v}")
    print("\n=== R4/R5 with the <= D-1 join")
    for r, v in res["lag1"].items():
        print(
            f"  {r}: pooled {v['pooled']['n']} {pct(v['pooled']['roi'])} | "
            + " ".join(f"{s}:{x['n']} {pct(x['roi'])}" for s, x in v["per_season"].items())
        )


if __name__ == "__main__":
    {"spreads": spreads, "features": features, "outcomes": outcomes, "score": score}[sys.argv[1]]()
