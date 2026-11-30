"""Leg-level meta-model helpers for the 2026-11-29 parlay study
(`docs/results/2026-11-29-parlay-meta-model.md`): prices, no-vig probabilities, leg grading,
team to-date aggregates with a strict time cutoff, walk-forward fitting with config selection on
training seasons only, scoring (log loss, Brier, calibration), ROI with a day-clustered bootstrap,
and top-k nightly parlay evaluation.

Everything is pure (numpy + scikit-learn); the scripts under
`/Volumes/ExFATStorag/DeepSports/reports/research/2026-11-29-parlay/meta-model/` load the data.

Conventions: one row per game x market, oriented to the "first" side (over for totals, home for
spreads); y = 1 when that side wins, 0 when it loses, NaN for a push. A leg is (row, side) with
side +1 (first side) or -1 (other side); its probability is p or 1 - p.
"""

from __future__ import annotations

import bisect
import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np

# ---------------------------------------------------------------- prices


def decimal(price: float | None) -> float:
    """American price -> decimal odds (-110 -> 1.909). Missing -> -110."""
    if price is None or (isinstance(price, float) and math.isnan(price)):
        price = -110
    price = float(price)
    return 1 + (price / 100 if price > 0 else 100 / -price)


def breakeven(price: float | None) -> float:
    return 1 / decimal(price)


def novig(price_a: float | None, price_b: float | None) -> float:
    """Proportional no-vig probability of side a."""
    ia, ib = breakeven(price_a), breakeven(price_b)
    return ia / (ia + ib)


def logit(p: np.ndarray | float) -> np.ndarray | float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def grade(diff: float | None) -> float:
    """First side's result from (score - line) oriented to it: 1 win, 0 loss, NaN push/missing."""
    if diff is None or (isinstance(diff, float) and math.isnan(diff)):
        return math.nan
    if diff > 0:
        return 1.0
    if diff < 0:
        return 0.0
    return math.nan


# ---------------------------------------------------------------- team to-date aggregates


@dataclass
class TeamToDate:
    """Season-to-date sums per (team, season), queried with a strict known-by cutoff.

    `add(team, season, known_at, values)` records one finished game, known from `known_at`
    (tip + finish lag). `query(team, season, t)` sums every game known strictly before `t`.
    """

    keys: tuple[str, ...]
    _rows: dict[tuple[str, int], list[tuple[datetime, tuple[float, ...]]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    _built: dict[tuple[str, int], tuple[list[datetime], np.ndarray, np.ndarray]] = field(
        default_factory=dict
    )

    def add(
        self, team: str, season: int, known_at: datetime, values: Mapping[str, float | None]
    ) -> None:
        self._rows[(team, season)].append((known_at, tuple(_nan(values.get(k)) for k in self.keys)))
        self._built.pop((team, season), None)

    def _build(self, k: tuple[str, int]):
        if k not in self._built:
            rows = sorted(self._rows.get(k, []), key=lambda r: r[0])
            times = [r[0] for r in rows]
            v = np.array([r[1] for r in rows], dtype=float).reshape(len(rows), len(self.keys))
            ok = ~np.isnan(v)
            sums = np.vstack([np.zeros(len(self.keys)), np.cumsum(np.where(ok, v, 0.0), axis=0)])
            cnts = np.vstack([np.zeros(len(self.keys)), np.cumsum(ok, axis=0)])
            self._built[k] = (times, sums, cnts)
        return self._built[k]

    def query(self, team: str, season: int, t: datetime) -> tuple[int, dict[str, float]]:
        """(games known before t, {key: mean over those games with a value, NaN if none})."""
        times, sums, cnts = self._build((team, season))
        i = bisect.bisect_left(times, t)
        with np.errstate(invalid="ignore", divide="ignore"):
            means = sums[i] / cnts[i]
        return i, {
            k: float(means[j]) if cnts[i][j] > 0 else math.nan for j, k in enumerate(self.keys)
        }


def _nan(v: Any) -> float:
    if v is None:
        return math.nan
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


# ---------------------------------------------------------------- scoring


def log_loss(y: np.ndarray, p: np.ndarray) -> float:
    m = ~np.isnan(y)
    p = np.clip(p[m], 1e-6, 1 - 1e-6)
    y = y[m]
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y: np.ndarray, p: np.ndarray) -> float:
    m = ~np.isnan(y)
    return float(np.mean((p[m] - y[m]) ** 2))


def calibration(y: np.ndarray, p: np.ndarray, bins: Sequence[float]) -> list[dict[str, float]]:
    """Per bin of p: n, mean p, observed rate. Bins are edges, e.g. [0, .45, .5, .55, 1]."""
    m = ~np.isnan(y)
    y, p = y[m], p[m]
    out = []
    for lo, hi in zip(bins[:-1], bins[1:], strict=True):
        s = (p >= lo) & (p < hi) if hi < bins[-1] else (p >= lo) & (p <= hi)
        if s.sum():
            out.append(
                {
                    "lo": lo,
                    "hi": hi,
                    "n": int(s.sum()),
                    "p": float(p[s].mean()),
                    "obs": float(y[s].mean()),
                }
            )
    return out


def leg_profit(won: np.ndarray, price: np.ndarray) -> np.ndarray:
    """Profit per 1 unit: decimal - 1 on a win, -1 on a loss, 0 on a push (won NaN)."""
    dec = np.array([decimal(x) for x in price])
    return np.where(np.isnan(won), 0.0, np.where(won == 1, dec - 1, -1.0))


def clustered_ci(
    values: np.ndarray,
    clusters: Sequence[Any],
    stat: Callable[[np.ndarray], float] = np.mean,
    n_boot: int = 4000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Point estimate and 95% CI of `stat(values)`, resampling whole clusters (game days)."""
    values = np.asarray(values, dtype=float)
    if len(values) == 0:
        return math.nan, math.nan, math.nan
    idx = defaultdict(list)
    for i, c in enumerate(clusters):
        idx[c].append(i)
    groups = [np.array(v) for v in idx.values()]
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(groups), len(groups))
        boots.append(stat(values[np.concatenate([groups[j] for j in pick])]))
    return float(stat(values)), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def roi_summary(
    won: np.ndarray, price: np.ndarray, days: Sequence[Any], n_boot: int = 4000
) -> dict[str, Any]:
    won = np.asarray(won, dtype=float)
    prof = leg_profit(won, np.asarray(price, dtype=float))
    roi, lo, hi = clustered_ci(prof, days, n_boot=n_boot) if len(prof) else (math.nan,) * 3
    w = int(np.nansum(won == 1))
    lo_ = int(np.nansum(won == 0))
    return {
        "n": int(len(won)),
        "w": w,
        "l": lo_,
        "p": int(np.isnan(won).sum()),
        "win_pct": w / (w + lo_) if w + lo_ else math.nan,
        "roi": roi,
        "lo": lo,
        "hi": hi,
    }


# ---------------------------------------------------------------- models


@dataclass(frozen=True)
class Config:
    name: str
    kind: str  # "lr" | "gb"
    params: tuple[tuple[str, Any], ...] = ()


class Clip:
    """Winsorize each column to its training 1st-99th percentiles and drop columns that are all
    NaN in training (a test value far outside the training range must not extrapolate)."""

    def __init__(self, q: float = 1.0):
        self.q = q

    def fit(self, X: np.ndarray, y: Any = None) -> Clip:
        X = np.asarray(X, dtype=float)
        self.keep_ = np.where((~np.isnan(X)).any(axis=0))[0]
        Xk = X[:, self.keep_]
        self.lo_ = np.nanpercentile(Xk, self.q, axis=0)
        self.hi_ = np.nanpercentile(Xk, 100 - self.q, axis=0)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        Xk = np.asarray(X, dtype=float)[:, self.keep_]
        return np.where(np.isnan(Xk), np.nan, np.clip(Xk, self.lo_, self.hi_))

    def fit_transform(self, X: np.ndarray, y: Any = None) -> np.ndarray:
        return self.fit(X, y).transform(X)

    def get_params(self, deep: bool = True) -> dict[str, Any]:
        return {"q": self.q}

    def set_params(self, **kw: Any) -> Clip:
        self.q = kw.get("q", self.q)
        return self


def make_model(cfg: Config):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    p = dict(cfg.params)
    if cfg.kind == "lr":
        return make_pipeline(
            Clip(),
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(C=p.get("C", 0.03), max_iter=2000),
        )
    if cfg.kind == "gb":
        return make_pipeline(
            Clip(),
            HistGradientBoostingClassifier(
                max_depth=p.get("max_depth", 2),
                learning_rate=p.get("lr", 0.03),
                max_iter=p.get("iters", 150),
                min_samples_leaf=p.get("leaf", 300),
                l2_regularization=p.get("l2", 10.0),
                random_state=0,
            ),
        )
    raise ValueError(cfg.kind)


def fit_predict(cfg: Config, X_tr: np.ndarray, y_tr: np.ndarray, X_te: np.ndarray) -> np.ndarray:
    m = ~np.isnan(y_tr)
    model = make_model(cfg)
    model.fit(X_tr[m], y_tr[m].astype(int))
    return model.predict_proba(X_te)[:, 1]


def inner_oos(
    cfg: Config, X: np.ndarray, y: np.ndarray, season: np.ndarray, train_seasons: Sequence[int]
) -> np.ndarray:
    """Walk-forward OOS predictions inside the training seasons: each season after the first is
    predicted from the seasons before it. Rows of the first season are NaN."""
    out = np.full(len(y), np.nan)
    ss = sorted(train_seasons)
    for s in ss[1:]:
        tr = np.isin(season, [x for x in ss if x < s])
        te = season == s
        out[te] = fit_predict(cfg, X[tr], y[tr], X[te])
    return out


def pick_side(
    p: np.ndarray, price_a: np.ndarray, price_b: np.ndarray, margin: float
) -> tuple[np.ndarray, np.ndarray]:
    """Per row: side (+1 first, -1 other, 0 none) whose model p beats break-even by >= margin,
    and that side's edge over break-even."""
    be_a = np.array([breakeven(x) for x in price_a])
    be_b = np.array([breakeven(x) for x in price_b])
    ea, eb = p - be_a, (1 - p) - be_b
    side = np.where((ea >= margin) & (ea >= eb), 1, np.where(eb >= margin, -1, 0))
    return side, np.where(side == 1, ea, np.where(side == -1, eb, np.nan))


def side_result(y: np.ndarray, side: np.ndarray) -> np.ndarray:
    return np.where(side == 1, y, np.where(side == -1, 1 - y, np.nan))


def side_price(price_a: np.ndarray, price_b: np.ndarray, side: np.ndarray) -> np.ndarray:
    return np.where(side == 1, price_a, price_b).astype(float)


def choose_margin(
    p: np.ndarray,
    y: np.ndarray,
    price_a: np.ndarray,
    price_b: np.ndarray,
    margins: Sequence[float],
    min_bets: int = 150,
) -> tuple[float | None, dict[float, dict[str, float]]]:
    """Margin with the best ROI on (inner OOS) rows; None when no margin with >= min_bets is > 0."""
    ok = ~np.isnan(p)
    table = {}
    best, best_roi = None, 0.0
    for mg in margins:
        side, _ = pick_side(p[ok], price_a[ok], price_b[ok], mg)
        s = side != 0
        won = side_result(y[ok][s], side[s])
        prof = leg_profit(won, side_price(price_a[ok][s], price_b[ok][s], side[s]))
        roi = float(prof.mean()) if len(prof) else math.nan
        table[mg] = {"n": int(s.sum()), "roi": roi}
        if s.sum() >= min_bets and roi > best_roi:
            best, best_roi = mg, roi
    return best, table


# ---------------------------------------------------------------- parlays


def nightly_topk(
    legs: Sequence[Mapping[str, Any]],
    k: int,
    key: str = "p",
    one_per_game: bool = True,
) -> dict[Any, list[Mapping[str, Any]]]:
    """Per night, the k legs with the highest `key` (at most one leg per game). Nights with fewer
    than k legs are skipped. Each leg needs `night`, `game`, `key`."""
    by = defaultdict(list)
    for leg in legs:
        by[leg["night"]].append(leg)
    out = {}
    for night, ls in by.items():
        ls = sorted(ls, key=lambda x: -x[key])
        seen, pick = set(), []
        for leg in ls:
            if one_per_game and leg["game"] in seen:
                continue
            seen.add(leg["game"])
            pick.append(leg)
            if len(pick) == k:
                break
        if len(pick) == k:
            out[night] = pick
    return out


def ticket(legs: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """A parlay of `legs` (each with won 1/0/NaN, price, p, p_mkt). Pushed legs drop out.
    Returns hit (1/0), payout multiple (decimal product, 0 if lost), model and market products."""
    live = [x for x in legs if not math.isnan(x["won"])]
    hit = float(all(x["won"] == 1 for x in live))
    dec = float(np.prod([decimal(x["price"]) for x in live])) if live else 1.0
    return {
        "hit": hit,
        "payout": dec * hit,
        "dec": dec,
        "p_model": float(np.prod([x["p"] for x in live])) if live else 1.0,
        "p_mkt": float(np.prod([x["p_mkt"] for x in live])) if live else 1.0,
        "legs": len(live),
    }
