# Read API (contract)

Served by `uv run deepsports serve` (FastAPI + uvicorn) on `http://0.0.0.0:8787`, so the
phone on the same Wi-Fi uses `http://<mac-lan-ip>:8787`. The same server hosts the built web
app (`web/dist`) at `/`. All responses are JSON; times are ISO 8601 with offset.

**Data freshness:**
- **Live endpoints** (`/api/scoreboard`, `/api/games/{id}`) proxy ESPN through `PoliteClient`
  with an in-memory TTL: scoreboard 30s if any game is in progress, 5 min otherwise; a game's
  detail 10s while that game is in progress, 5 min otherwise. They never touch DuckDB, except to
  attach predictions when the warehouse is free (see v2).
- **Warehouse endpoints** (`/api/standings`, `/api/teams/{abbr}`) read DuckDB in read-only mode.
  While a collection job holds the DB, they return **503** `{"error": "warehouse_busy"}`;
  the client should show "Stats refreshing, try again shortly".

## Types
```ts
type TeamRef = {
  id: string; abbr: string; name: string;      // "LAL", "Los Angeles Lakers"
  short_name: string;                          // "Lakers"
  logo: string | null;                         // ESPN logo URL
  record: string | null;                       // "5-3"
  followed: boolean;                           // in config/calendar.toml
};
type GameCard = {
  id: string;
  state: "pre" | "in" | "post";
  status: string;          // "STATUS_IN_PROGRESS", "STATUS_FINAL", "STATUS_POSTPONED", ...
  status_text: string;     // "Q3 4:12", "Halftime", "Final", "Final/OT", "7:30 PM" (local)
  period: number | null;   // 1-4, 5+ = OT
  clock: string | null;    // "4:12"
  start_time: string;      // local ISO
  home: TeamRef & { score: number | null; linescores: number[] };
  away: TeamRef & { score: number | null; linescores: number[] };
  broadcasts: string[];
  odds: string | null;     // "LAL -11.5, O/U 238.5" (pre-game only)
  venue: string | null;
  followed: boolean;       // either team followed
  bets?: string[];         // labels of the owner's open bets ("TOR -2.5", "Over 216.5"); only when present and not final. Never the stake
};
```

## Endpoints
| Method & path | Returns |
|---|---|
| `GET /api/health` | `{ok: true, warehouse: "ok" \| "busy", now: string}` |
| `GET /api/scoreboard?date=YYYY-MM-DD` | `{date, games: GameCard[], live: boolean, refresh_seconds: number, next_followed_game?: GameCard \| null}`. `next_followed_game` (today only) is the first followed game not yet started, looking up to 7 days ahead. Defaults to today's US/Eastern game day. Followed teams' games sort first, then by start time |
| `GET /api/games/{id}` | `{game: GameCard, teams: TeamBox[], players: {[team_id]: PlayerLine[]}, refresh_seconds}` |
| `GET /api/standings` | `{season: "2026-27", conferences: [{name: "East" \| "West", teams: StandingRow[]}]}` |
| `GET /api/teams/{abbr}` | `{team: TeamRef, standing: StandingRow, recent: GameResult[], upcoming: GameResult[]}` (last 10 / next 5) |
| `GET /api/glance` | `{lines: string[], refresh_seconds}`: compact text for the glasses, e.g. `"LAL 98-95 SAC  Q4 2:31"`, `"GS vs MIA  7:00 PM"`; followed teams only, ≤ 30 chars per line |
| `GET /api/followed` | `{teams: string[]}` |

```ts
type TeamBox = { team_id: string; abbr: string; fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, reb,
                 ast, stl, blk, tov, pf, points_in_paint, fast_break_points: number | null };
type PlayerLine = { athlete_id: string; name: string; starter: boolean; did_not_play: boolean;
                    dnp_reason: string | null; minutes, pts, reb, ast, stl, blk, tov, pf,
                    fgm, fga, fg3m, fg3a, ftm, fta, plus_minus: number | null };
type StandingRow = { abbr: string; name: string; logo: string | null; conference: string; wins: number;
                     losses: number; pct: number; games_back: number; home: string; away: string;
                     last10: string; streak: string; followed: boolean };
type GameResult = { id: string; date: string; opponent: string; home: boolean;
                    result: "W" | "L" | null; score: string | null; status_text: string };
```

## Conventions (clarified 2026-11-03)
- `GameResult.opponent` is an abbreviation; `score` is from the team's own side (`"112-104"`); `date` is a local ISO timestamp.
- `players` in `/api/games/{id}` is keyed by team `id`. Before tip-off, `teams` and `players` are empty.
- Scores are `null` before tip-off. Standings rows come in seed order (sorted by win %), so a row's position is its seed.
- Errors: unknown game or team → 404 (FastAPI shape `{"detail": "..."}`); clients should key on the status code.
  Busy warehouse → 503 `{"error": "warehouse_busy"}`. Warehouse unreachable (drive unmounted, or the
  macOS removable-volume permission not yet granted, detected by a 5s open timeout) → 503
  `{"error": "warehouse_unavailable"}`; the web app shows both as "refreshing". ESPN unreachable → 502
  `{"error": "upstream_unavailable"}`.
- Live endpoints cache ESPN responses in `~/Library/Caches/DeepSports/live` (internal disk), so they work
  without the external drive.
- `/api/standings` and `/api/teams/{abbr}` have no `refresh_seconds`; the web app refreshes them every 10 minutes.
- CORS: any origin may `GET` (for the G2 glasses WebView).

## Parlays (2026-11-23)
`GET /api/parlays` → `{parlays: Parlay[], live, refresh_seconds}`: the owner's parlays from the To The Moon ledger
(`../logs/moon/bets.csv`, read-only; voided rows dropped) that are ungraded, or graded but placed today (PT), newest
first. `Parlay = {id, placed_at, book, tier, price (American odds of the ticket), status ("alive" | "won" | "lost" |
"push", or the graded result), won, lost, push, pending, legs}`; `legs` in tip order, each `{game_id, label ("Over
145.5"), matchup ("Away Team @ Home Team" from the scoreboard, or null), away_abbr, home_abbr (or null), start_time, state, status_text, away_score,
home_score, status ("won" | "lost" | "push" | "pending"), note ("130 pts, needs 11 more")}`. A live total is decided
early when it can't change (an over already past the line = won, an under past it = lost). Games are looked up on
the scoreboards from 2 days back to 2 ahead. **Never the stake or payout.** Code: `src/deepsports/api/parlays.py`.

## Open bets (2026-11-09)
`GET /api/bets` → `{games: GameCard[], live, refresh_seconds}`: every game (NBA and college, yesterday to
tomorrow ET) that has an open owner bet in the SportsRLAgent bet logs, each with `bets: string[]` labels.
Live first, then upcoming, then finals (a finished game stays until its bet is graded in the log).
Labels only, never the stake. The web app's Bets tab polls it.

## v2 additions (2026-11-04): college basketball + predictions
**League:** live endpoints take `league=nba|ncaab` (default `nba`): `/api/scoreboard?league=ncaab&date=...`,
`/api/games/{id}?league=ncaab`. College scoreboards cover all D1 games for the day (~30–60), followed teams first.
Standings and team pages stay NBA-only for now.

```ts
type Prediction = {
  model: string; model_version: string; created_at: string;   // made before tip-off
  p_home_win: number;            // 0..1
  pred_home_margin: number;      // + = home wins by this many
  pred_total: number;            // combined points
  favorite_abbr: string;         // team with p >= 0.5
  favorite_prob: number;         // max(p, 1-p)
  // present once the game is final:
  result?: { winner_correct: boolean; margin_error: number; total_error: number };
};
// GameCard gains:
//   league: "nba" | "ncaab"
//   prediction: Prediction | null   (null if no pre-tip prediction exists; NBA shows v1.1i if it exists, else v1.1, else the latest non-hidden one (see v4 below), college shows ncaab-v1 once both teams have ≥5 games, else ncaab-v1-early when a team has 1-4; ncaab-v1p is never shown on cards)
//   prediction.early: boolean   (true for ncaab-v1-early; the web app hides these unless the owner turns on "Early-season predictions"; the glasses never show them)
```

| Method & path | Returns |
|---|---|
| `GET /api/glance` | Now includes followed games from **both** leagues (college lines unchanged in format, e.g. `"SMC vs NEV  1:30 PM"`) |
| `GET /api/followed` | `{teams: string[] /* NBA, unchanged */, by_league: {nba: string[], ncaab: string[]}}` |
| `GET /api/predictions/record?league=nba\|ncaab&days=30&model_version=...` (model_version defaults to `v1.1` / `ncaab-v1`, even though NBA cards prefer v1.1i; also e.g. `v1.1i`, `v1.0`, `ncaab-v1p`, `ncaab-v1-early`; unknown league → 400 `unknown_league`) | `{model, model_version, window_days, games, winner_accuracy, margin_mae, total_mae, market: {games, winner_accuracy, margin_mae, total_mae} \| null, recent: GradedPrediction[] /* newest first, ≤20 */}` |

```ts
type GradedPrediction = { game_id: string; date: string; matchup: string /* "LAL @ SAC" */;
  favorite_abbr: string; favorite_prob: number; pred_home_margin: number; actual_home_margin: number;
  winner_correct: boolean };
```
Prediction fields are read from the warehouse. If it's busy or unavailable, `prediction` is `null` and `/api/predictions/record`
returns 503 like the other warehouse endpoints.

### v2 clarifications (2026-11-04, after frontend integration)
- Scoreboard responses include a top-level `league` field.
- `GameCard.neutral_site: boolean`: show "vs" instead of "@" (common in college).
- Before tip-off, `/api/games/{id}` returns `teams: []` and `players: {}`.
- `/api/predictions/record` with 0 graded games: `games: 0`, metric fields are `null`, `market: null`.

## v4 (2026-11-10): injury-aware NBA predictions (v1.1i)
- NBA cards (`/api/scoreboard`, `/api/games/{id}`, `next_followed_game`) pick the prediction per game in this
  order: `v1.1i` (v1.1 + the pre-tip ESPN injury report, written by `deepsports pretip` 5-100 min before tip and by
  the scheduled sync), then `v1.1`, then the latest non-hidden pre-tip prediction. College is unchanged (`ncaab-v1`
  first, then the latest non-hidden). Every choice is still made strictly before tip-off.
- No new fields: clients tell the versions apart by `prediction.model_version` (`"v1.1i"`) and see when it was made
  by `prediction.created_at` (ISO 8601, UTC). Show the label: a v1.1i number can differ from the v1.1 one.
- `/api/predictions/record` still defaults to `v1.1` for the NBA; `?model_version=v1.1i` gives the v1.1i record.
  Compare the two on the same games, not by their overall records (DECISIONS 2026-11-10).
- The calendar (`deepsports upcoming --json`) never shows v1.1i.

## v3 additions (2026-11-08): play-by-play and possession
`GET /api/games/{id}?league=nba|ncaab` gains `plays` and `possession`, and reports `refresh_seconds: 10`
while the game is in progress (scoreboard stays at 30; before and after the game stay at 300). Responses
over 1 KB are gzipped.

```ts
type Play = {
  id: string;
  seq: number;              // sequenceNumber; plays sorted ascending by this (NOT ESPN's list order)
  period: number;           // 1-4, 5+ OT for NBA; 1-2, 3+ OT for college
  clock: string | null;     // "4:12" time remaining
  text: string;             // ESPN's description
  team_id: string | null;   // same id space as game.away.id / game.home.id
  away_score: number;       // cumulative AFTER this play, after a running-max fixup
  home_score: number;
  scoring: boolean;
  points: number;           // points scored on this play, 0 if not scoring
  kind: "shot_made" | "shot_missed" | "free_throw_made" | "free_throw_missed" | "rebound" | "turnover"
      | "foul" | "timeout" | "substitution" | "period_end" | "other";
  coord: { x: number; y: number } | null;  // feet: x 0-50 across court, y from baseline (hoop at x=25,y=0);
                                           // null for missing or sentinel values, free throws, non-shots
};
// added to the response:
plays: Play[];   // whole game so far, chronological; [] before tip-off or if ESPN has none
possession: { team_id: string; source: "espn" | "inferred" } | null;  // null when not in progress or unknown
```

**Plays:** `scoring` and made/missed come from ESPN's `scoringPlay`, never the type text. Scores only rise,
so a stale annotation repeats the previous score. Show the headline score from `game.home.score` /
`game.away.score`, not `plays[-1]`: ESPN's per-play scores can differ from the final by a few points
(about 4 of the last 150 NBA games ran over it). `y` can exceed half court on heaves. End of game is
`period_end`. A jump ball, block, steal, violation or review is `other`.

**Possession** is only set for state `"in"`. `source: "espn"` means ESPN said so (a competitor's
`possession: true`, or a `situation` block). Otherwise it's inferred from the latest play, skipping
substitutions, and is `null` whenever it can't be said honestly:

| Latest play | Result |
|---|---|
| Rebound (offensive, defensive, team, dead ball) | rebounder's team |
| Made shot, turnover, offensive foul or charge | other team |
| College `Steal` play | stealer's team |
| Made free throw, last of a set ("2 of 2") | other team |
| Earlier free throw, missed free throw, technical / flagrant / clear-path free throw, or a free throw with no count in its text | `null` |
| Missed shot, block, tip, timeout, end of period, any other foul, review, violation | `null` |
| Halftime / end of period status, a clock of 0, or a play from an earlier period | `null` |

`inferred` is a best guess that lags ESPN's feed. On finished games replayed play by play it matches the next
shooting team about 98-99% of the time after rebounds and turnovers, and about 93% after made shots: an
and-one looks like a change of possession until the foul posts.

## Circa screenshots (owner's uploads; watch-only)
The owner's photos of Circa's odds board, and since 2026-11-16 of William Hill's app, read into lines
before the 14:00 picks (`deepsports circa read [--book williamhill]`, docs/PIPELINE.md). Every
endpoint below takes `?book=circa` (default) or `?book=williamhill` (anything else → 400 `bad_book`);
each book has its own folder, daily limit and lines file, and responses carry `book`. `&early=1`
files an upload as the night-before (opening) screenshots of **tomorrow's** games (`date` = that game
day, folder `screenshots/early/<date>/`, read into `lines/early/<date>.json`); responses carry `early`. These endpoints never open DuckDB and never return stakes.

| Method & path | Returns |
|---|---|
| `POST /api/circa/screenshots` | Body `multipart/form-data`, one or more parts named `file`. → `{date: "YYYY-MM-DD", book, saved: [{name: string, bytes: number}], today_count: number}` (local date; `name` like `"143012-3.png"`) |
| `GET /api/circa/screenshots/today` | `{date, book, count: number, latest_at: string \| null, read: null \| {read_at: string, lines: number, matched: number}}` (ISO 8601 times; `matched` = lines with a game_id) |

| `GET /circa` | Upload page for home Wi-Fi, the owner's way to add screenshots (BetDesk doesn't upload since 2026-11-14) (e.g. `http://172.16.0.61:8787/circa`; Add to Home Screen works). Self-contained HTML, no external resources; a Circa / William Hill tab (remembered on the phone), a Today (2 PM picks) / Tomorrow (opening) switch (opening by default after 17:00), picks images, previews, uploads with progress, shows today's status. Creates the upload code file on first visit |

**Who may POST** (the server binds 0.0.0.0), either:
- **BetDesk tunnel:** a loopback client (127.0.0.1 / ::1; cloudflared forwards from localhost) with no
  `Origin` header or the server's own origin; or
- **LAN (the /circa page):** any client sending header `X-Circa-Upload-Code` equal to the code in
  `~/.config/deepsports/circa-upload-code` (8 digits, mode 600, created on first use; env
  `DEEPSPORTS_CIRCA_CODE_FILE`), compared with `hmac.compare_digest` (spaces/dashes ignored), and no
  foreign `Origin`. The owner sees it with `deepsports circa code` (`--rotate` for a new one); the
  server never logs, prints or returns it, and the page keeps it in localStorage and sends it only in
  that header. The custom header forces a CORS preflight, which the GET-only CORS refuses, so other
  websites can't send it.

Anything else gets 403 `forbidden`. 10 wrong codes from one IP within 10 minutes → 429
`too_many_attempts` for that IP until the window passes (in memory; resets when the server restarts).
The GET stays open like the other read endpoints. At most 2 uploads at once (503 `busy`).

**Upload limits:** request ≤ 60 MB (checked while streaming); type decided by
magic bytes only (PNG, JPEG, WebP; HEIC is converted to JPEG with macOS `sips`); ≤ 10 MB per file; ≤ 30
files per local day (size and count are checked before any decoding or HEIC conversion); all files in a request are saved or none. Client file names and content types are
ignored; names are server-made (`HHMMSS-n.ext`), never overwritten. Errors are JSON
`{error: string, detail: string}`:

| Status | `error` |
|---|---|
| 400 | `bad_request` (not multipart / malformed), `no_file` (no `file` part), `empty_file` |
| 403 | `forbidden` (not loopback and no valid upload code, or a foreign `Origin`) |
| 413 | `request_too_large`, `file_too_large` |
| 415 | `unsupported_type` |
| 429 | `daily_limit`, `too_many_attempts` (wrong upload codes) |
| 503 | `storage_unavailable` (external drive missing or not permitted), `busy` (2 uploads already running) |

**Lines file** `/Volumes/ExFATStorag/DeepSports/circa/lines/YYYY-MM-DD.json` (Python:
`deepsports.circa.load_lines(date) -> dict | None`):
```ts
{ date: "2026-11-14", read_at: string /* ISO 8601 */, files: string[] /* screenshots read */,
  lines: { game_id: string | null; league: "nba" | "ncaab" | null; away: string; home: string;
           market: "spread" | "total" | "moneyline"; side: "home" | "away" | "over" | "under";
           line: number | null; price: number; rotation: string | null }[] }
```
One entry per side visible on the board. `line` is from the bet side's view (home -1.5 = home gives
1.5); totals carry the total; moneyline `null`. `away`/`home` are Circa's names, upper case, oriented to
the warehouse game when matched (a neutral-site game Circa lists the other way round is flipped, side
included). `price` is American. Unmatched lines keep `game_id: null`.

**Book files from OddsPapi** `/Volumes/ExFATStorag/DeepSports/books/<book>/YYYY-MM-DD.json`, book `circa` or
`williamhill` (Caesars' feed), written by `deepsports books grab` (Python: `deepsports.books.grab.load(book,
date)`): the same `lines` entries (always matched, `rotation: null`; names are OddsPapi's, upper case), with
`{date, grabbed_at, book, source: "oddspapi", source_book: "circasports" | "caesars"}` in place of
`read_at`/`files`. The moon proposal (`--circa auto`) merges the Circa file with the screenshot file above,
screenshot lines winning per game, market and side; the model-picks top 5 show both books.

**Home/away is as of the match, not forever** (2026-11-29). ESPN swaps home and away on some neutral-site
games after the lines are matched (night before to after the final), so a stored `side: "home"` can name
the warehouse's current away team. The team names in each line stay right. Readers that pair a stored side
with a warehouse game call `deepsports.circa.match.reorient_payload(data, con=None)` (read-only): it flips
names and side back to the current home/away by name, drops a spread that doesn't mirror or contradicts
the file's own moneyline, and adds `reoriented`/`dropped` counts. `model-picks run` and moon `--circa auto`
do this. At write time `books grab` and `circa read` drop a game's spread (and, against DraftKings, its
moneyline) that fails the same checks or sits 5+ points sign-flipped from ESPN's DraftKings line.
Audit of the other readers (2026-11-30): no API endpoint serves stored book lines (`/api/circa/screenshots/today`
returns counts; `/api/picks/today` serves a run's own `picks.json` + `slate.json`, written together in one
orientation, with team names); the early-totals, context and lotto readers use totals only (orientation-free)
or the book's own team names for display. No contract change. Warehouse odds (game cards, `odds_*` fields)
always follow the game's current home/away (DATA_MODEL.md, `odds_snapshots`, "Orientation").

## Picks (2026-11-14; watch-only)
`GET /api/picks/today`: the newest models-only picks run (`deepsports model-picks run`; weekdays 14:00,
weekends 08:00) made in the last 36 h, for the apps' Picks button. Files only (never DuckDB). Never
returns stakes.
```ts
{ available: boolean; run_at: string | null /* ISO */; rule_version?: string;
  top: Pick[]; more: Pick[] /* other strong/lean picks, best first, at most 10 */;
  counts: { strong: number; lean: number } }
Pick = { game_id: string; league: "nba" | "ncaab"; label: string /* "PHI -7.5" */;
  market: "spread" | "total"; side: "home" | "away" | "over" | "under"; line: number; price: number;
  book: "circa" | "williamhill" | null /* whose quote line+price are; null = DraftKings */;
  tier: "strong" | "lean"; ds_edge: number; mb_edge: number; early: boolean;
  away: { abbr; name }; home: { abbr; name }; tip_utc: string | null;
  books: { circa?: { line: number | null; price: number }; williamhill?: { line; price } };
  best: { line: number | null; price: number; book: string } | null }
```
`available: false` (empty lists) when no run in the last 36 h. `books` is empty for runs made before the
grabber (2026-11-15) or when a book had no line. Since rule `mp-v1.1` (2026-11-16) `line`, `price`, `tier`
and the edges are at the best quote for the bettor among DraftKings, Circa and William Hill (`book` says
which); older runs have no `book` (DraftKings). 503 `storage_unavailable` if the drive can't be read.

