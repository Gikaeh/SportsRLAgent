"""`et-v1-luck` shadow (docs/results/2026-11-30-ncaab-luck-shadow-preregistration.md): logged in
the same 21:00 run as et-v1 and et-v1-alt, to `luck/`, summary on stderr; et-v1's and et-v1-alt's
files and stdout never change."""

from __future__ import annotations

import json
from datetime import date

import duckdb
import pytest
from early_alt_fixture import GAME_DATE, MADE, TIP, setup
from test_early_totals_alt import GOLDEN_BETS, GOLDEN_STDOUT, _utc

from deepsports.analysis import early_totals_cli as cli
from deepsports.analysis import early_totals_luck as etl

# vs the 140 line, MB as in early_alt_fixture: 1 both bet (151), 2 luck-only (v1 141 -> 147),
# 3 v1-only (148 -> 141), 4 early in both, 5 no luck row (fallback to v1, both bet)
LUCK = {"1": 151.0, "2": 147.0, "3": 141.0}


@pytest.fixture
def env(tmp_path, monkeypatch):
    db, mbf = setup(tmp_path, monkeypatch, cli)
    con = duckdb.connect(str(db))
    for gid, total in LUCK.items():
        con.execute(
            "INSERT INTO predictions VALUES (?, 'v1', 'ncaab-v1.1luck', ?, 0.5, 0, ?)",
            [gid, MADE, total],
        )
    con.close()
    return tmp_path, db, mbf


def log_argv(out, mbf, *extra):
    return ["log", "--date", GAME_DATE, "--manualbets", str(mbf), "--out-dir", str(out), *extra]


def test_luck_ds_preds_swaps_only_ncaab_v1_games():
    base = {"a": {"model_version": "ncaab-v1", "pred_total": 1.0, "created_at": MADE},
            "b": {"model_version": "ncaab-v1-early", "pred_total": 2.0},
            "c": {"model_version": "ncaab-v1", "pred_total": 3.0}}  # fmt: skip
    luck = {"a": {"pred_total": 9.0, "created_at": MADE}, "b": {"pred_total": 8.0}}
    out, n = etl.luck_ds_preds(base, luck)
    assert out["a"]["pred_total"] == 9.0 and out["a"]["model_version"] == "ncaab-v1.1luck"
    assert out["b"]["pred_total"] == 2.0 and out["c"]["pred_total"] == 3.0
    assert n == {"luck": 1, "fallback_v1": 1, "other": 1}


def test_model_compare_and_verdict():
    def row(day, actual, v1, luck_pred, luck):
        return {"day": day, "actual": actual, "v1": v1, "luck_pred": luck_pred, "luck": luck}

    rows = [
        row("2026-12-01", 150, 140, 145, 5.0),
        row("2026-12-02", 130, 140, 138, -5.0),
        row("2026-12-03", 140, 140, 140, 0.0),
        row("2026-12-03", 140, 141, 141, None),
    ]
    m = etl.model_compare(rows)
    assert m["games"] == 4 and m["luck_games"] == 3
    assert m["mae_diff"] == pytest.approx((-5 - 2 + 0 + 0) / 4, abs=1e-3)
    assert m["slope_v1"] == pytest.approx(2.0) and m["slope_luck"] == pytest.approx(1.3)
    paired = {"diff_units": 0.5}
    assert etl.verdict(paired, m, date(2027, 3, 8)).startswith("collecting")
    assert etl.verdict(paired, m, date(2027, 3, 9)).startswith("PASS")
    assert etl.verdict({"diff_units": -0.1}, m, date(2027, 3, 9)) == "FAIL"
    assert etl.verdict(paired, m | {"mae_diff": 0.001}, date(2027, 3, 9)) == "FAIL"


def test_et_v1_and_alt_unchanged_by_the_luck_shadow(env, capsys):
    tmp, _, mbf = env
    assert cli.main(log_argv(tmp / "with", mbf)) == 0
    with_out = capsys.readouterr()
    assert cli.main(log_argv(tmp / "without", mbf, "--no-luck")) == 0
    without_out = capsys.readouterr()
    assert with_out.out == without_out.out and with_out.out.startswith(GOLDEN_STDOUT)
    assert "et-v1-luck" in with_out.err and "et-v1-luck" not in without_out.err
    for name in ("bets.jsonl", "runs.jsonl", "alt/bets.jsonl", "alt/runs.jsonl"):
        assert (tmp / "with" / name).read_bytes() == (tmp / "without" / name).read_bytes()
    assert _utc(cli.read_jsonl(tmp / "with" / "bets.jsonl")) == GOLDEN_BETS
    assert not (tmp / "without" / "luck").exists()


def test_cli_logs_the_luck_shadow_to_its_own_file(env, capsys):
    tmp, _, mbf = env
    out = tmp / "r"
    assert cli.main(log_argv(out, mbf)) == 0
    err = capsys.readouterr().err
    assert "early-totals et-v1-luck 2026-11-23: 4 qualify, 4 new" in err
    assert "luck DS on 3 games, v1 fallback 1" in err
    assert "differs from et-v1 on: 2 luck_only, 3 v1_only" in err
    lk = cli.read_jsonl(out / "luck" / "bets.jsonl")
    assert [(b["game_id"], b["ds_version"]) for b in lk] == [
        ("1", "ncaab-v1.1luck"), ("2", "ncaab-v1.1luck"), ("4", "ncaab-v1-early"),
        ("5", "ncaab-v1")]  # fmt: skip
    assert {b["rule_version"] for b in lk} == {"et-v1-luck"}
    (run,) = cli.read_jsonl(out / "luck" / "runs.jsonl")
    assert run["status"] == "ok" and run["ds_luck"] == 3 and run["new"] == 4
    assert cli.main(log_argv(out, mbf)) == 0  # re-run: first row per game frozen
    assert len(cli.read_jsonl(out / "luck" / "bets.jsonl")) == 4


def test_luck_failure_leaves_et_v1_and_alt_alone(env, capsys, monkeypatch):
    tmp, _, mbf = env
    real = cli.load_shadow_predictions

    def boom(con, ids, now, version):
        if version == etl.LUCK_DS_VERSION:
            raise RuntimeError("no luck")
        return real(con, ids, now, version)

    monkeypatch.setattr(cli, "load_shadow_predictions", boom)
    assert cli.main(log_argv(tmp / "r", mbf)) == 0
    cap = capsys.readouterr()
    assert cap.out.startswith(GOLDEN_STDOUT) and "et-v1-alt" in cap.out
    assert "et-v1-luck: shadow failed" in cap.err
    assert _utc(cli.read_jsonl(tmp / "r" / "bets.jsonl")) == GOLDEN_BETS
    assert len(cli.read_jsonl(tmp / "r" / "alt" / "bets.jsonl")) == 4
    assert not (tmp / "r" / "luck" / "bets.jsonl").exists()
    assert cli.read_jsonl(tmp / "r" / "luck" / "runs.jsonl")[0]["status"].startswith("error")


def test_busy_writes_a_busy_row_for_the_luck_shadow(env, capsys, monkeypatch):
    tmp, _, mbf = env
    monkeypatch.setattr(cli, "_open", lambda lock_wait: None)
    assert cli.main(log_argv(tmp / "r", mbf)) == cli.BUSY_EXIT
    assert "\n" not in capsys.readouterr().out.strip()
    assert cli.read_jsonl(tmp / "r" / "luck" / "runs.jsonl")[0]["status"] == "busy"


def test_grade_luck_reports_the_preregistered_metrics(env, capsys):
    tmp, db, mbf = env
    out = tmp / "r"
    assert cli.main(log_argv(out, mbf)) == 0
    con = duckdb.connect(str(db))
    for gid, total in (("1", 150), ("2", 150), ("3", 130), ("4", 150), ("5", 150)):
        con.execute("UPDATE games SET home_score=?, away_score=?, completed=true,"
                    " status='STATUS_FINAL', state='post' WHERE game_id=?",
                    [total // 2 + 1, total - total // 2 - 1, gid])  # fmt: skip
    con.execute("INSERT INTO odds_snapshots VALUES ('1','closing',?,'x','',-3,142.5,NULL,NULL)",
                [TIP])  # fmt: skip
    con.close()
    capsys.readouterr()
    assert cli.main(["grade", "--json", "--out-dir", str(out)]) == 0
    v1_grade = (out / "grade.json").read_bytes()
    capsys.readouterr()
    assert cli.main(["grade", "--luck", "--json", "--out-dir", str(out)]) == 0
    s = json.loads(capsys.readouterr().out)
    assert (out / "grade.json").read_bytes() == v1_grade
    assert (out / "luck" / "grade.json").exists()
    p = s["paired"]
    # luck-only win on game 2 (+0.91), v1-only loss on game 3 (avoided: +1)
    assert p["differing"] == 2 and p["diff_units"] == round(100 / 110 + 1, 2)
    assert s["record"]["bets"] == 4 and s["v1_record"]["bets"] == 4
    assert s["models"] is None  # fixture has no box scores: comparison unavailable
    assert s["verdict"].startswith("collecting")
    assert cli.main(["grade", "--luck", "--out-dir", str(out)]) == 0
    assert "Differing bets 2" in capsys.readouterr().out
    assert cli.main(["status", "--luck", "--out-dir", str(out)]) == 0
    assert "et-v1-luck (shadow): 4 bets logged" in capsys.readouterr().out
