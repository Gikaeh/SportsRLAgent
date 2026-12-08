"""FanDuel night-before college totals for the friends' Discord channel."""

from __future__ import annotations

import fcntl
import gzip
import json
import os
import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from deepsports import config
from deepsports.analysis import early_totals as et
from deepsports.analysis import momentum_forward as mf
from deepsports.analysis.bet_earlier_cli import load_games
from deepsports.analysis.early_totals_cli import MB_EXPORT, _open
from deepsports.analysis.ensemble_bets import load_predictions
from deepsports.sources.oddsapi_live import stamp_ts

WEBHOOK = Path.home() / ".config/deepsports/friends-discord-webhook"
LIVE = config.RAW_DIR / "oddsapi/live/basketball_ncaab"
STATE = config.REPORTS_DIR / "friends-sheet"


def format_messages(bets, game_date):
    header = f"College totals for {game_date} · FanDuel · watch-only, no proven edge"
    messages, current = [], header
    for b in sorted(bets, key=lambda b: (b["tip_utc"], b["game_id"])):
        tip = datetime.fromisoformat(b["tip_utc"]).astimezone(config.LOCAL_TZ)
        line = (
            f"\n{tip.strftime('%I:%M %p').lstrip('0')} PT · {b['away']} @ {b['home']} · "
            f"{b['side'].title()} {b['line']:g} ({b['price']:+d}) · "
            f"DS {b['ds_total']:.1f} / MB {b['mb_total']:.1f}"
        )
        if len(current) + len(line) > 1900:
            messages.append(current)
            current = header
        current += line
    if bets:
        messages.append(current)
    return messages


def build_sheet(games, predictions, export, capture, game_date):
    """Use only FanDuel quotes, matching both teams and excluding ambiguous events."""
    quotes = mf.game_quotes(capture, games)
    lines = []
    for gid, books in quotes.items():
        quote = books.get("fanduel")
        if quote:
            point, over, under = quote
            for side, price in (("over", over), ("under", under)):
                if price is not None:
                    lines.append(
                        {
                            "game_id": gid,
                            "market": "total",
                            "side": side,
                            "line": point,
                            "price": price,
                        }
                    )
    display_games = [dict(g, home=g["home"]["abbr"], away=g["away"]["abbr"]) for g in games]
    bets, counts = et.find_bets(
        display_games, predictions, export, {"lines": lines}, capture["ts"], game_date.isoformat()
    )
    return bets, counts


def valid_webhook(url):
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and parts.hostname == "discord.com"
        and parts.port in (None, 443)
        and not parts.username
        and not parts.password
        and parts.path.startswith("/api/webhooks/")
        and not parts.query
        and not parts.fragment
    )


def is_private_webhook(url):
    """Never send the friends sheet to the owner's existing private webhook."""
    if url == os.environ.get("DISCORD_WEBHOOK_URL"):
        return True
    try:
        for line in (Path.home() / ".claude/discord.env").read_text().splitlines():
            if line.startswith("DISCORD_WEBHOOK_URL=") and url == line.split("=", 1)[
                1
            ].strip().strip("\"'"):
                return True
    except OSError:
        pass
    return False


def send(url, message):
    request = Request(
        url,
        data=json.dumps({"content": message, "allowed_mentions": {"parse": []}}).encode(),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://discord.com, 1.0)",
        },
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        return 200 <= response.status < 300


def main():
    if not WEBHOOK.is_file():
        print("friends sheet: webhook not configured; skipped")
        return 0
    now = datetime.now(UTC)
    day = now.astimezone(config.LOCAL_TZ).date()
    slot = mf.at_pt(day, time(21))
    path = LIVE / (slot.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") + ".json.gz")
    try:
        url = WEBHOOK.read_text().strip()
        if WEBHOOK.stat().st_mode & 0o077 or not valid_webhook(url) or is_private_webhook(url):
            print("friends sheet: invalid webhook configuration or permissions")
            return 1
        with gzip.open(path, "rt") as f:
            capture = mf.capture(json.load(f), stamp_ts(path.name))
        if not mf.in_slot(capture, day, time(21)) or capture["ts"] > now:
            print("friends sheet: 21:00 capture unavailable")
            return 1
        export = json.loads(MB_EXPORT.read_text())
        if not et._mb_fresh(export, capture["ts"]):
            print("friends sheet: ManualBets export missing or stale")
            return 1
        db = _open(30)
        if db is None:
            print("friends sheet: warehouse busy")
            return 1
        game_date = day + timedelta(days=1)
        try:
            lo = mf.at_pt(game_date, time(0))
            hi = mf.at_pt(game_date + timedelta(days=1), time(0))
            games = [
                g
                for g in load_games(db.con, lo, hi)
                if g["d1"]
                and g["status"] not in ("STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED")
            ]
            predictions = load_predictions(
                db.con, et.LEAGUE, [g["game_id"] for g in games], capture["ts"]
            )
        finally:
            db.close()
        bets, counts = build_sheet(games, predictions, export, capture, game_date)
        if not counts["all_inputs"]:
            print("friends sheet: no matched games with both models and FanDuel lines")
            return 1
        messages = format_messages(bets, game_date)
        if not messages:
            print("friends sheet: no qualifiers")
            return 0
        STATE.mkdir(parents=True, exist_ok=True)
        with (STATE / f"{game_date}.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Separate per-part receipts make a retry safe after a partial delivery.
            for i, message in enumerate(messages):
                receipt = STATE / f"{game_date}.{i}.sent"
                if receipt.exists():
                    continue
                if not send(url, message):
                    print("friends sheet: Discord rejected message")
                    return 1
                receipt.touch(mode=0o600)
        print(f"friends sheet: sent {len(bets)} qualifiers")
        return 0
    except Exception:
        # Never log exception text: HTTP errors can contain the webhook URL.
        print("friends sheet: input or delivery error", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
