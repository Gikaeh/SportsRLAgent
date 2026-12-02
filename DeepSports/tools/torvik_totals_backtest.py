"""Torvik T-Rank night-before totals backtest.

Pre-registration: docs/results/2026-12-02-torvik-totals-preregistration.md. Read-only: reuses the
et-v2 phase-2 inputs (lines.json, models.json, outcomes.json, built from the warehouse on 2026-11-23)
and the cbbdata Torvik archive. Writes only under OUT on the external drive.

  uv run python tools/torvik_totals_backtest.py features  # NO outcomes: join, coverage, counts
  uv run python tools/torvik_totals_backtest.py score     # outcomes: the results doc numbers
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np

from deepsports import config
from deepsports.analysis import et_v2_lines as L
from deepsports.analysis import et_v2_score as S
from deepsports.analysis import torvik_totals as TT

ET2 = Path("/Volumes/ExFATStorag/DeepSports/work/et-v2-2026-11-23")
SC = ET2 / "scoring"
OUT = Path("/Volumes/ExFATStorag/DeepSports/work/torvik-totals-2026-12-02")
ARCHIVE = config.ROOT / "data" / "raw" / "cbbdata" / "torvik_archive"
TEAM_MAP = config.ROOT / "config" / "torvik_teams.csv"
WH, DK = "williamhill_us", "draftkings"
GRADED = [2023, 2024, 2025]
FIT_FROM = 2022
REPS, SEED = 10_000, 0


def torvik_index() -> TT.TorvikIndex:
    names = defaultdict(list)  # torvik name -> [(first, last, espn id)]
    with open(TEAM_MAP) as f:
        team_rows = list(csv.DictReader(f))
    for r in team_rows:
        if r["espn_team_id"]:
            names[r["torvik_team"]].append(
                (int(r["first_season"]), int(r["last_season"]), r["espn_team_id"])
            )
    con = duckdb.connect()
    rows = []
    for y in range(FIT_FROM, 2026):
        q = f"SELECT team, year, date, adj_o, adj_d, adj_tempo FROM '{ARCHIVE}/{y}.parquet'"
        for team, year, d, o, dd, t in con.execute(q).fetchall():
            tid = next((i for a, b, i in names.get(team, []) if a <= year <= b), None)
            rows.append(
                {
                    "espn_team_id": tid,
                    "year": year,
                    "date": d,
                    "adj_o": o,
                    "adj_d": dd,
                    "adj_tempo": t,
                }
            )
    return TT.TorvikIndex(rows)


def universe(require=None):
    """The et-v2 universe (s5_score.py filters); outcome filter only if `require` is given."""
    models = json.loads((SC / "models.json").read_text())
    lines = json.loads((SC / "lines.json").read_text())
    con = duckdb.connect()
    listed = {
        r[0]
        for r in con.execute(f"SELECT team_id FROM '{ET2}/teams.parquet' WHERE listed").fetchall()
    }
    out = []
    for gid, m in models.items():
        if m["home"] not in listed or m["away"] not in listed or m["season_type"] not in (2, 3):
            continue
        if m["status"] in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            continue
        if m["season"] == 2022 and m["day"] < "2021-12-01":
            continue
        if datetime.fromisoformat(m["start"]) < datetime.fromisoformat(m["T"]) + timedelta(
            minutes=60
        ):
            continue
        if m["ds"] is None or m["mb"] is None or m["season"] > 2025:
            continue
        if require is not None and gid not in require:
            continue
        lg = lines.get(gid, {})
        out.append(
            {
                **m,
                "game_id": gid,
                "lines": {b: tuple(v) for b, v in lg.get(L.T_KEY, {}).items()},
                "l0900": {b: v[0] for b, v in lg.get("0@09:00", {}).items()},
            }
        )
    return out


def add_tv(games, idx):
    for g in games:
        d = date.fromisoformat(g["day"])
        g["tv"] = idx.total(g["home"], g["away"], g["season"], d, TT.LAG_DAYS)
        g["tv1"] = idx.total(g["home"], g["away"], g["season"], d, 1)


def features() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    games = universe()
    add_tv(games, torvik_index())
    (OUT / "torvik.json").write_text(
        json.dumps({g["game_id"]: {"tv": g["tv"], "tv1": g["tv1"]} for g in games})
    )
    # coverage + counts with bias = 0 (no outcomes)
    for s in [2022, *GRADED]:
        gs = [g for g in games if g["season"] == s]
        wh = [g for g in gs if WH in g["lines"]]
        tv = [g for g in wh if g["tv"] is not None]
        gap = [g["tv"] - g["lines"][WH][0] for g in tv]
        line = (
            f"{s}: universe {len(gs)}, WH at T {len(wh)}, +TV {len(tv)} ({len(tv) / len(wh):.1%})"
        )
        if gap:
            line += f", TV - L mean {np.mean(gap):+.2f} sd {np.std(gap):.2f}"
        print(line)
        if s in GRADED:
            for g in gs:
                g["tvc"] = g["tv"]
            c = Counter(r for g in gs for r in ("C0", "T1", "T2", "T3") if TT.pick(r, g, WH))
            print("   counts (bias 0):", dict(c))


def season_metrics(bets, boot=True):
    s = S.summarize(bets)
    if not bets:
        s.update(p=1.0, roi_lo=math.nan, roi_hi=math.nan, roi=0.0)  # no bets: no evidence
        return s
    cw = [x["cwin"] for x in bets if x["cwin"] is not None]
    clv = [x["clv"] for x in bets if x["clv"] is not None]
    c09 = [x["clv09"] for x in bets if x["clv09"] is not None]
    s.update(
        win_close=float(np.mean(cw)) if cw else math.nan,
        clv=float(np.mean(clv)) if clv else math.nan,
        clv_pos=float(np.mean([v > 0 for v in clv])) if clv else math.nan,
        clv09=float(np.mean(c09)) if c09 else math.nan,
        price_missing=sum(x["price_missing"] for x in bets),
    )
    if boot:
        s.update(
            S.boot_stats(
                [x["day"] for x in bets],
                [x["pnl"] for x in bets],
                [math.nan if x["win"] is None else x["win"] for x in bets],
                [x["be"] for x in bets],
                REPS,
                SEED,
            )
        )
    return s


def score() -> None:
    outc = json.loads((SC / "outcomes.json").read_text())
    tvj = json.loads((OUT / "torvik.json").read_text())
    games = universe(require=outc)
    for g in games:
        g.update(tvj[g["game_id"]])
        g["final"], g["close"] = outc[g["game_id"]]["final"], outc[g["game_id"]]["close"]
    print(
        "universe with outcome:",
        len(games),
        {s: sum(g["season"] == s for g in games) for s in [2022, *GRADED]},
    )

    def prepare(tvkey):
        """bias, tvc and fits per test season for the TV column `tvkey`."""
        info = {}
        for s in GRADED:
            prior = [g for g in games if g["season"] < s and g[tvkey] is not None]
            bias = TT.fit_bias((g[tvkey], g["final"]) for g in prior)
            for g in games:
                if g["season"] == s:
                    g["tvc"] = None if g[tvkey] is None else g[tvkey] + bias
            for g in prior:  # tvc of prior games, corrected with the same (season-S) bias
                g["_tvc_fit"] = g[tvkey] + bias
            fit_rows = [g for g in prior if WH in g["lines"]]
            t4 = TT.fit_stack(
                (g["ds"], g["mb"], g["_tvc_fit"], g["lines"][WH][0], g["final"]) for g in fit_rows
            )
            t5 = TT.fit_stack((g["_tvc_fit"], g["lines"][WH][0], g["final"]) for g in fit_rows)
            c5 = TT.fit_stack((g["ds"], g["mb"], g["lines"][WH][0], g["final"]) for g in fit_rows)
            info[s] = {
                "bias": bias,
                "n_bias": len(prior),
                "n_fit": len(fit_rows),
                "T4": t4,
                "T5": t5,
                "C5": c5,
            }
        return info

    def bets_for(rule, info, book=WH, seasons=GRADED, tvkey="tv"):
        out = []
        for s in seasons:
            bias = info[s]["bias"]
            for g in games:
                if g["season"] != s:
                    continue
                g["tvc"] = None if g[tvkey] is None else g[tvkey] + bias
                side = TT.pick(rule, g, book, info[s])
                if side is None:
                    continue
                pt, op, up = g["lines"][book]
                price = op if side == "over" else up
                pnl, win, be = S.grade(side, pt, price, g["final"])
                cwin = None
                if g["close"] is not None:
                    cwin = S.grade(side, g["close"], -110, g["final"])[1]
                l09 = g["l0900"].get(book)
                out.append(
                    {
                        "season": s,
                        "day": g["day"],
                        "side": side,
                        "pnl": pnl,
                        "win": win,
                        "be": be,
                        "price_missing": price is None,
                        "cwin": cwin,
                        "clv": S.toward(side, pt, g["close"]) if g["close"] is not None else None,
                        "clv09": S.toward(side, pt, l09) if l09 is not None else None,
                        "played_d1": g["played_d1"],
                    }
                )
        return out

    res = {"primary": {}, "secondary": {}}
    for tvkey, label in (("tv", "primary"), ("tv1", "secondary_lag1")):
        info = prepare(tvkey)
        block = {"fits": {str(s): v for s, v in info.items()}, "rules": {}}
        for rule in ("C0", *TT.RULES):
            b = bets_for(rule, info, tvkey=tvkey)
            block["rules"][rule] = {
                "per_season": {
                    s: season_metrics([x for x in b if x["season"] == s]) for s in GRADED
                },
                "pooled": season_metrics(b),
                "over": season_metrics([x for x in b if x["side"] == "over"], boot=False),
                "under": season_metrics([x for x in b if x["side"] == "under"], boot=False),
                "no_d1": season_metrics([x for x in b if not x["played_d1"]], boot=False),
            }
            if label == "primary" and rule in ("C0", "T1", "T2", "T3"):
                bd = bets_for(rule, info, book=DK, tvkey=tvkey)
                block["rules"][rule]["at_dk"] = {
                    "pooled": season_metrics(bd, boot=False),
                    "per_season": {
                        s: season_metrics([x for x in bd if x["season"] == s], boot=False)
                        for s in GRADED
                    },
                }
        if label == "primary":
            res["primary"] = block
            res["info_test"] = info_test(games, info)
        else:
            res["secondary"] = block

    blk = res["primary"]["rules"]
    pv = {r: blk[r]["pooled"]["p"] for r in TT.RULES}
    hr = S.holm(pv)
    c0 = blk["C0"]["pooled"]["roi"]
    verdict = {}
    for r in TT.RULES:
        per = blk[r]["per_season"]
        p1 = all(per[s]["n"] >= 100 and per[s]["roi"] > 0 for s in GRADED)
        p3 = blk[r]["pooled"]["roi"] > c0
        verdict[r] = {
            "season_rule": p1,
            "holm": hr[r],
            "beats_c0": p3,
            "pass": p1 and hr[r] and p3,
            "practical": all(per[s]["n"] >= 150 for s in GRADED),
        }
    res["verdict"] = verdict
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    report(res)


def info_test(games, info):
    """OOS MAE/RMSE of the final for L, L + C5 fit, L + T4 fit; in-season partial OLS."""
    out = {}
    for s in GRADED:
        gs = [g for g in games if g["season"] == s and WH in g["lines"] and g["tv"] is not None]
        bias = info[s]["bias"]
        line = np.array([g["lines"][WH][0] for g in gs])
        final = np.array([g["final"] for g in gs], float)
        x = np.array([[g["ds"], g["mb"], g["tv"] + bias] for g in gs]) - line[:, None]
        preds = {
            "L": line,
            "L+C5(DS,MB)": line + x[:, :2] @ np.array(info[s]["C5"]),
            "L+T4(DS,MB,TVc)": line + x @ np.array(info[s]["T4"]),
        }
        err = {
            k: {
                "mae": float(np.mean(abs(final - v))),
                "rmse": float(np.sqrt(np.mean((final - v) ** 2))),
            }
            for k, v in preds.items()
        }
        b, lo, hi = TT.clustered_ols(x, final - line, [g["day"] for g in gs])
        out[s] = {
            "n": len(gs),
            "err": err,
            "partial_b": b.tolist(),
            "lo": lo.tolist(),
            "hi": hi.tolist(),
        }
    return out


def pct(v):
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:+.1%}"


def report(res):
    for label in ("primary", "secondary"):
        blk = res[label]
        print(f"\n=== {label}")
        for s, f in blk["fits"].items():
            fm = {
                k: (None if v is None else [round(x, 3) for x in v])
                for k, v in f.items()
                if k in ("T4", "T5", "C5")
            }
            print(f"  fit {s}: bias {f['bias']:+.2f} (n {f['n_bias']}), stack n {f['n_fit']}, {fm}")
        for r, v in blk["rules"].items():
            p = v["pooled"]
            seas = " | ".join(
                f"{s}: {x['n']} {x['w']}-{x['l']}-{x['push']} {pct(x['roi'])} [{pct(x.get('roi_lo'))},{pct(x.get('roi_hi'))}] "
                f"clv {x.get('clv', math.nan):+.2f} wc {x.get('win_close', math.nan):.3f}"
                for s, x in v["per_season"].items()
                if x["n"]
            )
            print(
                f"  {r}: pooled n {p['n']} win {p.get('win', math.nan):.3f} be {p.get('be', math.nan):.3f} ROI {pct(p['roi'])} "
                f"[{pct(p.get('roi_lo'))},{pct(p.get('roi_hi'))}] p {p.get('p', math.nan):.3f} clv {p.get('clv', math.nan):+.2f} "
                f"clv09 {p.get('clv09', math.nan):+.2f}"
            )
            print(f"      {seas}")
            print(
                f"      over {v['over']['n']} {pct(v['over']['roi'])} | under {v['under']['n']} {pct(v['under']['roi'])} | "
                f"no-D-1 {v['no_d1']['n']} {pct(v['no_d1']['roi'])}"
            )
            if "at_dk" in v:
                dk = v["at_dk"]
                print(
                    f"      at DK: {dk['pooled']['n']} {pct(dk['pooled']['roi'])} | "
                    + " ".join(f"{s}:{x['n']} {pct(x['roi'])}" for s, x in dk["per_season"].items())
                )
    print("\n=== info test")
    for s, v in res["info_test"].items():
        e = ", ".join(f"{k} MAE {x['mae']:.3f} RMSE {x['rmse']:.3f}" for k, x in v["err"].items())
        b = ", ".join(
            f"{n} {b:+.3f} [{lo:+.3f},{hi:+.3f}]"
            for n, b, lo, hi in zip(
                ("DS", "MB", "TVc"), v["partial_b"], v["lo"], v["hi"], strict=True
            )
        )
        print(f"  {s} n {v['n']}: {e}\n     partial: {b}")
    print("\n=== verdict")
    for r, v in res["verdict"].items():
        print(f"  {r}: {v}")


if __name__ == "__main__":
    {"features": features, "score": score}[sys.argv[1]]()
