import math

import numpy as np

from deepsports.analysis import factor_slices as F


def test_bh_matches_hand_computation():
    q = F.bh([0.01, 0.04, 0.03, 0.5])
    # sorted: .01 (r1) .03 (r2) .04 (r3) .5 (r4); m=4
    assert math.isclose(q[0], 0.04)
    assert math.isclose(q[2], 0.04 * 4 / 3)  # min(.03*4/2, next rank's .0533)
    assert math.isclose(q[1], 0.04 * 4 / 3)
    assert math.isclose(q[3], 0.5)
    assert all(a <= 1 for a in q)


def test_bh_keeps_nan():
    q = F.bh([math.nan, 0.02])
    assert math.isnan(q[0]) and math.isclose(q[1], 0.02)


def test_bucket_edges():
    e, lab = [135, 145], ["lo", "mid", "hi"]
    assert F.bucket(134.5, e, lab) == "lo"
    assert F.bucket(135, e, lab) == "mid"
    assert F.bucket(150, e, lab) == "hi"
    assert F.bucket(None, e, lab) is None


def _rows(n, p_win, day_offset=0, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        w = int(rng.random() < p_win)
        out.append(
            {
                "day": f"d{(i % 50) + day_offset}",
                "win": w,
                "be": 0.5238,
                "pnl": 0.909 if w else -1.0,
            }
        )
    return out


def test_summary_and_push():
    rows = [
        {"day": "a", "win": 1, "be": 0.52, "pnl": 0.9},
        {"day": "a", "win": None, "be": 0.52, "pnl": 0.0},
    ]
    s = F.summary(rows)
    assert (s["n"], s["w"], s["l"], s["p"]) == (2, 1, 0, 1)
    assert math.isclose(s["roi"], 0.45)


def test_clustered_boot_detects_a_real_difference_and_not_a_null_one():
    good = _rows(1500, 0.62, seed=1)
    bad = _rows(1500, 0.45, seed=2)
    rows = good + bad
    b = F.ClusteredBoot(rows, reps=1000, seed=0)
    st = b.stats([True] * 1500 + [False] * 1500)
    assert st["diff"] > 0.1 and st["p_diff"] < 1e-6
    assert st["p_profit"] < 0.01
    null = _rows(3000, 0.5, seed=3)
    b2 = F.ClusteredBoot(null, reps=1000, seed=0)
    st2 = b2.stats([i % 2 == 0 for i in range(3000)])
    assert st2["p_diff"] > 0.01
    assert st2["p_profit"] > 0.5  # 50% < break-even


def test_eb_shrink_pulls_toward_mean():
    shrunk, p0, kappa = F.eb_shrink([9, 1, 50], [10, 10, 100])
    assert 0 < p0 < 1
    assert shrunk[0] < 0.9 and shrunk[1] > 0.1


def test_split_half_corr_finds_persistent_groups():
    rng = np.random.default_rng(0)
    rows = []
    for g in range(30):
        p = 0.3 if g < 15 else 0.7
        for h in (0, 1):
            for _ in range(40):
                rows.append({"g": str(g), "h": h, "win": int(rng.random() < p)})
    r = F.split_half_corr(rows, lambda x: [x["g"]], lambda x: x["h"], perms=200)
    assert r["r"] > 0.5 and r["p"] < 0.05
