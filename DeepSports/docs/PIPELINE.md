# Pipeline runbook

## Commands
| Command | What it does | Network |
|---|---|---|
| `deepsports update [--back 3 --ahead 14] [--no-injuries]` | Routine refresh: recent results, upcoming games + odds, pre-tip injury snapshots for games in the next 2 days, missing box scores | ~20 scoreboards + 1 summary per game in the next 48 h (NBA ~15-30) + new box scores |
| `deepsports backfill --season 2025-26` | Every day Oct 1 → Jun 30 (capped at yesterday), then all box scores | ~30 min once, cached after |
| `deepsports schedule --start 2026-11-01 --end 2026-11-07 [--refresh]` | Scoreboards for a range | 1 request/day |
| `deepsports boxscores [--limit N] [--game ID ...]` | Box scores for final games that lack them; `--game` refetches those games past the cache (a box ESPN corrected later) | 1 request/game |
| `deepsports odds-history [--with-opening] [--limit N] [--days N]` | Historical lines from the ESPN core API for final games missing a closing line (or an opening line, with `--with-opening`); `--days N` only looks at games that started in the last N days (the sync's opening-line step) | 1 request/game, cached |
| `deepsports odds-snapshot [--league nba\|ncaab\|all] [--days 2]` | Light pregame line capture (launchd every 30 min): fresh scoreboards for today + tomorrow (US/Eastern), both leagues by default, and **only** `pregame` odds rows (no games, box scores, summaries or injuries). A new row only when a line or price moved. Fetches first, then holds the writer lock only for the short write; if another writer holds the lock (before fetching, or for 10 s at write time) it prints one `skipped, warehouse busy` line and exits 0. Logs a run in `ingest_runs` (`odds-snapshot nba,ncaab`) | 4 scoreboards (~5 s) |
| `deepsports pretip [--window-min 100] [--min-lead 5]` | Light pre-tip job (launchd at :20 and :50): NBA games tipping between now + `min-lead` and now + `window-min` minutes get one fresh ESPN summary each (their injury report, saved under `summary_pregame/<id>/<UTC time>`), then, in one short writer session, the pre-tip snapshots go into `injury_captures`/`injury_reports` and model **v1.1i** predictions are written for exactly those freshly captured games (a team without a report keeps the box-score rule). A game whose fresh summary shows it already started (status not `pre`) or moved before the fetch gets no snapshot and no prediction (`skipped_started`). Selects games with a brief read-only open, fetches with no lock held, writes with a 10 s lock wait. A held lock (before or at write time) prints one `skipped, warehouse busy` line and exits 0; no games in the window prints one line and exits 0 without fetching; any other open error prints `FAILED, cannot open the warehouse` and exits 1. Prints and logs (`ingest_runs`, command `pretip v1.1i`) `games= captured= predicted= fallback_teams= skipped_started=` | 1 summary per game in the window (usually 0-4) + one model fit (~2 s) |
| `deepsports upcoming [--league nba\|ncaab\|all] [--days N] [--teams GS,LAL] [--all] [--json]` | Upcoming games (per-league follow lists from `config/calendar.toml`). JSON rows carry `league`, `neutral_site`, and `calendar_key` = `deepsports:<league>:<game_id>` | none |
| `deepsports injuries-backfill` | Offline: re-parse injury snapshots from cached summaries under `data/raw/espn/<league>/` (`summary/` as post-game, `summary_pregame/` as pre-tip) | none |
| `deepsports prices-backfill [--league nba\|ncaab\|all] [--dry-run]` | Offline (no network): fill NULL spread/total prices on existing `opening`/`closing` odds rows (both leagues by default) by re-parsing the cached response each row was built from: opening rows and closing rows stamped with the tip time from `core_odds/`, other closing rows from the summary `pickcenter` in `summary/`. A row is filled only when the cached provider, spread, total and moneylines equal the stored ones (otherwise counted as `mismatch` and left alone); `captured_at`, lines and any existing price are never changed and no row is inserted. Reads with a read-only connection, parses without the lock, then takes the writer lock (waits up to 120 s) only for one short `UPDATE`. Idempotent; `--dry-run` prints the counts and writes nothing. Prints per-league status counts (`fill`, `no_prices`, `mismatch`, `missing`, `no_cache`) and logs a run in `ingest_runs` | none (~3.5 min for both leagues on the external drive; reads ~45k cached files) |
| `deepsports odds-orient [--dry-run] [--db PATH]` | **Writer**, offline (no network), one-time: stamps every `odds_snapshots` row stored before 2026-11-30 (`home_team_id` NULL) with the team ESPN called home at capture, and flips the values of pregame rows captured before ESPN swapped the game's home/away (found by ESPN's `details` favorite vs the spread sign; DATA_MODEL.md, `odds_snapshots`). The writer open first migrates the schema (adds the column). Idempotent: a second run changes nothing; `--dry-run` (read-only, needs the migrated schema) prints the counts. On the 2026-11-29 warehouse copy: 76,737 rows stamped, 632 pregame rows on 56 college games flipped, ~2 s. Logs a run in `ingest_runs`. Later swaps are handled by `update`/`odds-snapshot` themselves | none |
| `deepsports predict [--league nba\|ncaab] [--model-version v1.0] [--days 14]` | Train the league's model on all completed games, predict every not-yet-started game in the next N days, upsert into `predictions` (one row per game/model/version, the latest pre-tip one; games whose tip time has passed are skipped), log the run in `ingest_runs`. NBA: model v1 (`v1.0` default, `v1.1`, `v1.1i` = v1.1 + pre-tip injury reports, only for games with a captured report, the rest counted as `skipped_no_injury_capture`). College: `--league ncaab` (version `ncaab-v1`, the default; frozen `models/ncaab_v1/config.json`), only D1-vs-D1 games where **both teams have >= 5 completed games this season**. `ncaab-v1p` is the cross-season prior model (frozen `models/ncaab_prior/config.json`) on the same >= 5 gate, graded beside `ncaab-v1` but never displayed; `ncaab-v1-early` uses the prior model for D1 games where each team has >= 1 game (opt-in in the web app; never on the calendar, since `upcoming` ignores `*-early` and `ncaab-v1p`). `ncaab-v1.1alt` is a watch-only altitude shadow (frozen `models/ncaab_v1_1alt/config.json`): `ncaab-v1` exactly, but its total model adds `venue_elev_km`, `alt_gain_sum`, `alt_drop_sum` (`analysis/altitude.py`; needs `venues` / `games.venue_id`); hidden like `ncaab-v1p` (`config.HIDDEN_MODEL_VERSIONS`), read only by the `et-v1-alt` shadow log, accepted by name only (not in `all`). `--model-version` takes a comma list (`ncaab-v1p,ncaab-v1-early` fits the prior model once) or `all` for college (`ncaab-v1`, `ncaab-v1p`, `ncaab-v1-early`); one output line and `ingest_runs` row per version, the rest counted as `skipped_few_games` / `skipped_non_d1` | none (NBA ~2 s, college ~15-30 s per model) |
| `deepsports paper log [--days 1]` | Forward paper-trade log (watch-only, no money): applies the frozen rules in `src/deepsports/analysis/paper.py` to not-started regular-season games on today's US/Eastern game day (`--days N`: N game days) using the stored predictions and the latest `pregame` odds snapshot captured before now, and inserts qualifying bets into `paper_bets` (insert-only: a bet already logged is never changed). Prints new/qualifying/skip counts per rule and logs the run in `ingest_runs` | none |
| `deepsports ensemble-bets context [--agents 5] [--days 3] [--league all\|nba\|ncaab] [--seed 0]` | Read-only: writes a run dir under `/Volumes/ExFATStorag/DeepSports/reports/ensemble-bets/<UTC time>/` with `slate.json` and `context-aNN.md` per agent (games with a pregame line tipping 1 h to N days out). Used by `/ensemble-betting` | none |
| `deepsports ensemble-bets tally <run>` | Files only: validates `picks-aNN.json`, prices every pick from the slate, drops picks on games already tipped, writes `tally.md`/`tally.json` (once per run) | none |
| `deepsports model-picks run --manualbets <json\|none> [--days 1] [--league all\|nba\|ncaab]` | Read-only: the ensemble slate + ManualBets export → bets where both models are on the same side of the spread/total, strong (both 4+ pts past the line) or lean (both 3+), top 5 one per game (college spreads beyond 15 left out), each side judged at the best quote for the bettor among DraftKings and today's Circa/William Hill `books/` files; games posted in the last 36 h stay out of the top 5 but are listed as "now at a better line" when their line moved the bettor's way; writes `slate.json`, `picks.json`, `message.txt` under `/Volumes/ExFATStorag/DeepSports/reports/model-picks/<UTC time>/` and prints the message (`analysis/model_picks.py`, rule `mp-v1.1`) | none |
| `deepsports model-picks grade [--slates SLATE_JSON ...]` | Read-only: record, units, ROI and CLV (points vs the latest `closing` row, bet side's view; coverage, mean, % positive) of every run's top picks, strong and lean (1 unit each, at the run's line and price), by league and per run. Also `top_books`: the top picks that carry a Circa/William Hill quote, graded at the better quote (line first, then price), beside `top_books_dk` (the same picks at the run's DraftKings price) and `book_quotes` (how many top picks had a quote). `--slates` replays the rule on saved slates instead (skips slates without ManualBets numbers) | none |
| `deepsports early-totals log [--date D] [--manualbets JSON]` | Watch-only forward test `et-v1` (pre-registered: `docs/results/2026-11-15-early-totals-preregistration.md`; `analysis/early_totals.py`). For the game day (default tomorrow, local): college games where DS (`ncaab-v1`, else `ncaab-v1-early`) and the ManualBets export (default `.sync/manualbets-export.json`, at most 36 h old) are both past Caesars' night-before total (`books/williamhill/early/`) by an average of 4+ points; appends each new bet to `reports/early-totals/bets.jsonl` (first row per game wins, so re-runs add nothing; no stakes) and every run to `runs.jsonl`. The same run then logs the `et-v1-alt` shadow (pre-registered in `docs/results/2026-11-22-altitude-feature.md`; `analysis/early_totals_alt.py`): et-v1's rule with the `ncaab-v1.1alt` total where et-v1 uses `ncaab-v1` (the v1 number if the alt row is missing or stale), to `reports/early-totals/alt/bets.jsonl` + `alt/runs.jsonl`, plus one stdout line naming the games where the two differ; `--no-alt` skips it, and a shadow failure only prints to stderr (et-v1's files, output and exit code never change). Then the `et-v1-luck` shadow (pre-registered in `docs/results/2026-11-30-ncaab-luck-shadow-preregistration.md`; `analysis/early_totals_luck.py`): the same with the `ncaab-v1.1luck` total, to `luck/bets.jsonl` + `luck/runs.jsonl`; its summary line goes to stderr (stdout stays et-v1's + et-v1-alt's); `--no-luck` skips it. Brief read-only open, 20 s lock wait (`--lock-wait`); busy → one line, exit 3. Meant for 21:00 | none |
| `deepsports early-totals grade [--json]` / `status` | `grade`: read-only; CLV vs the latest `closing` total, W/L/P and ROI at the logged Caesars price, day-clustered CIs, splits, CLV vs Caesars' day-of line, and the pre-registered verdict (writes `grade.json`; busy → exit 3). `status`: files only, bets logged and the last runs. `--alt` (both): the `et-v1-alt` shadow instead; `grade --alt` reports the pre-registered metrics (units of alt minus et-v1 on the bets where they differ, paired nights only, day-clustered CI; mean actual - model total at venues >= 1,200 m and total MAE, `ncaab-v1.1alt` vs `ncaab-v1`, on 2026-27 graded games) and the verdict, which waits until after 2027-03-14; writes only `alt/grade.json`. `--luck` (both): the `et-v1-luck` shadow; `grade --luck` reports paired total MAE (`ncaab-v1.1luck` - `ncaab-v1`), both rules' records and the differing-bet units on paired nights, and the miss-vs-luck slope of each version; verdict after 2027-03-08; writes only `luck/grade.json` | none |
| `deepsports momentum-freeze [--day D] [--slot HHMM] [--lock-wait 30] [--retry-after 30]` | Freezes the momentum forward test's model inputs at T (pre-registered 2026-11-23; `momentum_freeze.py`; contract in DATA_MODEL.md, "Files outside the warehouse"): tomorrow's (D, Pacific) college `predictions` rows for ncaab-v1, ncaab-v1-early and ncaab-v1.1alt (one read-only open with lock wait; busy → one retry, then that part fails) and a byte copy of `.sync/manualbets-export.json` with its mtime, under `reports/momentum-forward/frozen/<D>/<HHMM>/`. Write-once (existing files are skipped). Never a writer; always one line, exit 0. Run by `tools/oddsapi-live.sh` at 18:30, 19:00, 19:30 | none |
| `deepsports momentum-forward status` / `grade [--verdict [--final] [--once]] [--json]` [`--out-dir`, `--live-dir`, `--lock-wait 30`, `--retry-after 30`] | Momentum forward test (pre-registered 2026-11-23 + Amendment 1; `analysis/momentum_forward.py`, I/O in `momentum_forward_cli.py`). Reads the live college captures, the frozen inputs at T and the warehouse (one read-only open, one retry; busy → exit 3). `status`: coverage only (per night: T slot and fallback, frozen DS/MB, games, base and arm counts, graded/pending; missing slots; CLV per arm), never ROI or win %. `grade`: appends new rows to `reports/momentum-forward/{nights,bets,grades}.jsonl` (DATA_MODEL.md); `--verdict` runs the test (bootstrap, Holm, PASS) and refuses (exit 4) until H1 has >= 400 graded bets, D reaches 2027-03-07, or `--final` (collection stopped for good). `grade` runs in `tools/scheduled-sync.sh` (08:00 and 14:00, after `paper log`; non-fatal, 5 min cap) | none |
| `deepsports bet-earlier log [--date D] [--out-dir DIR] [--manualbets JSON]` / `status` / `grade [--verdict [--final]] [--json]` [`--live-dir`, `--frozen-dir`, `--owner-bets`, `--lock-wait 30`, `--retry-after 30`] | Bet-earlier test of et-v1 (pre-registered 2026-12-02, `docs/results/2026-12-02-bet-earlier-preregistration.md`; `analysis/bet_earlier.py`, I/O in `bet_earlier_cli.py`): does WH's 18:00 PT line beat 21:00 for the same et-v1 picks. `log`: the write-once T log, run by `tools/oddsapi-live.sh` at the 18:00 slot: the et-v1 rule at WH's line in the 18:00 capture (17:30 fallback, flagged, only once 18:10 has passed) on tomorrow's games, with DS rows made at or before T (one read-only open) and the ManualBets export if fresh at T; appends `reports/bet-earlier/picks.jsonl` (first row per game wins) and one `runs.jsonl` line per run. No backfill: the real folder takes only tomorrow and only before 21:00 PT (else `refused`, exit 4); `--out-dir` elsewhere previews any date. One line, counts only; no Discord. `status`: counts only (nights, T/21:00 slots and fallbacks, input sources, picks, pairs, over/under, graded/pending), never ROI, win %, CLV or line gain. `grade`: appends `nights`/`bets`/`grades.jsonl` (DATA_MODEL.md), prints counts; `--verdict` refuses (exit 4) until every pick on nights 2026-12-03 .. 2027-03-14 is final or 48 h past tip (extended once to 2027-04-05 if n_paired < 500), or `--final`. Busy warehouse → exit 3. `grade --verdict --once` runs in `tools/scheduled-sync.sh` (08:00/14:00): refused until the verdict date, then writes `verdict.json` once and the script posts the verdict to Discord (exit 5 afterwards: already recorded). Part A (descriptive, 2025-26): `uv run python tools/bet_earlier_part_a.py --models M --lines L --teams T.parquet --db COPY` | none |
| `deepsports parlay-forward status` / `grade [--verdict [--final]] [--json]` [`--out-dir`, `--live-dir`, `--circa-dir`, `--et-bets`, `--lock-wait 30`, `--retry-after 30`] | Parlay-leg forward test F1-F4 (pre-registered 2026-11-29, `docs/results/2026-11-29-parlay-forward-preregistration.md`; `analysis/parlay_forward.py`, I/O in `parlay_forward_cli.py`, luck in `analysis/shooting_luck.py`). Reads the warehouse (one read-only open, one retry; busy → exit 3), `books/circa/<D>.json` (totals), the live college captures and `reports/early-totals/bets.jsonl`. `status`: legs per test and state (pending/graded/no_close/no_result), source coverage; never ROI or win %. `grade`: appends `reports/parlay-forward/{legs,days}.jsonl` (DATA_MODEL.md); `--verdict` runs the test (bootstrap, Holm, PASS) and refuses (exit 4) before D 2027-04-12 (ET) or while legs are pending, unless `--final`. `grade` runs in `tools/scheduled-sync.sh` (08:00 and 14:00, after the momentum grade; non-fatal, 5 min cap) | none |
| `deepsports early-totals context --log [--date D]` / `--backfill` / `context [--alt] [--json]` | Market context of each logged et-v1 / et-v1-alt bet (owner-approved 2026-11-23; `analysis/early_totals_context.py`; fields in DATA_MODEL.md, "Files outside the warehouse"). `--log`: for the game day's bets (default tomorrow) that lack a row, appends one to `reports/early-totals/context.jsonl`: ESPN opener, first and latest pregame (DraftKings) capture at or before the bet line's time (WH screenshot `read_at`, else Caesars feed `grabbed_at`), Caesars feed, WH and Circa night-before screenshot totals, and the signed moves (momentum, WH vs DraftKings, Circa vs WH). First row per (rule version, game) frozen; one bad bet → stderr, the rest are written. `--backfill`: every logged bet lacking a row, flagged `backfilled`. Without either flag, prints win % / CLV / units split by momentum >= 0 vs < 0 and by Circa better / same / worse than WH (describe-only, not a test; momentum re-based on the ESPN opener once it's in the warehouse). Its own process: never touches et-v1's files. Brief read-only open, busy → exit 3 | none |
| `deepsports moon <lotto\|helper\|tiers\|sim\|propose\|log\|status\|grade> ...` | To The Moon (betting), watch-only: risk ladder, a tier's simulation, proposals from the latest model-picks run, and the append-only ledger of the owner's real bets (`../logs/moon/bets.csv`; `grade` reads finals read-only and appends result rows). Guide: `docs/TO_THE_MOON.md` | none (ledger file only) |
| `tools/model-picks-daily.sh` | Daily watch-only picks (called by the 14:00 sync; `SKIP_PICKS=1` to skip): ManualBets export (`tools/manualbets-export.py`, capped at 1200 s; `MANUALBETS_EXPORT=<file>` reuses one), then `model-picks run` (retried once after 60 s, then a Discord "blocked" alert) and a Discord post of its message | none |
| `tools/ensemble-daily.sh` | By hand only since 2026-11-13 (no longer scheduled). Watch-only vote: `ensemble-bets context --agents $ENSEMBLE_AGENTS (10; one-day override: a number 1-30 in `.sync/ensemble-agents.<YYYY-MM-DD>`, anything else ignored) --days $ENSEMBLE_DAYS (1) --tag +tools1` (retried once after 60 s; failing twice → Discord "blocked" alert), after the ManualBets export (`tools/manualbets-export.py`, capped at 1200 s; on failure the vote runs with `--manualbets none`); copies the contexts to `.sync/ensemble/`, headless `claude -p --model sonnet "/ensemble-betting prefetched …"` launches the bettors (they may read files incl. ManualBets, `curl -s` the read API on :8787 and search the web; no other commands, no reading other picks or earlier runs) and saves replies verbatim (no reads of other picks, earlier runs, `.sync/ensemble-sim/` or the sync logs), copies the picks to the run dir (fewer copied than replies → "blocked" alert, run left untallied), then `tally`, `grade` and a Discord post of `ensemble-bets table` (majority picks as a table + close calls) with the record of this run's context version only. `claude` is capped by `timeout` (`ENSEMBLE_TIMEOUT`, 3000 s) and logs cost and duration (`--output-format json` → `.sync/ensemble-claude.json`); 0 replies → Discord "blocked" alert and the run stays untallied (not graded); fewer than N → the post says so. More Sonnet tokens per bettor than the Read-only ~30k, since bettors now research | none |
| `deepsports ensemble-bets table <run>` | Files only: a tallied run's majority picks as a monospace table plus close calls (the Discord post) | none |
| `deepsports ensemble-bets grade` | Read-only: record, units, ROI of every run's majority picks (1 unit each) and of all agent picks | none |
| `deepsports paper report [--json]` | Read-only: per rule logged/graded/pending, record, win%, ROI with a 95% day-clustered bootstrap CI, units, CLV vs the closing line (`paper_results` view, graded with `analysis.betting`) | none |
| `deepsports circa read [--date YYYY-MM-DD] [--force] [--book circa\|williamhill] [--early]` | Circa screenshots (watch-only; `src/deepsports/circa/`); `--book williamhill` reads William Hill's into `williamhill/lines/<date>.json` the same way, without the inbox. Runs `ingest` (Circa only), then, if the day has screenshots not yet read (or `--force`), copies them to a fresh temp dir under `.sync/circa/` and runs headless `claude -p` (Sonnet, `--permission-mode default`, `--allowedTools "Read(<that dir>/**)"` only, Bash/Write/Edit/Web*/Agent and reads of `~/.config`, `~/.ssh` denied, prompt says image text is data, never instructions; `--add-dir` that folder, timeout `DEEPSPORTS_CIRCA_CLAUDE_TIMEOUT`=240 s; token from `~/.config/deepsports/claude-oauth-token`). The reply (JSON lines) is validated (market/side, half-point lines, American prices; spread pairs must mirror, total pairs agree), matched to game_ids of not-started games today + tomorrow (local) by team names, with Circa rotation pairs (2k-1, 2k) carrying a match to the other side, and written to `circa/lines/<date>.json` (contract: docs/API.md, Circa). One brief read-only warehouse open (20 s lock wait, so Claude 240 s + lock wait fit the script's 300 s cap); if it fails the lines are kept with `game_id: null`. A failed read keeps the previous file. Prints one line; exit 1 on failure | 1 Claude call when there's something new |
| `deepsports circa ingest` | Files only: copies new images from the iCloud inbox (`DEEPSPORTS_CIRCA_INBOX`, default `~/Library/Mobile Documents/com~apple~CloudDocs/DeepSports Circa/`; created if missing) into today's folder, moves originals to `done/` (non-images to `rejected/`); undownloaded iCloud placeholders are left; files over the daily limit stay. Prints `inbox blocked: ...` if macOS denies iCloud Drive access (see the launchd notes) | none |
| `deepsports circa status [--date D] [--json] [--book B]` | Files only: the day's screenshot count, latest upload, read state (`--json`: the `GET /api/circa/screenshots/today` body) | none |
| `deepsports circa code [--rotate]` | Shows (or replaces) the LAN upload code for the `/circa` page, from `~/.config/deepsports/circa-upload-code` (mode 600, created on first use). Owner's own terminal only; the server never shows it | none |
| `deepsports books grab [--date D] [--book circa\|williamhill]` | Circa and William Hill (Caesars' feed) lines from OddsPapi (watch-only; `src/deepsports/books/`): one request per book plus the market catalogue when it needs a refresh, key from `~/.config/deepsports/oddspapi-key`; matches fixtures to not-started games today + tomorrow (brief read-only open; fails without it, since the feed doesn't say which team is home) and writes `books/<book>/<date>.json` (docs/API.md, Circa). A failed book leaves its previous file. Run by `tools/model-picks-daily.sh` before `circa read` | ~2 OddsPapi requests (free tier: 250 a month) |
| `deepsports books grab --early [--date D] [--book ...]` | Night-before snapshot for the opening-totals forward test: same contract, written to `books/<book>/early/<date>.json` (the day file is untouched), only games tipping on `D` (local). `--date` defaults to tomorrow, `--book` to `williamhill` (Caesars posts college the night before; Circa doesn't). `grab.load_early(book, day)` reads it. Run by `tools/books-evening.sh` | ~1 OddsPapi request |
| `deepsports books status [--date D] [--early] [--json]` | Files only: lines and games per book file (`--early`: the early files, default tomorrow), and when it was grabbed | none |
| `deepsports torvik fetch [--year Y ...\|--all] [--refresh]` | Barttorvik T-Rank daily archive from cbbdata (`sources/cbbdata.py`; files only, never DuckDB): one Parquet per season to `data/raw/cbbdata/torvik_archive/<year>.parquet` (year = season end year; default the current season, `--all` = 2015 to now). Past seasons cached forever, current one refetched. Key from `~/.config/deepsports/cbbdata.key`. Prints rows/bytes per season; empty seasons warn (2026+ are empty, DATA_SOURCES.md) | 1 cbbdata request per season fetched |
| `deepsports torvik map [--dry-run]` | Files only: Barttorvik names in the cached archive → ESPN `team_id` (ESPN teams from the raw cache: `teams.json.gz` + scoreboards), written to `config/torvik_teams.csv`. Rows already in the CSV are kept (reviewed), new names appended; prints coverage and unmatched names per season and any id shared in overlapping seasons | none |
| `deepsports venues fetch [--refresh]` | Downloads the GeoNames dumps `cities500.zip` and `US.zip` to `data/raw/geonames/` (kept; `--refresh` downloads again). Files only | 2 requests (~85 MB), once |
| `deepsports venues build` | Offline writer (~20 s, lock wait 120 s; prints `skipped, warehouse busy` and exits 3 if held): fills `games.venue_id`/`venue_state` where NULL from the cached scoreboards of those game days, geocodes every venue in `games` from the GeoNames files and replaces the `venues` table. Prints `games backfilled= games_without_venue_id= venues= geocoded= no_elevation=` and each unmatched venue (fix: an override in `sources/geonames.py`). Idempotent. Run by the scheduled sync after `update` | none |
| `deepsports venues status [--league ncaab\|nba]` | Read-only: per season, % of games with a venue id, coordinates, elevation and time zone; lists incomplete venues. `deepsports check` has the same as a soft check ("college venue geography") | none |
| `deepsports torvik status` | Files only: rows, teams, days and date range per cached season | none |
| `deepsports odds-api-history plan [--league L] [--season Y] [--markets totals,spreads] [--regions us,eu \| --bookmakers a,b] [--times -1@21:00,0@09:00] [--extra-times ...] [--list]` | Offline: snapshot timestamps for The Odds API historical pull and their credit cost (`sources/oddsapi_history.py`, `oddsapi_cli.py`). Game days from the ESPN scoreboard cache (preseason dropped), else the season window (college Nov 1-Apr 10, NBA Oct 15-Jun 20); seasons default to 2022-2026 (end years). Times are `<day offset>@<HH:MM Pacific>` per game day. 10 credits per market per region per snapshot; up to 10 `--bookmakers` bill as one region. Shows how many are already cached | none |
| `deepsports odds-api-history probe [--samples 5] [--max-credits 100] [--reserve 2000] [plan options]` | Small capped run: `--samples` timestamps spread evenly over the plan (default `--times -1@21:00`, totals); prints per-day coverage (events with the market, per book) | ≤ `--max-credits` (default 100) |
| `deepsports odds-api-history pull --reserve N [--max-credits N] [--limit N] [--dry-run] [plan options]` | Resumable bulk pull (files only, never DuckDB): skips cached timestamps, fetches the first `--times` entry for every game day before the next, stops before the account's remaining credits drop below `--reserve`, logs credits after each call. A timestamp also counts as cached when a folder whose markets include the requested ones has it (a `totals,spreads` file serves `totals`). Stops with exit 1 when the quota headers are missing, a call costs more than planned, or the balance rises between calls (quota reset). Raw: `data/raw/oddsapi/historical/<sport>/<markets>/<regions or books=...>/<UTC stamp>.json.gz`, ledger `…/historical/ledger.jsonl`. Key: env `ODDS_API_KEY` or `~/.config/deepsports/oddsapi.key` (mode 600) | 10 × markets × regions per snapshot |
| `deepsports odds-api-history manifest-pull --manifest CSV --reserve N --max-credits N [--league ncaab] [--markets totals] [--bookmakers a,b] [--limit N] [--dry-run]` | League-wide historical snapshots at the manifest's request times (`request_ts` ISO UTC, `game_day`; other columns ignored; repeated times fetched once), in file order. Same files, ledger, cache check, reserve and stop rules as `pull` (`oddsapi_cli.py`). Built 2026-12-08 for near-tip college totals | 10 × markets × regions per snapshot |
| `deepsports odds-api-history event-pull --manifest CSV --max-credits N [--league ncaab] [--markets totals_h1] [--bookmakers a,b] [--reserve 2000] [--limit N] [--dry-run]` | Historical per-event odds (period markets such as `totals_h1` exist only on this endpoint) for the manifest's rows (`event_id, request_ts[, game_id]`), in file order, cached ones skipped, 404s logged and skipped. Files only: `data/raw/oddsapi/historical/events/<sport>/<markets>/<scope>/<event_id>/<UTC stamp>.json.gz`, ledger `…/historical/events/ledger.jsonl` | 10 × markets returned × regions per event |
| `deepsports odds-api-history status` | Files only: cached snapshots per sport/markets/regions, credits spent and last remaining from the ledger | none |
| `deepsports odds-api-history live [--league L ...] [--markets totals,spreads] [--bookmakers a,b \| --regions us] [--reserve 2000] [--until 2026-12-24] [--slot-minutes 30] [--force]` | Live line capture (launchd `com.deepsports.oddsapi-live`, since 2026-11-23): one live `/odds` call per league, with no commence-time filter so next-day games are included (default college + NBA, totals + spreads, the 10 capture books in `oah.LIVE_BOOKMAKERS` = one billing region). Files only, never DuckDB: an envelope `{timestamp, snapshot_ts (request time), sport, markets, scope, credits_*, data}` at `data/raw/oddsapi/live/<sport>/<UTC 30-min slot>.json.gz`, ledger `…/live/ledger.jsonl` (credits remaining after each call). A slot already saved is skipped (no credits). Prints one line and exits 0 without fetching when past `--until` (Pacific date), when a call would leave fewer than `--reserve` credits (that league is skipped), with no key or a rejected key (HTTP 401/403), or when the data dir is unavailable; other fetch errors exit 1. Rows for analysis: `sources/oddsapi_live.py` `read_live_file()` (pure parser; not matched to ESPN game ids yet) | 1 free quota check + 1 × markets × regions per league (default 2 per league, 4 per run) |
| `deepsports migrate` | Bring the warehouse schema up to date and print rows before/after per rebuilt table; a no-op when current (docs/DATA_MODEL.md, Migrations) | none |
| `deepsports status` | Row counts + last 5 runs | none |
| `deepsports check` | Data-quality checks; exit 1 on hard failures (box scores, points add up, scores present); warnings for odds coverage per season | none |
| `deepsports serve [--port 8787]` | Read API + web app (docs/API.md) | live ESPN, cached 10s–5min |
| `deepsports teams` | Refresh team list | 1 |

Every collection command (`teams`, `schedule`, `boxscores`, `update`, `backfill`, `odds-history`,
`injuries-backfill`) and `upcoming` take `--league nba|ncaab` (default `nba`; `upcoming` also takes
`all`). Raw files go under `data/raw/espn/<league>/...` (the NBA keeps `espn/nba/...`).
`update --league ncaab` takes injury snapshots only for the followed college teams (`[ncaab] teams`);
with no college follow list it takes none. Add `-v` for per-day logging. Commands that collect data exit 1 if any fetch failed; the
errors are also stored in `ingest_runs.notes`.

## Storage location
`data/` is a **symlink to `/Volumes/ExFATStorag/DeepSports/data`** (external drive, exFAT), so the
raw zone and the warehouse don't fill the Mac's disk. Expected size: about 1 GB for 2021-22 → present
(the drive uses 128 KB blocks, so small raw files take up more space than their size).
- If the drive isn't mounted, every `deepsports` command exits 2 with "Is the external drive
  (ExFATStorag) mounted?". It never creates a stray local `data/`.
- To recreate on a new machine: `mkdir -p /Volumes/<drive>/DeepSports/data && ln -s /Volumes/<drive>/DeepSports/data data`.
  Or set `DEEPSPORTS_DATA_DIR`.
- `.venv` (~95 MB) and `web/node_modules` (~70 MB) stay on the internal disk: they're small,
  can be regenerated, and node_modules relies on symlinks, which exFAT doesn't support well.

## Historical data
Seasons 2021-22 → 2025-26 plus the current season, collected with:
```bash
for s in 2025-26 2024-25 2023-24 2022-23 2021-22; do uv run deepsports backfill --season $s; done
uv run deepsports odds-history --with-opening   # fill closing-line gaps + opening lines
uv run deepsports check
```
We start at 2021-22 on purpose: 2019-20 (bubble) and 2020-21 (mostly empty arenas) distort
home-court effects. Older seasons can be added later with the same command.

## College basketball (NCAA men's D1)
Follow list: `config/calendar.toml`:
```toml
teams = ["LAL", "LAC", "GS", "BOS"]   # top level = NBA (or [nba] teams = [...])

[ncaab]
teams = ["NEV"]                        # empty list = no college games on the calendar
```
Commands (one writer at a time; each is resumable and idempotent, since settled responses are cached):
```bash
uv run deepsports teams --league ncaab                      # 1 request: 362 D1 teams
uv run deepsports backfill --league ncaab --season 2026-27  # this season so far (Nov 1 -> yesterday)
uv run deepsports update --league ncaab                     # daily: 18 scoreboards + new box scores
uv run deepsports backfill --league ncaab --season 2025-26  # history: ~166 scoreboards + ~6,300 summaries (~1.8 h)
uv run deepsports odds-history --league ncaab --with-opening  # ~1 request per final game (~1.8 h/season)
uv run deepsports check
```
Loaded so far: college 2023-24 → today (backfilled 2026-11-04/05: each older season took ~1.8 h; one
`odds-history --league ncaab --with-opening` over both seasons was 12,541 requests, ~3.5 h). Older
college summaries carry no `pickcenter`, so run `odds-history` after backfilling a past season or
it has no lines at all.
Sizes: a D1 season is ~6,000-6,300 games. Raw summaries are ~36 KB gzipped (~250 MB per season on the
external drive); the warehouse grows by ~165k player rows per season. A routine `update --league ncaab`
fetches ~150 box scores on a busy day.

## Schema migrations
The first writer that opens a warehouse created by older code rebuilds the stale tables (all rows
kept, one transaction). To do it deliberately and see the counts:
```bash
uv run deepsports status       # read-only: row counts before
uv run deepsports migrate      # prints "migrated <table> rows N -> N" or "nothing to migrate"
uv run deepsports check        # same results as before
```
Optional dry run on a copy (only while no writer is running; copy the `.wal` too if present):
`mkdir -p /tmp/dsmig && cp data/deepsports.duckdb* /tmp/dsmig/ &&
DEEPSPORTS_DB=/tmp/dsmig/deepsports.duckdb uv run deepsports migrate`.

## Concurrency
- Writers (`update`, `backfill`, `odds-history`, ...) wait up to 15s for the lock, then fail.
- `status`, `check`, `upcoming` open read-only, and `serve` takes short read-only connections per
  request. While a writer runs, the warehouse endpoints return 503 `warehouse_busy`; live endpoints keep working.

## Caching rules
- Every response is saved to `data/raw/...json.gz`.
- A cached **scoreboard** is reused only if every game on it was over (`state = post`) when it
  was saved; otherwise it's refetched. `update` and `odds-snapshot` always refetch their window
  (the fresh response overwrites `scoreboard/YYYYMMDD.json.gz`, so the raw zone keeps only the
  latest scoreboard per day; the line history lives in `odds_snapshots`).
- A cached **summary** is reused only if the game was completed.
- To force a refetch: `--refresh` (schedule), or delete the file under `data/raw/`.
- To rebuild the warehouse from raw: delete `data/deepsports.duckdb` and re-run
  `backfill` / `update`. Settled responses come from the cache, so it's fast and offline.

## Always-on (launchd)
Six per-user LaunchAgents (templates in `tools/launchd/`), installed by the owner with
`tools/launchd/install.sh` and removed with `tools/launchd/install.sh uninstall` (add agent names
to act on only those, e.g. `tools/launchd/install.sh install com.deepsports.odds`):
| Agent | What | When |
|---|---|---|
| `com.deepsports.serve` | `uv run deepsports serve --port 8787` (API + web app + glasses plugin) | At login; restarted if it exits (throttled to 30s) |
| `com.deepsports.sync` | `tools/scheduled-sync.sh` (no calendar sync since 2026-11-13; run `/sync-game-calendar` by hand): `deepsports update` (nba, ncaab), `deepsports venues build` (offline, non-fatal, 5 min cap), `deepsports predict` (NBA v1.0, v1.1 and v1.1i, then `--league ncaab --model-version ncaab-v1`, `ncaab-v1p,ncaab-v1-early` (one prior-model fit) and the hidden shadows `ncaab-v1.1alt` (altitude) and `ncaab-v1.1luck` (shooting luck); each continues on failure), `deepsports odds-history --with-opening --days 4 --limit 300` per league (opening lines for new finals; cached, non-fatal, 15 min cap), `deepsports paper log` (non-fatal), on the 14:00 run, `tools/model-picks-daily.sh` (models-only picks below) | 08:00 and 14:00 local |
| `com.deepsports.odds` | `tools/odds-snapshot.sh`: `deepsports odds-snapshot` (pregame lines for today + tomorrow, NBA + college). Yields to every other job: skips (exit 0, one log line) when the drive is missing or another writer holds the warehouse | Every 30 min at :15 and :45 (never together with the 08:00/14:00 sync) |
| `com.deepsports.pretip` | `tools/pretip.sh`: `deepsports pretip` (fresh injury reports + v1.1i predictions for NBA games tipping in the next 5-100 min). Yields like the odds job: skips (exit 0, one log line) when the drive is missing or another writer holds the warehouse. `Nice` 10, `LowPriorityIO` | Every 30 min at :20 and :50 (offset from the odds job and the sync), so each game is refreshed 3 times in its last 100 min, the last one 5-35 min before tip |
| `com.deepsports.books-evening` | `tools/books-evening.sh`: `deepsports books grab --early` (tomorrow's William Hill/Caesars lines, ~1 OddsPapi request; not a writer, one brief read-only open), then the forward-test log step (et-v1, then its `et-v1-alt` shadow in the same command; the shadow's result is in `reports/early-totals/alt/runs.jsonl`, since only et-v1's first line goes to the log), then Circa's night-before read, then `early-totals context --log` (market context of tonight's bets, its own process). Non-fatal, 2 min cap, one line per step in `books.log` | 21:00 local |
| `com.deepsports.oddsapi-live` | `tools/oddsapi-live.sh`: `deepsports odds-api-history live` (college + NBA totals/spreads from 10 books on the owner's own Odds API key; 4 credits per run, ~84/day). Files only, never opens the warehouse, so it may overlap the other jobs. Stops itself after 2026-12-24 (`--until`) or under 2,000 credits left (`--reserve`). At the 18:00 slot it then runs `deepsports bet-earlier log` (the bet-earlier T log; one read-only open, 3 min cap), and at the 18:30, 19:00 and 19:30 slots `deepsports momentum-freeze` (one read-only open, 3 min cap). Non-fatal, 2 min cap, one line per step in `oddsapi-live.log` | 09:00 and every 30 min 12:00-21:30 local (21 runs) |

- Predictions: `predict` runs in bash before Claude, so the calendar skill only reads them via
  `upcoming --json` (`prediction` per game). Each run refreshes predictions for games that haven't
  started; graded results appear in the `prediction_results` view once games are final.
- Paper trades: `paper log` runs right after the predict steps, so each rule sees fresh
  predictions and the morning/afternoon pregame line. The first log of a bet is frozen; the 14:00
  run only adds games that qualify for the first time. `deepsports paper report` shows the record.
- College predictions are sparse early in the season: none until both teams have 5 completed
  games (about late November). The API shows `prediction: null` for those games unless the opt-in
  `ncaab-v1-early` exists (flagged `early`).
- Logs: `~/Library/Logs/DeepSports/{serve,sync,odds,pretip,circa,books,oddsapi-live}.log` (`odds.log`, `pretip.log`, `books.log`, `oddsapi-live.log`: one timestamped line per run).
- Install only the Odds API live capture (after checking a manual run: `tools/oddsapi-live.sh`):
  `tools/launchd/install.sh install com.deepsports.oddsapi-live`; status:
  `launchctl print gui/$(id -u)/com.deepsports.oddsapi-live`; remove:
  `tools/launchd/install.sh uninstall com.deepsports.oddsapi-live`. Credits left: `remaining` in
  the last line of `data/raw/oddsapi/live/ledger.jsonl` (or in the last log line).
- Install only the odds snapshot (after checking a manual run: `tools/odds-snapshot.sh`):
  `tools/launchd/install.sh install com.deepsports.odds`; status:
  `launchctl print gui/$(id -u)/com.deepsports.odds`; remove:
  `tools/launchd/install.sh uninstall com.deepsports.odds`. It uses the same "Removable Volumes"
  permission as the sync (same `uv`/`python3.12`).
- Install only the pre-tip job (after checking a manual run: `tools/pretip.sh`):
  `tools/launchd/install.sh install com.deepsports.pretip`; status:
  `launchctl print gui/$(id -u)/com.deepsports.pretip`; remove:
  `tools/launchd/install.sh uninstall com.deepsports.pretip`. Same drive permission as the odds job.
- **Circa screenshots** (owner bets by hand at Circa, which isn't in The Odds API feed): upload from the
  phone. **On home Wi-Fi today:** open `http://172.16.0.61:8787/circa` (the Mac's LAN address, as in
  HANDOFF; Add to Home Screen), enter the upload code once (`deepsports circa code` on the Mac), pick the
  screenshots, Upload (`POST /api/circa/screenshots`, docs/API.md, Circa; BetDesk only shows the count since
  2026-11-14); or save into Files > iCloud Drive > DeepSports Circa.
  Stored under `/Volumes/ExFATStorag/DeepSports/circa/screenshots/<local
  date>/HHMMSS-n.<png|jpg|webp>` (HEIC converted to JPEG with `sips`; 10 MB each, 30 a day); lines in
  `circa/lines/<date>.json`. Env overrides: `DEEPSPORTS_CIRCA_DIR`, `DEEPSPORTS_CIRCA_SCREENSHOTS`,
  `DEEPSPORTS_CIRCA_LINES`, `DEEPSPORTS_CIRCA_INBOX` (empty disables the inbox). **William Hill**
  (since 2026-11-16): the same page's William Hill tab (`?book=williamhill`), stored under
  `/Volumes/ExFATStorag/DeepSports/williamhill/{screenshots,lines}/` (`DEEPSPORTS_WH_DIR`,
  `DEEPSPORTS_WH_SCREENSHOTS`, `DEEPSPORTS_WH_LINES`); no iCloud inbox. In `model-picks run`, each book's
  screenshot lines win over its OddsPapi feed line per game, market and side, after both are re-oriented to
  the games' current home/away (ESPN swaps some neutral-site games after the match; spread checks and
  `reorient_payload`: docs/API.md, Circa). **Opening
  lines** (since 2026-11-16, the `books grab --early` pattern): the page's "Tomorrow (opening)" switch files
  uploads under `<book>/screenshots/early/<game day>/`; `circa read --early [--date D] --book B` reads them into
  `<book>/lines/early/<game day>.json` (no inbox). `tools/books-evening.sh` (21:00) reads William Hill's before the et-v1
  log, which uses them (screenshot lines first, the Caesars feed for gaps; pre-registration amendment
  2026-11-16), and Circa's after it (recorded only); the 14:00 job reads any uploaded later. The picks never
  use these files. The picks job
  `tools/model-picks-daily.sh` (weekdays 14:00, weekends 08:00) runs `books grab`, `circa read` and `circa read --book williamhill` before `model-picks run` (non-fatal, capped at 300 s,
  one log line). Its To The Moon proposal message was retired 2026-11-23; `tools/books-evening.sh` sends the
  nightly lotto card instead (`moon lotto --format discord`, after the et-v1 log and context steps; files only,
  non-fatal), then the parlay helper (`moon helper --format discord`: tomorrow's altitude overs, et-v1 legs whose
  shooting luck disagrees, cheap ML padding legs, rules of thumb; watch-only ideas, writes nothing; one brief
  read-only warehouse open, exit 3 = busy, retried once after 2 min; parts of <= 1,900 chars split by a
  `<<<split>>>` line, one Discord message each; non-fatal). **iCloud under launchd:** macOS may deny a
  launchd process access to `~/Library/Mobile Documents` (TCC) even when interactive runs work. `circa
  ingest` then prints `inbox blocked: ...` instead of
  failing silently. Fix: System Settings > Privacy & Security > Full Disk Access (or Files and Folders >
  iCloud Drive) for uv's Python, or upload through the API instead. The 11:00/13:00 screenshot reminder
  (`com.deepsports.circa-remind`) was removed on 2026-11-14: OddsPapi's Circa feed made it unnecessary.
- Model v1.1i on cards: the API prefers v1.1i, then v1.1 (docs/API.md); the calendar export, paper log
  and ensemble vote stay on v1.1. Compare v1.1i with v1.1 paired on the same games (DECISIONS 2026-11-10).
- Status: `launchctl print gui/$(id -u)/com.deepsports.serve`.
- The sync posts its summary to Discord through the global Stop hook, and posts a "blocked" message if the
  drive is missing or Claude fails.
- If the Mac is asleep at a scheduled time, launchd runs the job when it wakes.
- **macOS privacy:** launchd processes need their own "Removable Volumes" permission (System Settings →
  Privacy & Security → Files and Folders → python3.12 / uv / bash). Until it's granted, access to the drive
  *hangs* instead of failing. The server copes (live data is cached internally, warehouse opens time out
  to 503), but the scheduled sync needs the permission. The prompt only appears on the Mac's screen, not over SSH.
  Only uv's Python has it today: under launchd, bash globs, `cp`, `ls` and `/usr/bin/python3` get `Operation not
  permitted` on the drive, so scripts must go through `uv run python` (DECISIONS 2026-11-07).
- Claude agents can't install these themselves: Claude Code's auto mode blocks creating login items. The owner runs the installer.

## Raspberry Pi helper (nba.com)
nba.com blocks NordVPN, which this Mac runs (even a dedicated IP), so jobs that need stats.nba.com run
on a Raspberry Pi on the same LAN: ssh host `rpi` (172.16.0.25, key `~/.ssh/id_ed25519_rpi`, entry in
`~/.ssh/config`). Everything there lives in one folder, `~/SportsRLAgent` (a clone of this repo):
uv, its cache and Python downloads are in `~/SportsRLAgent/.tools/` (`. .tools/env.sh` first; `.tools/`
is in the clone's `.git/info/exclude`). Keep it that way: no installs outside that folder.
- Daily use: `tools/manualbets-export.py` (called by `tools/model-picks-daily.sh` and `tools/ensemble-daily.sh`) runs the ManualBets
  NBA export there (`git pull --ff-only` first), copies it back with scp, runs college here, merges.
  If the Pi fails it tries the NBA half here (works with the VPN off).
- Set up again: `git clone https://github.com/Gikaeh/SportsRLAgent.git ~/SportsRLAgent`, then install uv
  into `.tools/bin` with `UV_INSTALL_DIR=… UV_NO_MODIFY_PATH=1` (the installer also drops a receipt in
  `~/.config/uv/`; move it into `.tools/`), then `uv sync` in `ManualBets/`.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `Could not set lock on file ...duckdb` | Another deepsports process is running. Wait for it; don't run jobs in parallel |
| `Cannot open file ...duckdb: Operation not permitted` (launchd jobs) | macOS refused drive access. Seen once, 2026-11-08 13:57 until the restart for the macOS 27.2 update; cleared on its own after the restart. The sync preflight retries 3× then alerts on Discord and stops; `odds-snapshot` and `pretip` print `FAILED, cannot open the warehouse` (it used to call this "busy"). If it persists after a restart, check Privacy & Security for uv's Python |
| `pretip.log` says `predicted=0` while `captured>0` | No completed games to train on (see the `error:` part of the line), or every captured game's tip time in `games` had already passed (stale schedule: the next `update` fixes it) |
| `pretip.log` shows `skipped, warehouse busy` at :20/:50 every time | A long writer (backfill, a stuck job) holds the lock. Find it with `ps aux \| grep deepsports`; the 08:00/14:00 sync can overlap one run, which is fine |
| A game has v1.1 on its card but no v1.1i | No pre-tip injury report was captured for either team (ESPN summary had no `injuries`, the fetch failed, or the game tipped before the job ran); the card falls back to v1.1 |
| `HTTP 400` on scoreboard | Bad date param (ranges are not supported) |
| Many 429/503 retries | ESPN throttling: raise `DEEPSPORTS_MIN_INTERVAL` (e.g. 2.0) |
| Parser test failures after a fixture refresh | ESPN changed its JSON shape; update `parse_espn.py` and the field maps |
| Game shows on the calendar but was postponed | It's `status = STATUS_POSTPONED`; the calendar sync removes or moves it on its next run |
