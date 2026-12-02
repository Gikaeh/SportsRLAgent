"""`et-v1-luck`: watch-only shadow of the et-v1 night-before college totals rule (pure logic).

Pre-registration: docs/results/2026-11-30-ncaab-luck-shadow-preregistration.md (owner-approved
2026-11-29). Built like `et-v1-alt` (`early_totals_alt.py`): et-v1's exact rule
(`early_totals.find_bets`: same games, MB export, WH lines, prices, timing) with the
`ncaab-v1.1luck` total (ncaab-v1 + shooting luck in the total model) in place of `ncaab-v1`'s.
Where et-v1 uses `ncaab-v1-early` the shadow uses it too, and a missing or stale luck row falls back
to the v1 number. Logged in the same 21:00 run to `luck/`; its summary goes to stderr, so et-v1's
(and et-v1-alt's) files, stdout and exit code are unchanged.

Pre-registered comparison (graded with `early-totals grade --luck`), 2026-27 games through
VERDICT_THROUGH, no early stop:
- primary 1: total MAE, ncaab-v1.1luck minus ncaab-v1, paired on every graded game with both
  versions (latest pre-tip row of each); pass if <= 0;
- primary 2: et-v1-luck minus et-v1 units on the differing bets of paired nights (and each rule's
  ROI at the logged WH price); pass if >= 0;
- secondary: slope of (actual - model) on game luck, each version (target: |luck| < |v1|).
PASS = both primaries; a pass makes ncaab-v1.1luck a candidate for the next DS college version
(an owner decision, after et-v1's own 300-bet verdict). Anything else = FAIL: drop the shadow.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from deepsports.analysis import early_totals as et
from deepsports.analysis import early_totals_alt as eta

LUCK_RULE_VERSION = "et-v1-luck"
LUCK_DS_VERSION = "ncaab-v1.1luck"
BASE_DS_VERSION = eta.BASE_DS_VERSION
SEASON_YEAR = 2027  # 2026-27
VERDICT_THROUGH = date(2027, 3, 8)


def luck_ds_preds(
    base: Mapping[str, Mapping[str, Any]], luck: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """(DS predictions for et-v1-luck, counts): et-v1's per-game DS prediction with the latest
    ncaab-v1.1luck row swapped in where et-v1 uses ncaab-v1 (fallback rules as et-v1-alt)."""
    out: dict[str, dict[str, Any]] = {}
    counts = {"luck": 0, "fallback_v1": 0, "other": 0}
    for gid, p in base.items():
        a = luck.get(gid)
        if p.get("model_version") != BASE_DS_VERSION:
            counts["other"] += 1
            out[gid] = dict(p)
        elif a is None or a.get("pred_total") is None or eta._stale(a, p):
            counts["fallback_v1"] += 1
            out[gid] = dict(p)
        else:
            counts["luck"] += 1
            out[gid] = dict(a) | {"model_version": LUCK_DS_VERSION}
    return out, counts


def find_luck_bets(games, base_preds, luck_preds, mb_export, early, now, game_date):
    """et-v1's `find_bets` on the luck DS numbers; rows carry rule_version et-v1-luck."""
    preds, used = luck_ds_preds(base_preds, luck_preds)
    bets, counts = et.find_bets(games, preds, mb_export, early, now, game_date)
    bets = [b | {"rule_version": LUCK_RULE_VERSION} for b in bets]
    return bets, counts | {f"ds_{k}": v for k, v in used.items()}


def _slope(xy: Sequence[tuple[float, float]]) -> float | None:
    if len(xy) < 3:
        return None
    mx = sum(x for x, _ in xy) / len(xy)
    my = sum(y for _, y in xy) / len(xy)
    sxx = sum((x - mx) ** 2 for x, _ in xy)
    if sxx == 0:
        return None
    return round(sum((x - mx) * (y - my) for x, y in xy) / sxx, 4)


def model_compare(rows: Sequence[Mapping[str, Any]], through: date | None = None) -> dict[str, Any]:
    """Rows {day, actual, v1, luck_pred, luck (game luck or None)}: paired MAE (luck - v1,
    negative = luck better, day-clustered 95% CI) and the miss-vs-luck slope of each version."""
    rows = [r for r in rows if through is None or r["day"] <= through.isoformat()]

    def mean(xs):
        return None if not xs else round(sum(xs) / len(xs), 3)

    diffs = [
        (r["day"], abs(r["luck_pred"] - r["actual"]) - abs(r["v1"] - r["actual"])) for r in rows
    ]
    wl = [r for r in rows if r.get("luck") is not None]
    return {
        "games": len(rows),
        "mae_v1": mean([abs(r["v1"] - r["actual"]) for r in rows]),
        "mae_luck": mean([abs(r["luck_pred"] - r["actual"]) for r in rows]),
        "mae_diff": mean([d for _, d in diffs]),
        "mae_diff_ci": et.day_ci(diffs) if diffs else None,
        "luck_games": len(wl),
        "slope_v1": _slope([(r["luck"], r["actual"] - r["v1"]) for r in wl]),
        "slope_luck": _slope([(r["luck"], r["actual"] - r["luck_pred"]) for r in wl]),
    }


def verdict(paired: Mapping[str, Any], models: Mapping[str, Any] | None, today: date) -> str:
    """Pre-registered decision; nothing before VERDICT_THROUGH has passed."""
    if today <= VERDICT_THROUGH:
        return f"collecting (verdict after {VERDICT_THROUGH.isoformat()}, no early stop)"
    if not models or models.get("mae_diff") is None:
        return "no verdict: model comparison unavailable"
    if models["mae_diff"] <= 0 and paired["diff_units"] >= 0:
        return "PASS (candidate for the next DS college version; owner decides)"
    return "FAIL"


def summarize(
    v1_graded: Sequence[Mapping[str, Any]],
    luck_graded: Sequence[Mapping[str, Any]],
    paired_dates: set[str],
    models_rows: Sequence[Mapping[str, Any]] | None,
    today: date,
) -> dict[str, Any]:
    """The full luck report: both rules' records on paired nights, the paired difference, the
    model comparison and the verdict (on games through VERDICT_THROUGH once it has passed)."""
    through = VERDICT_THROUGH if today > VERDICT_THROUGH else None
    paired = eta.paired_units(v1_graded, luck_graded, paired_dates, through)

    def keep(rows):
        return [
            r
            for r in rows
            if r["game_date"] in paired_dates
            and (through is None or r["game_date"] <= through.isoformat())
        ]

    own = et.summarize(keep(luck_graded))
    own.pop("verdict", None)
    base = et.summarize(keep(v1_graded))
    base.pop("verdict", None)
    models = None if models_rows is None else model_compare(models_rows, through)
    return {
        "rule_version": LUCK_RULE_VERSION,
        "ds_version": LUCK_DS_VERSION,
        "record": own | {"rule_version": LUCK_RULE_VERSION},
        "v1_record": base | {"rule_version": et.RULE_VERSION},
        "paired": paired,
        "models": models,
        "verdict": verdict(paired, models, today),
    }


def render(s: Mapping[str, Any]) -> str:
    def num(v, fmt="+.2f"):
        return "-" if v is None else format(v, fmt)

    p, m, r, b = s["paired"], s.get("models"), s["record"], s["v1_record"]
    ci = p.get("diff_units_ci")
    k = p["by_kind"]
    lines = [
        f"Early totals {s['rule_version']} (shadow of et-v1, watch-only): {s['verdict']}",
        f"{p['paired_nights']} paired nights; luck {r['bets']} graded ({r['record']}),"
        f" {r['units_profit']:+.2f}u; et-v1 {b['bets']} graded ({b['record']}),"
        f" {b['units_profit']:+.2f}u",
        f"Differing bets {p['differing']} ({p['differing_pending']} pending): luck - et-v1"
        f" {p['diff_units']:+.2f}u"
        + (f" [{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else "")
        + f"; luck-only {k['alt_only'].get('record', '0-0-0')},"
        f" v1-only {k['v1_only'].get('record', '0-0-0')}, flips {k['flip']['bets']}",
    ]
    if m:
        mci = m.get("mae_diff_ci")
        lines.append(
            f"Totals, {m['games']} graded games: MAE v1 {num(m['mae_v1'], '.2f')}"
            f" luck {num(m['mae_luck'], '.2f')} (diff {num(m['mae_diff'], '+.3f')}"
            + (f" [{mci[0]:+.3f}, {mci[1]:+.3f}]" if mci else "")
            + f", must be <= 0); miss-vs-luck slope ({m['luck_games']} games):"
            f" v1 {num(m['slope_v1'], '+.3f')} luck {num(m['slope_luck'], '+.3f')}"
        )
    else:
        lines.append("Totals comparison unavailable (no graded games with both versions)")
    return "\n".join(lines)
