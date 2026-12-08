from datetime import UTC, datetime, timedelta

from deepsports.analysis import friends_sheet as fs


def test_fanduel_qualification_and_public_message(monkeypatch):
    now = datetime(2026, 12, 7, 5, tzinfo=UTC)
    games = [
        {
            "game_id": "1",
            "home": {"abbr": "H"},
            "away": {"abbr": "A"},
            "start_time_utc": now + timedelta(hours=18),
        }
    ]
    predictions = {"1": {"pred_total": 150.0, "model_version": "ncaab-v1"}}
    export = {
        "created_at": now.isoformat(),
        "ncaab": {"games": [{"game_id": "1", "model": {"total": 148.0}}]},
    }
    monkeypatch.setattr(
        fs.mf,
        "game_quotes",
        lambda capture, games: {
            "1": {"fanduel": (145.0, -110, -105), "williamhill_us": (154.0, -110, -110)}
        },
    )
    bets, counts = fs.build_sheet(games, predictions, export, {"ts": now}, now.date())
    assert counts["all_inputs"] == 1
    assert [(b["side"], b["line"], b["price"]) for b in bets] == [("over", 145, -110)]
    msg = fs.format_messages(bets, now.date())[0]
    assert "FanDuel" in msg and "Over 145 (-110)" in msg
    assert "DS 150.0 / MB 148.0" in msg and "no proven edge" in msg
    assert "PT" in msg and "stake" not in msg.lower()


def test_no_fanduel_quote_never_falls_back(monkeypatch):
    monkeypatch.setattr(
        fs.mf, "game_quotes", lambda capture, games: {"1": {"williamhill_us": (145.0, -110, -110)}}
    )
    now = datetime.now(UTC)
    game = {
        "game_id": "1",
        "home": {"abbr": "H"},
        "away": {"abbr": "A"},
        "start_time_utc": now + timedelta(days=1),
    }
    export = {
        "created_at": now.isoformat(),
        "ncaab": {"games": [{"game_id": "1", "model": {"total": 150}}]},
    }
    bets, _ = fs.build_sheet([game], {"1": {"pred_total": 150}}, export, {"ts": now}, now.date())
    assert bets == []


def test_webhook_rejects_other_hosts_and_embedded_credentials():
    assert fs.valid_webhook("https://discord.com/api/webhooks/123/abc")
    assert not fs.valid_webhook("https://discord.com.evil.example/api/webhooks/123/abc")
    assert not fs.valid_webhook("https://user@discord.com/api/webhooks/123/abc")
    assert not fs.valid_webhook("https://discord.com/api/webhooks/123/abc?token=x")
