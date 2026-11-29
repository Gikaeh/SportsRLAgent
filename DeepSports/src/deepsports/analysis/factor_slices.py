"""Slice-and-test helpers for betting-factor research (which bets win, by factor).

Each slice is a subset of graded bets. We test two things with a day-clustered bootstrap:
- association: does the slice's win % differ from the rest of the bets (two-sided)?
- profit: is the slice's win % above its break-even (one-sided)?
p-values use the bootstrap standard error and a normal approximation, so they are continuous and
usable in Benjamini-Hochberg across many slices. Bets are rows with `day`, `win` (1/0/None for a
push), `be` (break-even probability) and `pnl` (units per 1-unit stake).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from deepsports.analysis.et_v2_score import day_weights


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def bh(pvals: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg adjusted p-values (q-values), same order as the input. NaN stays NaN."""
    idx = [i for i, p in enumerate(pvals) if p is not None and not math.isnan(p)]
    m = len(idx)
    out = [math.nan] * len(pvals)
    if m == 0:
        return out
    order = sorted(idx, key=lambda i: pvals[i])
    q = [0.0] * m
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        prev = min(prev, pvals[i] * m / rank)
        q[rank - 1] = prev
    for rank, i in enumerate(order):
        out[i] = min(1.0, q[rank])
    return out


def bucket(x: float | None, edges: Sequence[float], labels: Sequence[str]) -> str | None:
    """labels[k] for edges[k-1] <= x < edges[k]; len(labels) == len(edges) + 1; None for NaN."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    if len(labels) != len(edges) + 1:
        raise ValueError("need len(labels) == len(edges) + 1")
    for k, e in enumerate(edges):
        if x < e:
            return labels[k]
    return labels[-1]


def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    w = sum(1 for r in rows if r["win"] == 1)
    lo = sum(1 for r in rows if r["win"] == 0)
    dec = [r for r in rows if r["win"] is not None]
    return {
        "n": n,
        "w": w,
        "l": lo,
        "p": n - w - lo,
        "win": w / (w + lo) if w + lo else math.nan,
        "be": float(np.mean([r["be"] for r in dec])) if dec else math.nan,
        "roi": sum(r["pnl"] for r in rows) / n if n else math.nan,
    }


class ClusteredBoot:
    """Day-clustered bootstrap over a fixed bet set; slices are boolean masks over it."""

    def __init__(self, rows: Sequence[Mapping[str, Any]], reps: int = 4000, seed: int = 0):
        self.n = len(rows)
        self.w, self.idx = day_weights([r["day"] for r in rows], reps, seed)
        self.k = self.w.shape[1]
        self.dec = np.array([r["win"] is not None for r in rows])
        self.win = np.array([0.0 if r["win"] is None else float(r["win"]) for r in rows])
        self.be = np.array([float(r["be"]) for r in rows])
        self.pnl = np.array([float(r["pnl"]) for r in rows])

    def _agg(self, x: np.ndarray, mask: np.ndarray) -> np.ndarray:
        return self.w @ np.bincount(self.idx[mask], weights=x[mask], minlength=self.k)

    def stats(self, mask: Sequence[bool]) -> dict[str, float]:
        m = np.asarray(mask, bool)
        rest = ~m
        out: dict[str, float] = {}
        if m.sum() == 0:
            return {
                k: math.nan for k in ("roi_lo", "roi_hi", "diff", "p_diff", "edge_be", "p_profit")
            }
        cnt = self._agg(np.ones(self.n), m)
        roi = self._agg(self.pnl, m) / np.maximum(cnt, 1)
        out["roi_lo"], out["roi_hi"] = (float(v) for v in np.percentile(roi, [2.5, 97.5]))
        md = m & self.dec
        nd = np.maximum(self._agg(np.ones(self.n), md), 1)
        wr = self._agg(self.win, md) / nd
        br = self._agg(self.be, md) / nd
        # profit: win % above break-even (one-sided)
        est = float(self.win[md].mean() - self.be[md].mean()) if md.any() else math.nan
        se = float(np.std(wr - br))
        out["edge_be"] = est
        out["p_profit"] = 1.0 - _phi(est / se) if se > 0 else math.nan
        # association: slice vs the rest (two-sided)
        rd = rest & self.dec
        if rd.any() and md.any():
            wr2 = self._agg(self.win, rd) / np.maximum(self._agg(np.ones(self.n), rd), 1)
            diff = float(self.win[md].mean() - self.win[rd].mean())
            se2 = float(np.std(wr - wr2))
            out["diff"] = diff
            out["p_diff"] = 2.0 * (1.0 - _phi(abs(diff) / se2)) if se2 > 0 else math.nan
        else:
            out["diff"], out["p_diff"] = math.nan, math.nan
        return out


def eb_shrink(wins: Sequence[int], ns: Sequence[int]) -> tuple[list[float], float, float]:
    """Beta-binomial empirical Bayes: (shrunk win rates, prior mean, prior strength kappa).
    kappa is from the method of moments; inf (full pooling) when there's no excess variance."""
    w = np.asarray(wins, float)
    n = np.asarray(ns, float)
    keep = n > 0
    p0 = w[keep].sum() / n[keep].sum()
    rates = w[keep] / n[keep]
    obs_var = float(np.average((rates - p0) ** 2, weights=n[keep]))
    binom_var = float(p0 * (1 - p0) * np.mean(1.0 / n[keep]))
    tau2 = obs_var - binom_var
    if tau2 <= 0:
        return [p0] * len(w), float(p0), math.inf
    kappa = p0 * (1 - p0) / tau2 - 1
    kappa = max(kappa, 1e-9)
    shrunk = [(wi + kappa * p0) / (ni + kappa) for wi, ni in zip(w, n, strict=True)]
    return [float(x) for x in shrunk], float(p0), float(kappa)


def split_half_corr(
    rows: Sequence[Mapping[str, Any]],
    keys: Callable[[Mapping[str, Any]], Sequence[str]],
    half: Callable[[Mapping[str, Any]], int],
    min_n: int = 10,
    perms: int = 2000,
    seed: int = 0,
) -> dict[str, float]:
    """Do groups (teams, conferences) that win more in half 0 also win more in half 1?
    Weighted correlation of group win % across the two halves (groups with >= min_n decided bets
    in each half) and a permutation p (outcomes shuffled within each half; one-sided, r > 0)."""
    dec = [r for r in rows if r["win"] is not None]
    rng = np.random.default_rng(seed)

    def corr(wins: np.ndarray) -> tuple[float, int]:
        acc: dict[str, list[list[float]]] = {}
        for r, wv in zip(dec, wins, strict=True):
            for g in keys(r):
                a = acc.setdefault(g, [[0.0, 0.0], [0.0, 0.0]])
                a[half(r)][0] += wv
                a[half(r)][1] += 1
        xs, ys, ws = [], [], []
        for a in acc.values():
            if a[0][1] >= min_n and a[1][1] >= min_n:
                xs.append(a[0][0] / a[0][1])
                ys.append(a[1][0] / a[1][1])
                ws.append(min(a[0][1], a[1][1]))
        if len(xs) < 3:
            return math.nan, len(xs)
        x, y, wt = np.array(xs), np.array(ys), np.array(ws)
        mx, my = np.average(x, weights=wt), np.average(y, weights=wt)
        cov = np.average((x - mx) * (y - my), weights=wt)
        sx = math.sqrt(np.average((x - mx) ** 2, weights=wt))
        sy = math.sqrt(np.average((y - my) ** 2, weights=wt))
        return (float(cov / (sx * sy)) if sx > 0 and sy > 0 else math.nan), len(xs)

    wins = np.array([float(r["win"]) for r in dec])
    halves = np.array([half(r) for r in dec])
    r0, ng = corr(wins)
    if math.isnan(r0):
        return {"r": r0, "groups": ng, "p": math.nan}
    hits = 0
    for _ in range(perms):
        pw = wins.copy()
        for h in (0, 1):
            sel = np.where(halves == h)[0]
            pw[sel] = rng.permutation(pw[sel])
        rp, _ = corr(pw)
        hits += rp >= r0
    return {"r": r0, "groups": ng, "p": (hits + 1) / (perms + 1)}
