# Architecture

![Architecture](diagrams/architecture.svg)

Source: [`diagrams/architecture.mmd`](diagrams/architecture.mmd). Render with `tools/diagram.sh`.
**Keep it current:** any change that adds, removes, or rewires a component updates the
diagram in the same change (see CLAUDE.md).

## Layers

### 1. Data collection (`src/deepsports`)
| Module | Responsibility |
|---|---|
| `cli.py` | `deepsports` command: `update`, `backfill`, `schedule`, `boxscores`, `odds-snapshot`, `pretip`, `upcoming`, `status`, `teams`. Logs every collection run to `ingest_runs`. |
| `pipeline.py` | Jobs that orchestrate fetch → parse → store. All are idempotent and safe to re-run. |
| `sources/espn.py` | `EspnBasketball(league)` for `nba` and `ncaab` (men's D1, `groups=50`): ESPN endpoint URLs and the rule for when a cached response can be reused (a "settled" response: every game on it is over). `sources/espn_nba.py` is a thin alias. |
| `http.py` | `PoliteClient`: ≥1s between requests, retry with backoff on 429/5xx, honest User-Agent, and writes **every** response to the raw landing zone. |
| `parse_espn.py` | Pure functions turning raw JSON into table rows. No I/O, fully unit-tested on real fixtures. |
| `parse_pbp.py` | Pure play-by-play parser for cached ESPN summaries (NBA + college): chronological events with repaired cumulative scores, shot values/distances, players. Ported from the edge study; parsed on demand, no warehouse table yet. |
| `store.py` | DuckDB schema, league-aware keys (`teams` PK = league + team_id), the idempotent `migrate()`, and fast bulk upserts (rows go in as one JSON parameter). Pregame odds (with spread/total prices) are stored only when the line, a price or ESPN's home team moves; odds values always follow the game's current home/away (a swap ESPN makes on a neutral-site game flips the stored rows; pure helpers in `odds_orient.py`). |
| `circa/` | Circa screenshots, and William Hill's since 2026-11-16 (`--book williamhill`, own folder `williamhill/`, no inbox) (`deepsports circa read\|ingest\|status`, since 2026-11-14, edge 6): `ingest` copies images from the iCloud Drive inbox into today's folder; `read` has headless `claude -p` (Sonnet, Read tool only; `reader.py`) transcribe unread screenshots, validates the lines (`lines.py`, pure), matches them to games by team names and Circa rotation pairs (`match.py`, one brief read-only warehouse open) and writes the day's lines file. `multipart.py` parses the upload body for `api/circa.py`. No DuckDB table. Commands and env vars: PIPELINE.md. |
| `books/` | Book lines from OddsPapi (`deepsports books grab\|status`, since 2026-11-14): `oddspapi.py` fetches one book's NBA + NCAAB odds through `PoliteClient` (key from `~/.config/deepsports/oddspapi-key`, masked in errors) and parses them (pure); `grab.py` orients them to warehouse games with `circa/match.py` and writes one file per book (Circa; William Hill = Caesars' feed). Used by the moon proposal (Circa) and the model-picks top 5 (both). DATA_SOURCES.md, OddsPapi. |
| `sources/cbbdata.py` + `torvik_cli.py` | Barttorvik T-Rank daily archive from cbbdata (`deepsports torvik fetch\|map\|status`, since 2026-11-19): fetches one Parquet per season through `PoliteClient.get_bytes` (key from `~/.config/deepsports/cbbdata.key`, never logged), parses it with an in-memory DuckDB (pure, no warehouse), and maps Barttorvik names to ESPN ids in `config/torvik_teams.csv`. Seasons 2015-2025; no table yet. A row dated D includes D's games: join on `as_of_date <= D - 1`. DATA_SOURCES.md, cbbdata. |
| `sources/oddsapi_history.py` + `oddsapi_cli.py` | The Odds API historical snapshots (`deepsports odds-api-history plan\|probe\|pull\|manifest-pull\|event-pull\|status\|live`, built 2026-11-19 for the paid month; `manifest-pull` added 2026-12-08 for snapshots at arbitrary times): plans night-before (21:00 PT) + morning (09:00 PT) timestamps from the ESPN scoreboard cache with the credit cost, pulls them resumably through `PoliteClient`'s throttle with a credit reserve, caches each response and a credit ledger, and parses a snapshot into book/market/outcome rows (pure). Key from env `ODDS_API_KEY` or `~/.config/deepsports/oddsapi.key`. Files only; no table yet. Since 2026-11-23 `live` is also a scheduled capture (launchd `com.deepsports.oddsapi-live`, `tools/oddsapi-live.sh`: 09:00 + every 30 min 12:00-21:30 PT, college + NBA totals/spreads, 10 books, ~84 credits/day, reserve and end-date guards); `sources/oddsapi_live.py` turns a capture file into line rows (pure). DATA_SOURCES.md, The Odds APIDATA_SOURCES.md, The Odds API. Research helpers on the cached college snapshots (pre-game totals per book, event -> ESPN `game_id` matching with vendor-rename aliases) for the et-v2 backtest: `analysis/et_v2_lines.py`; the backtest scoring rules (C0-C6, K1, K2, bootstrap, Holm): `analysis/et_v2_score.py`. |
| `momentum_freeze.py` | `deepsports momentum-freeze` (since 2026-11-23): at the 18:30/19:00/19:30 PT capture slots, freezes the momentum forward test's model inputs (tomorrow's college `predictions` rows for ncaab-v1, -v1-early, -v1.1alt via one read-only open, plus a byte copy of `.sync/manualbets-export.json`) write-once under `reports/momentum-forward/frozen/<D>/<HHMM>/`. Never a writer. DATA_MODEL.md, "Files outside the warehouse". |
| `sources/geonames.py` + `venue_geo.py` + `venues_cli.py` | Venue geography (`deepsports venues fetch\|build\|status`, since 2026-11-22): `fetch` downloads the GeoNames gazetteer dumps once (2 requests, `PoliteClient.get_bytes`); `build` (offline, writer, ~20 s) backfills `games.venue_id`/`venue_state` from cached scoreboards for rows that predate them, geocodes every venue's (city, state) to a GeoNames place (pure matcher with reviewed overrides) and replaces the `venues` table (lat/lon, elevation, IANA time zone). Run after `update` by the scheduled sync. Feeds college `travel_km` and the `team_home_venues` view. DATA_SOURCES.md, GeoNames. |
| `config.py` | Paths, timezones, rate limit. All of them can be overridden with `DEEPSPORTS_*` env vars. |

### 2. Storage (`data/` → `/Volumes/ExFATStorag/DeepSports/data`, git-ignored)
- **Raw landing zone:** `data/raw/espn/<league>/{scoreboard/YYYYMMDD, summary/<game_id>, teams}.json.gz`
  (`nba`, `ncaab`; plus `summary_pregame/` injury snapshots and `core_odds/`), and
  `data/raw/cbbdata/torvik_archive/<season>.parquet` (Barttorvik daily ratings, files only).
  `data/raw/geonames/{cities500,US}.zip` (GeoNames gazetteer dumps, read by `venues build`).
  `data/raw/oddsapi/historical/<sport>/<markets>/<regions>/<UTC stamp>.json.gz` (The Odds API snapshots, files only)
  and `data/raw/oddsapi/live/<sport>/<UTC 30-min slot>.json.gz` + `live/ledger.jsonl` (live capture, files only).
  It's an exact copy of what the source returned, so parsers can be fixed and re-run without refetching.
- **Circa files** (`/Volumes/ExFATStorag/DeepSports/circa/`, `config.CIRCA_*`): `screenshots/<date>/` (local
  day) and `lines/<date>.json` (contract in API.md, "Circa").
- **Book files** (`/Volumes/ExFATStorag/DeepSports/books/`, `config.BOOKS_DIR`): `<book>/<date>.json` from OddsPapi
  (same contract) and `raw/` responses.
- **Warehouse:** `data/deepsports.duckdb` (schema in DATA_MODEL.md). DuckDB is used because the
  workload is analytical (scans and aggregates over seasons), it's a single file, and it reads straight into pandas/polars.

### 3. Agent layer (Claude Code)
- Dev agents (`architect`, `data-engineer`, `data-analyst`, `frontend-dev`, `reviewer`) live in the repo
  root's `.claude/agents/` and are orchestrated by the main session ([../../AGENTS.md](../../AGENTS.md)).
  Runtime agents (`bettor`, `calendar-agent`) and the skills `/sync-game-calendar` and `/ensemble-betting`
  live in `DeepSports/.claude/`, because the scheduled jobs run headless Claude from `DeepSports/`.
  Who owns which paths and the tools registry: [AGENTS.md](../AGENTS.md).
- `/sync-game-calendar` skill (`.claude/skills/sync-game-calendar/SKILL.md`): refreshes data,
  reads `config/calendar.toml`, and reconciles Google Calendar events through the Google Calendar
  connector. Events are matched by the key `deepsports:nba:<game_id>` in their description, so a sync can
  safely be repeated.
- Scheduled runs (`tools/scheduled-sync.sh`, launchd 08:00/14:00) do every warehouse step themselves
  (update, opening lines for recent finals, predict, paper log; model picks once a day: weekdays 14:00, Saturday and Sunday 08:00, each
  covering the games until the next run). The picks job (`tools/model-picks-daily.sh`)
  runs `books grab` and `circa read` (Circa, then WH) first, then sends the picks (the To The Moon proposal message was retired
  2026-11-23; the 21:00 job sends the lotto card). The scheduled calendar sync was scrapped for now
  (2026-11-13); the skill still runs by hand (`calendar-agent`). Headless Claude's Bash sandbox can't open
  DuckDB on the external drive, so a headless run would need `upcoming --json` exported first.
- Evening book grab (`tools/books-evening.sh`, launchd `com.deepsports.books-evening` at 21:00): `books grab --early`
  (tomorrow's Caesars lines into `books/williamhill/early/`), then `early-totals log`, the pre-registered `et-v1`
  forward test (`analysis/early_totals.py`; rule in docs/results/2026-11-15-early-totals-preregistration.md),
  and in the same command its altitude shadow `et-v1-alt` (`analysis/early_totals_alt.py`, the `ncaab-v1.1alt`
  total in place of `ncaab-v1`'s; own files under `reports/early-totals/alt/`, never touching et-v1's), then the
  shooting-luck shadow `et-v1-luck` (`analysis/early_totals_luck.py`, `ncaab-v1.1luck` total, `luck/`, summary on stderr).
  After Circa's night-before read, `early-totals context --log` (`analysis/early_totals_context.py`, its own
  process) records each bet's market context (opener, DraftKings at the bet line's time, Caesars feed, WH +
  Circa screenshots) in `reports/early-totals/context.jsonl`; describe-only.
  Watch-only, append-only records under `reports/early-totals/`, no stakes.
- Momentum forward test grading (`deepsports momentum-forward status|grade`, by hand; `analysis/momentum_forward.py`
  pure, `momentum_forward_cli.py` I/O): rebuilds each night at T from the live Odds API captures and the frozen
  inputs (`reports/momentum-forward/frozen/`), one read-only warehouse open for games, finals and closes, and
  appends `nights`/`bets`/`grades.jsonl` under `reports/momentum-forward/`. `status` shows coverage only; the
  test (`grade --verdict`) is gated on the pre-registered verdict date.
- Bet-earlier test of et-v1 (`deepsports bet-earlier log|status|grade`; `analysis/bet_earlier.py` pure,
  `bet_earlier_cli.py` I/O; pre-registered 2026-12-02): at the 18:00 capture slot `tools/oddsapi-live.sh` runs
  `log`, which applies the et-v1 rule at WH's 18:00 line to tomorrow's games (DS rows made by T, one read-only
  open; ManualBets export fresh at T) and appends the picks write-once to `reports/bet-earlier/picks.jsonl`.
  `grade` (by hand) rebuilds each night from the captures (18:00 and 21:00 WH lines), the momentum freezes
  (1830/1900/1930) and the T log, and appends `nights`/`bets`/`grades.jsonl`; `status` shows counts only and
  `grade --verdict` is gated after D 2027-03-14. Part A (2025-26, descriptive): `tools/bet_earlier_part_a.py`.
- Parlay-leg forward test grading (`deepsports parlay-forward status|grade`; `analysis/parlay_forward.py` pure,
  `parlay_forward_cli.py` I/O, `analysis/shooting_luck.py` for F4): F1 college overs at venues >= 1,200 m, F2 NBA
  rest edge ATS, F3 Circa vs Pinnacle college totals, F4 et-v1 legs split by shooting luck. One read-only
  warehouse open (games, venues, `team_game_context` rest, closes/openers, box scores), the Circa grab files,
  the Odds API live captures and `reports/early-totals/bets.jsonl`; appends `legs`/`days.jsonl` under
  `reports/parlay-forward/`. `status` shows counts and coverage only; `grade --verdict` is gated on D 2027-04-11.
  `grade` runs in `tools/scheduled-sync.sh` right after the momentum grade.
- Line capture (`tools/odds-snapshot.sh`, launchd `com.deepsports.odds` every 30 min at :15/:45):
  `deepsports odds-snapshot` fetches today's and tomorrow's scoreboards (NBA + college) and writes
  only `pregame` odds rows. No Claude involved. It fetches before opening the warehouse and skips
  (exit 0) whenever another writer holds the lock, so the scheduled sync always wins.
- Pre-tip injury refresh (`tools/pretip.sh`, launchd `com.deepsports.pretip` every 30 min at :20/:50):
  `deepsports pretip` picks NBA games tipping in the next 5-100 minutes (short read-only open), fetches
  one fresh ESPN summary per game with no lock held (`pipeline.fetch_injury_snapshots`), then in one
  short writer session stores the pre-tip snapshots (`injury_captures`/`injury_reports`) and writes model
  `v1.1i` predictions for exactly those games. Same yielding rules as the odds job. No Claude involved.
- The global Claude Code Stop hook (`~/.claude/tools/notify.py`) posts each finished turn to
  Discord. That's how agent runs report back.
- Mermaid (`tools/diagram.sh`) renders the diagrams.

### 4. Apps (`deepsports serve`, port 8787)
- **API** (`src/deepsports/api/`, contract in [API.md](API.md) incl. v2; `bets.py` reads the owner's open bets from the SportsRLAgent logs, read-only, for the `bets` card field and `/api/bets`): live endpoints take `league=nba|ncaab`; game cards
  carry the latest *pre-tip* prediction (read with a 1.5s warehouse timeout, so it's null rather than slow).
  - `live.py` fetches the scoreboard and summaries from ESPN with an in-memory TTL (scoreboard 30s live, a live game's summary 10s, 5 min idle).
    It never touches DuckDB, so live scores keep working while data jobs run.
  - `warehouse.py` serves standings and team pages through short read-only DuckDB connections, and returns 503
    `warehouse_busy` while a job holds the lock.
  - `circa.py`: `POST /api/circa/screenshots[?book=williamhill]` (multipart images, size and count capped; the API's one write,
    from the `/circa` LAN page) and `GET /api/circa/screenshots/today` (counts only).
  - `picks.py`: `GET /api/picks/today`, the newest model-picks run (top 5 with Circa/WH prices; files only,
    no stakes), shown by the Picks button on Today in BetDesk and the LAN app.
    Never opens DuckDB.
  - `views.py` holds pure shaping functions (game cards, box scores, glance lines). CORS allows GET from any
    origin for the glasses WebView.
- **Mobile web app** (`web/`, Vite + React + TS PWA): built into `web/dist` and served at `/` by the same process.
  Frozen since 2026-11-10 (LAN + glasses build); new UI work happens in `../BetDesk/web`, whose Cloudflare
  Worker reads this API live through a Cloudflare Tunnel on this Mac, GET only (`../BetDesk/CLAUDE.md`).
  Open `http://<mac-lan-ip>:8787` on the phone.
- **G2 glasses plugin** (`glasses/`, served at `/glasses/`): an Even Hub plugin that polls `/api/bets` and
  `/api/parlays` (the owner's open bets and parlays, since 2026-11-27) and draws text on the G2. SDK calls sit behind `src/even.ts`; formatting is pure and tested. See glasses/README.md and
  [research/even-realities-g2.md](research/even-realities-g2.md).

### 5. Analysis and models (`src/deepsports/analysis/`, guide: [analysis/README.md](../analysis/README.md))
- `market.py`: home-court advantage and betting-market accuracy (closing and opening lines).
- `elo.py` / `evaluate.py`: Elo ratings with pre-game probabilities, scored against baselines and the
  de-vigged closing moneyline.
- `features.py`: pre-tip features per game: Elo diff, rest/back-to-back/travel (from the
  `team_game_context` view), shrunk recent form and efficiency. A game counts as "known" only 4h after
  its tip, and odds are never used as features. Injuries are off by default; only pre-tip snapshots are
  allowed (historical ESPN injury lists are fetch-time, so they'd leak; see DATA_SOURCES.md).
- `model.py` / `backtest.py`: logistic (win prob) and ridge (margin, total) models, a walk-forward
  backtest by season vs the closing line, and `predict_upcoming` rows for the `predictions` table.
  `v1.1i` is v1.1 with the injury override (players.py): for scheduled games, a team's latest pre-tip
  snapshot (`Out` players) replaces "played the previous game"; a team without one keeps the box-score
  rule, and only games with at least one captured team get a v1.1i row. The override is tied to the label
  (`INJURY_OVERRIDE_VERSIONS`). The API shows v1.1i first, then v1.1; the calendar
  (`config.CALENDAR_EXCLUDED_VERSIONS`), paper log and ensemble stay on v1.1 (DECISIONS 2026-11-10).
- `deepsports predict` runs in the twice-daily sync: it trains v1 on all completed NBA games and writes
  pre-tip predictions for the next 14 days. `prediction_results` (view) grades them after each game;
  `record.py` summarizes the record vs the closing line for `/api/predictions/record`.
- `ensemble.py` (experiment, not shipped): Ensemble v2 (Elo + v1.1 + gradient-boosted trees) with
  validate / holdout / report steps; the 2025-26 holdout is scored once (marker in `models/ensemble_v2/`).
  Result: no better than v1.1 (docs/results/2026-11-04-ensemble-v2.md).
- `ncaab.py`: college v1 (`ncaab-v1`), run by `deepsports predict --league ncaab` in the scheduled sync; a game
  is predicted only once both teams are D1 with ≥5 completed games this season (ratings restart each season).
  `ncaab-v1-early` covers teams with >= 1 game (from the prior model since 2026-11-06); the API flags it `early`,
  the web app shows it only when the owner turns on "Early-season predictions", and the glasses and calendar
  never show it. `predict_upcoming_versions` fits each model once per run and applies each version's gate. It reuses `elo.py` / `features.py` /
  `players.py` / `market.py` with a `league` parameter, pools non-D1 opponents into one Elo team, and adds
  opponent-adjusted ridge ratings. Conference flags come from the raw ESPN summaries. The API shows it on college cards. Backtest: beats Elo,
  doesn't beat the close (docs/results/2026-11-04-ncaab-v1.md).
- `ncaab_prior.py`: college v1 with a cross-season prior (Elo carry-over 0.75 + last season's ridge ratings
  as a prior worth ~8 games, `prior_rows` training filter). Study (tune / holdout, scored once; marker in
  `models/ncaab_prior/`): beats no-prior and Elo, still behind the close (docs/results/2026-11-06-ncaab-prior.md).
  Live since 2026-11-06: `live_rows` (same features as the study's prior arm, plus scheduled games) feeds
  `ncaab-v1p` (>= 5 games, graded beside `ncaab-v1`, hidden from cards/glasses/calendar via
  `config.HIDDEN_MODEL_VERSIONS`) and `ncaab-v1-early`, from one fit per run.
- `altitude.py` + `ncaab-v1.1alt` (since 2026-11-23, watch-only): venue elevation and km climbed/dropped vs
  each team's home arena (from `venues` / `games.venue_id`) added to `ncaab-v1`'s total model only; frozen
  `models/ncaab_v1_1alt/config.json` (pins v1's config by hash), hidden like `ncaab-v1p`, predicted by the
  scheduled sync after the other college versions. Read only by the `et-v1-alt` shadow; verdict after the
  2026-27 regular season (docs/results/2026-11-22-altitude-feature.md).
- `luck_features.py` + `ncaab-v1.1luck` (from 2026-11-30, watch-only): both teams' shooting luck over their last
  5 games (the F4 definition of `shooting_luck.py`, computed for every game in one pass) added to `ncaab-v1`'s
  total model as `luck_tot`; frozen `models/ncaab_v1_1luck/config.json` (pins v1's config by hash), hidden,
  predicted by the scheduled sync after the altitude shadow. Read only by the `et-v1-luck` shadow; verdict
  after 2027-03-08 (docs/results/2026-11-30-ncaab-luck-shadow-backtest.md, ...-preregistration.md).
- `betting/` (ported from the DeepSeek edge study): `grading.py` grades spread/total/moneyline bets
  (refunded pushes, -110 default, ROI with a day-clustered bootstrap CI, CLV, price sensitivity,
  drawdown); `audit.py` drops bets on >3x-median open→close moves and lists the biggest-edge wins;
  `loaders.py` shapes warehouse rows for both. Pure except the read-only loaders. `simulate.py` keeps
  its own bankroll engine (it sizes stakes per day; see DECISIONS 2026-11-04).
- `feature_test.py`: feature-injection walk-forward for v1.x (NBA, monthly) and ncaab-v1 (weekly):
  checks the baseline reproduces bit-for-bit, adds candidate columns, and scores the change in the gap
  to the closing line with a day-clustered bootstrap.
- `calibration.py`: calibration study for the displayed win probabilities (oos / tune / holdout steps,
  scored once; configs + markers in `models/calibration/`): reliability, ECE, calibration slope, confidence
  buckets, the moneyline-picks selection effect, Platt / temperature / L2 candidates. Result: both models are
  calibrated about as well as the sample can show; the pick gap is the winner's curse
  (docs/results/2026-11-06-calibration.md). The declared rule passed narrowly, so `v1.1c` (`model.py`,
  win C 0.03) and `ncaab-v1c` (`ncaab.predict_upcoming_calibrated`, win C 0.1) exist, but they aren't in
  `deepsports predict`, the sync or the API.
- `fatigue.py`: top-8 accumulated player load in a time window (edge study B3), pure.
- `player_impact.py` + `player_impact_eval.py` (research tooling, not wired into any model, job, the API
  or the ensemble): as-of NBA player ratings (game-level ridge "RAPM-lite" on minute shares) and injury
  impact in points (expected rotation x ratings, OUT players' minutes redistributed; OUT from an explicit
  list, the "missed the previous game" proxy, or the leaked oracle for a ceiling), plus the walk-forward
  backtest of the v1.2 candidate and its market tests. Result: no edge, star ratings not face-valid,
  dropped (docs/results/2026-11-11-player-impact.md).
- `model_picks.py`: the daily watch-only picks (since 2026-11-13, replacing the scheduled vote). Reuses the
  ensemble slate and ManualBets attach; a bet qualifies when both models are on the same side of the
  spread or total, strong at 4+ points past the line each, lean at 3+, judged at the best quote among
  DraftKings and Circa's and William Hill's (Caesars feed) lines from today's `books/` files; top 5, one per
  game, each shown with both books' quotes; games a run in the last 36 h already posted are left out of the
  top 5 and listed separately when their line has moved the bettor's way. Runs in
  `reports/model-picks/<run>/`, graded with `ensemble_bets.grade_pick`. No warehouse writes, no Claude.
- `src/deepsports/moon/` (`deepsports moon`, since 2026-11-13; outside `analysis/`): To The Moon (betting).
  Risk tiers (incl. `ticket2` and `mix`, the default) + a seeded Monte Carlo at −vig over `--months`
  (`tiers.py`, `sim.py`), proposals for a tier from the latest model-picks run (`picks.py`), repriced at
  Circa's lines (screenshots, plus OddsPapi's Circa feed; screenshots win) when a lines file exists (`circa.py`: a worse line or price drops the leg), and an
  append-only ledger of the owner's real bets at
  `../logs/moon/bets.csv` (`ledger.py`, edge 5; grading reads finals read-only and appends result rows).
  `lotto.py` (since 2026-11-23, the default play): the nightly parlay card from et-v1's legs (rule lotto-v2: $1 top-7 test
  ticket + $0.25 7-leg spread tickets), logged to `reports/moon/lotto/cards.jsonl` and sent by `tools/books-evening.sh`; `moon lotto grade`.
  `helper.py` (2026-11-29): the parlay helper note sent right after the card (`moon helper`; altitude overs, et-v1
  shooting-luck flag via `analysis/shooting_luck.py` when present, ML padding legs, rules of thumb; one read-only
  warehouse open, writes nothing).
  Not served by the API. Guide: [TO_THE_MOON.md](TO_THE_MOON.md).
- `ensemble_bets.py` + `/ensemble-betting` skill + `bettor` agent: a watch-only vote (by hand only since 2026-11-13). `ensemble-bets
  context` builds a slate (games tipping 1 h to N days out with a pregame line: lines + prices, line
  movement, the display model's prediction, season form, rest/travel, NBA pre-tip injuries with mpg/ppg)
  and one shuffled context file per agent in `reports/ensemble-bets/<run>/`; N `bettor` subagents
  are launched in one message and each returns picks JSON (since `+tools1` they may research: files incl.
  ManualBets, `curl -s` on the read API, the web; no other commands, and never other bettors' picks or
  earlier runs); `tally` grades nothing, takes line
  and price from the slate, drops picks on games already tipped, and reports strict-majority picks; `table` renders them for Discord;
  `grade` scores every run's majority and agent picks against finals. No warehouse writes.
  `--manualbets <json>` (`manualbets_context.py`, pure) adds ManualBets' view to each game: its XGBoost
  numbers, Kelly recommendations (bankroll fractions) and best Odds API prices, from the file
  `../ManualBets/tools/export_predictions.py` writes (boundary edge 4; `tools/manualbets-export.py` runs
  the NBA half on the LAN Raspberry Pi, since nba.com blocks this Mac's VPN, and college here). Context version gets `+mb1`; `none` tells the bettors the facts are missing.
- `paper.py`: forward paper-trade log (watch-only). Three frozen rules (`ncaab-total-t7`,
  `nba-total-t4`, `nba-load-under`) log bets before tip-off into `paper_bets` (insert-only) via
  `deepsports paper log` in the scheduled sync; `paper_results` (view) grades them and
  `deepsports paper report` summarizes record, ROI and CLV per rule with `betting/`.

## Data flow (routine update)
1. `deepsports update` fetches one scoreboard per day from today−3 to today+14
   (US/Eastern game days), always refreshed.
2. Games are upserted. For games that haven't started, a pregame odds snapshot is stored
   if the line or a spread/total price changed. Between updates, `deepsports odds-snapshot`
   (every 30 min) adds the same kind of snapshot for today's and tomorrow's games.
   Injury snapshots: `update` takes one per game in the next 2 days; `deepsports pretip` (every 30 min)
   takes another for each NBA game tipping within ~100 minutes and re-predicts it with v1.1i.
3. Final games without a box score get their `summary` fetched → team and player box
   scores + the closing line.
4. Every run is recorded in `ingest_runs` (request count, rows, errors).

## Constraints and gotchas
- **One process at a time on the DB.** DuckDB allows a single writer, and while a job holds it other
  processes (even `status`) can't open the file. Don't run jobs in parallel.
- **No date ranges at ESPN.** `scoreboard?dates=A-B` returns 400, so the pipeline fetches one day at a time.
- **ESPN's season label** is the year the season ends: `season_year=2027` means 2026-27.
- **Times** are stored in UTC. Calendar output uses `DEEPSPORTS_TZ` (default America/Los_Angeles).


Friends’ FanDuel sheet: `analysis/friends_sheet.py` reads the 21:00 Odds API capture, the ManualBets export and the warehouse read-only, applies the et-v1 rule to FanDuel totals, and sends qualified college games to a separate webhook. It has no scheduled invocation: the owner wants delivery only after screenshots and a request for predictions. The screenshot-driven workflow remains to be implemented; Discord accepted a test message, but prediction delivery is unverified. This capture ends 2026-12-24 unless the owner selects a continuation source.
