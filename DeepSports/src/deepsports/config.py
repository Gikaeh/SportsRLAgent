"""Paths and runtime settings. Override with environment variables."""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DEEPSPORTS_DATA_DIR", ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
DB_PATH = Path(os.environ.get("DEEPSPORTS_DB", DATA_DIR / "deepsports.duckdb"))
# Reports and run outputs: next to data/ on the external drive (data/ is a symlink there).
REPORTS_DIR = Path(
    os.environ.get("DEEPSPORTS_REPORTS_DIR", "/Volumes/ExFATStorag/DeepSports/reports")
)
# The API server's live ESPN responses are cached on the internal disk: they're transient (the
# scheduled `update` lands the same data in RAW_DIR) and live scores must keep working when
# the external drive is unmounted or not yet permitted for background processes.
LIVE_CACHE_DIR = Path(
    os.environ.get(
        "DEEPSPORTS_LIVE_CACHE", Path.home() / "Library" / "Caches" / "DeepSports" / "live"
    )
)

# To The Moon (betting) ledger of the owner's real bets: append-only CSV at the repo root
# (edge 5, DECISIONS 2026-11-13). Stakes in it never leave the Mac.
MOON_LEDGER_PATH = Path(
    os.environ.get("DEEPSPORTS_MOON_LEDGER", ROOT.parent / "logs" / "moon" / "bets.csv")
)

# Circa screenshots (src/deepsports/circa/): the owner's photos of Circa's odds board, saved per
# local day under screenshots/YYYY-MM-DD/, and the lines read from them in lines/YYYY-MM-DD.json.
CIRCA_DIR = Path(os.environ.get("DEEPSPORTS_CIRCA_DIR", "/Volumes/ExFATStorag/DeepSports/circa"))
CIRCA_SCREENSHOTS_DIR = Path(
    os.environ.get("DEEPSPORTS_CIRCA_SCREENSHOTS", CIRCA_DIR / "screenshots")
)
CIRCA_LINES_DIR = Path(os.environ.get("DEEPSPORTS_CIRCA_LINES", CIRCA_DIR / "lines"))
# William Hill screenshots, same layout and code path as Circa's (`circa read --book williamhill`).
WH_DIR = Path(os.environ.get("DEEPSPORTS_WH_DIR", "/Volumes/ExFATStorag/DeepSports/williamhill"))
WH_SCREENSHOTS_DIR = Path(os.environ.get("DEEPSPORTS_WH_SCREENSHOTS", WH_DIR / "screenshots"))
WH_LINES_DIR = Path(os.environ.get("DEEPSPORTS_WH_LINES", WH_DIR / "lines"))
# Upload fallback until BetDesk is live: an iCloud Drive folder the phone's Files app can save to.
# `deepsports circa ingest` copies new images from it into today's folder ("" disables it).
CIRCA_INBOX = os.environ.get(
    "DEEPSPORTS_CIRCA_INBOX",
    str(Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "DeepSports Circa"),
)

# Book lines grabbed from OddsPapi (src/deepsports/books/): <BOOKS_DIR>/<book>/YYYY-MM-DD.json in
# the Circa lines contract, raw responses under <BOOKS_DIR>/raw/. The key lives only in
# ODDSPAPI_KEY_FILE (mode 600), never in code, logs or the cached files.
BOOKS_DIR = Path(os.environ.get("DEEPSPORTS_BOOKS_DIR", "/Volumes/ExFATStorag/DeepSports/books"))
ODDSPAPI_KEY_FILE = Path(
    os.environ.get(
        "DEEPSPORTS_ODDSPAPI_KEY_FILE", Path.home() / ".config" / "deepsports" / "oddspapi-key"
    )
)

# cbbdata (https://www.cbbdata.com): Barttorvik T-Rank daily archive, one Parquet per season
# under RAW_DIR/cbbdata/torvik_archive/<season end year>.parquet. The key lives only in this file
# (mode 600); it is a query parameter, so never log request URLs.
CBBDATA_KEY_FILE = Path(
    os.environ.get(
        "DEEPSPORTS_CBBDATA_KEY_FILE", Path.home() / ".config" / "deepsports" / "cbbdata.key"
    )
)

# The Odds API historical pull (src/deepsports/sources/oddsapi_history.py): raw snapshots under
# RAW_DIR/oddsapi/historical/. The key comes from env ODDS_API_KEY or this file (mode 600); it is
# a query parameter, so never log request URLs.
ODDS_API_KEY_FILE = Path(
    os.environ.get(
        "DEEPSPORTS_ODDS_API_KEY_FILE", Path.home() / ".config" / "deepsports" / "oddsapi.key"
    )
)

# The user's timezone, used for calendar output.
LOCAL_TZ = ZoneInfo(os.environ.get("DEEPSPORTS_TZ", "America/Los_Angeles"))
# ESPN's `dates=YYYYMMDD` scoreboard parameter is a US/Eastern game day.
LEAGUE_TZ = ZoneInfo("America/New_York")

# Default identity for plain HTTP fetches (browser automation is allowed when a source needs it).
USER_AGENT = "DeepSports/0.1 (personal sports research project)"
# Minimum seconds between network requests.
MIN_REQUEST_INTERVAL = float(os.environ.get("DEEPSPORTS_MIN_INTERVAL", "1.0"))

# Prediction versions that are written and graded (their own record via
# /api/predictions/record?model_version=...) but never shown on game cards, the glasses or the
# calendar, which keep the league's display version.
HIDDEN_MODEL_VERSIONS = ("ncaab-v1p", "ncaab-v1.1alt", "ncaab-v1.1luck")
# Versions never shown in the calendar export (`upcoming --json`): the hidden ones plus the
# injury-aware NBA v1.1i, which the app shows labelled but the calendar keeps on v1.1
# (docs/DECISIONS.md 2026-11-10).
CALENDAR_EXCLUDED_VERSIONS = (*HIDDEN_MODEL_VERSIONS, "v1.1i")


class DataDirUnavailable(RuntimeError):
    pass


def require_data_dir() -> Path:
    """`data/` is a symlink to the external volume (see docs/PIPELINE.md). Fail clearly when
    the drive isn't mounted instead of creating a stray local directory."""
    if DATA_DIR.is_symlink() and not DATA_DIR.exists():
        raise DataDirUnavailable(
            f"data directory {DATA_DIR} -> {os.readlink(DATA_DIR)} is not available. "
            "Is the external drive (ExFATStorag) mounted?"
        )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR
