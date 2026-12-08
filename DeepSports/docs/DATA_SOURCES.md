# Data sources

## In use: ESPN public site API (NBA)
Base: `https://site.api.espn.com/apis/site/v2/sports/basketball/nba`. No key required.
It's undocumented and unofficial, so it can change without notice; parser tests run against
saved real responses in `tests/fixtures/` so a format change shows up as a test failure.

| Endpoint | Used for | Notes |
|---|---|---|
| `/teams` | 30 teams, ids, abbreviations | Refreshed on first run or `deepsports teams` |
| `/scoreboard?dates=YYYYMMDD&limit=1000` | Games for one US/Eastern day: status, scores, venue, TV, **pregame odds** | Ranges (`A-B`) return HTTP 400 |
| `/summary?event=<id>` | Team and player box scores, **closing odds** (`pickcenter`), **injuries**, plays, win probability | ~1 MB with plays. Box scores, odds, and injuries are parsed |

### ESPN core API: historical odds
`https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/<id>/competitions/<id>/odds?limit=100`
returns one item per sportsbook with `open`/`close`/`current` blocks and explicit per-side lines
(`homeTeamOdds.close.pointSpread.american`). Used by `deepsports odds-history` to fill gaps.
- **Why it's needed:** the summary's `pickcenter` is empty for 2023-24 and 2024-25 games
  (sampled 2026-11-03), while 2016-2022 and the current season have it.
- **Book choice:** one line per game, chosen in the order DraftKings → ESPN BET → Caesars → FanDuel → BetMGM → the first
  other pregame book. "Live Odds" books are in-game lines and are ignored.
- **Older games** (around 2022) have only flat fields (`spread`, `overUnder`, `moneyLine`), stored as the
  closing line. The flat `spread` is also from the home side.
- **Careful:** `open.total.value` can hold a decimal *price* rather than the total; always read the `american` strings.
- **Prices:** per side, `homeTeamOdds.<open|close>.spread.american` is the spread *price* (the
  line is `pointSpread`), and `<open|close>.over/under.american` are the total prices. The flat
  format has `homeTeamOdds.spreadOdds`, `awayTeamOdds.spreadOdds`, `overOdds`, `underOdds`.

### Known gaps (checked 2026-11-03)
- 8 games from the 2026 playoffs are `STATUS_FINAL` on the scoreboard, but `summary` returns **HTTP 404**, so there's no box score
  (401869391, 401869377, 401869373, 401869402, 401871334, 401871154, 401871337, 401873343). We have their final
  scores; box-score features for them are missing.

- College box scores: 13 of ~12,600 team-games (2025-26 → now) have player points summing to 2 fewer
  or more than the final score in ESPN's own raw data (e.g. 401824356: players 74, score 76). These are reported as known gaps.
- College betting lines are sparser: 91-93% of final games per season have a closing line (2023-24
  93%, 2024-25 92%, 2025-26 91%; the NBA is ~100%). D1-vs-D1 games are ~100% covered (2 or 3 misses a
  season); the gap is games against non-D1 opponents, which mostly have no line (checked 2026-11-05).
- **College closing lines per field (D1-vs-D1, regular + postseason; latest `closing` row; checked
  2026-11-06):**

  | season | games | any closing row | spread | total | moneyline (both sides) | all three |
  |---|---|---|---|---|---|---|
  | 2023-24 | 5,612 | 5,610 | 5,610 | 5,609 | 5,390 | 5,390 |
  | 2024-25 | 5,644 | 5,643 | 5,642 | 5,642 | 5,530 | 5,528 |
  | 2025-26 | 5,633 | 5,630 | 5,588 | 5,616 | 5,394 | 5,366 |
  | 2025-26 Nov 1 – Jan 31 | 3,678 | 3,675 | 3,633 | 3,661 | 3,445 | 3,417 |

  In that 2025-26 Nov–Jan window, 261 games lack a full line: 202 miss only the moneyline (spread and
  total present), 3 have no closing row, the rest miss the spread and/or total (before any sanity
  filter; the analyst's 212 "moneyline only" counted after the spread/total filters).
  **The missing moneylines are upstream, not a parser gap.** In the raw cache, DraftKings' pickcenter
  (and its core-API entry) shows the moneyline as `"OFF"` (`moneyline.home.close.odds = "OFF"`, no flat
  `moneyLine`); 5 games have one side priced and the other `OFF`. Games with no pickcenter fall back to
  the core API's ESPN BET entry, whose `close` block has no `moneyLine` (only `open`). Books take the
  moneyline off big mismatches: 148 of the 228 no-moneyline games had a closing spread over 20 points, 54
  were within 10. **Recoverable:** 61 of those games (46 with spreads within 10) have an ESPN BET closing
  moneyline in the cached core-API response while DraftKings is `OFF`. We don't mix books in one closing
  row today; filling them would be an offline re-parse from cache (no requests) if the owner wants it.
- **College 2023-24 player boxes are incomplete (checked 2026-11-05):** in ~360 team-games ESPN's raw
  box drops a player's line and lists a DNP row without an athlete id (stored as `noid:...`, NULL
  stats), so player points fall short of the team total (e.g. 401579052 SELA: players 67, score 77).
  Team totals and scores are right. 2024-25 has 1 such game. `deepsports check` reports them as
  known gaps (`has_noid`); don't use 2023-24 college player rows for team-level sums.
- **11 college team-games are known points gaps (checked 2026-11-05, 4 added 2026-11-23; `deepsports check` warns on exactly these
  team-games via `quality.KNOWN_POINTS_MISMATCH`, any other mismatch > 2 still fails),** all D1 vs non-D1 games
  where ESPN's own raw box disagrees with the score by more than 2 (e.g. 401597895 JWNC: players 15,
  score 61; 401722338 HAW: players 110, score 96): 401597895, 401597922, 401608976 (2023-24);
  401720664, 401722030, 401722338, 401727325 (2024-25); 401377086 (both teams: ESPN lists one player on both boxes), 401483337, 401491692 (2021-22, 2022-23).
  Upstream; the stored rows match the raw data. A stored box that ESPN later corrected (an early, incomplete
  box, e.g. 401925079 on 2026-11-14) is not a known gap: refetch it with `deepsports boxscores --league ncaab --game ID`.

What's available but not parsed yet (it's already in the raw zone for completed games):
play-by-play, win probability, season series, quarter linescores.

### Injuries: only pre-tip snapshots are usable (checked 2026-11-03)
The summary's `injuries` array is each team's **current** injury report at fetch time, not the
report before that game. Evidence from all 7,090 cached completed summaries (2021-22 → now,
fetched 2026-11-03/04):
- In every season before the current one, **100%** of entries have an update `date` more than
  30 days *after* tip-off; they're dated around 2026-10/11.
- The 2021-10-20 BOS @ NY summary lists Devin Carter (in college in 2021) and the same
  Pritchard/Tatum entries, dated 2026-11-03, as the upcoming 2026-11-05 BOS game.
- Players the list marks `Out` usually played: 241/273 (2021-22) up to 2,144/2,443 (2025-26)
  of those in the box score. Only 2/664 injury-type DNPs in 2021-22 were on the list.
So historical injuries would leak future information (and are mostly wrong anyway). They're stored
with `captured_before_tip = false`. Models must use only snapshots taken before tip-off
(`pipeline.collect_injury_snapshots` in `update`, and `deepsports pretip` 5-100 min before NBA tips;
`pregame_injuries` view). Model v1.1i reads only status `Out`. Pre-game summaries are about 17 KB
gzipped; each snapshot is kept in the raw zone under its own timestamp. Fields: `status`
(`Out` / `Day-To-Day`), `date`, `details.type/detail/side/returnDate`; no missing athlete ids seen.

### Odds conventions (verified 2026-11-03)
- Provider: DraftKings (via ESPN).
- `spread` is from the **home team's** side: negative = home favored (`ATL @ WSH`, ATL −1.5 → `spread = 1.5`).
- Moneylines are American odds; the string `"EVEN"` is stored as 100.
- **Spread/total prices (checked 2026-11-06)** are stored as American ints
  (`spread_home_price`, `spread_away_price`, `over_price`, `under_price`):
  - Scoreboard `odds[]`: `pointSpread.home/away.close.{line,odds}` and
    `total.over/under.close.{line,odds}` (`"-111"`). For an upcoming game `close` is the
    current line; `open` is the opening line (not stored from the scoreboard). All 11 NBA games
    with odds on the 2026-11-04 fixture carry all four prices.
  - Summary `pickcenter[0]`: flat `homeTeamOdds.spreadOdds`, `awayTeamOdds.spreadOdds`,
    `overOdds`, `underOdds` (floats like `-105.0`), plus the same `pointSpread`/`total` blocks
    as the scoreboard (used as a fallback). NBA and college identical.
  - Core API: see above. On NEV-UNLV (401829317) the summary and core closing prices agree.
    They don't always: on NBA 401358773 (2021-22) the summary pickcenter is `consensus`
    -1.5 / 234 at -112/-108 while the core API's DraftKings line is -1.5 / 234 at -115/-105.
    So historical prices are backfilled only from the response a row was built from
    (`deepsports prices-backfill`, offline, raw cache only; PIPELINE.md).
  - A price-only move (same line, different juice) counts as a line move and writes a new
    `pregame` row (docs/DECISIONS.md 2026-11-06).

### Etiquette
- At least 1 second between requests (`DEEPSPORTS_MIN_INTERVAL`), backoff on 429/5xx,
  honest User-Agent `DeepSports/0.1 (personal sports research project)`.
- Settled responses are cached forever and never refetched, so backfills are one-time costs.
- An NBA season backfill is ~270 scoreboards + ~1,300 summaries, about 30 minutes.
- A college (D1) season backfill is ~166 scoreboards + ~6,300 summaries (~1.8 h at 1 req/s,
  ~250 MB gzipped raw); `odds-history --league ncaab` is another ~6,300 requests (~1.8 h, ~8 MB).

## In use: ESPN public site API (NCAA men's college basketball)
Same API and JSON shape as the NBA under `.../sports/basketball/mens-college-basketball` (core API:
`.../leagues/mens-college-basketball/...`). Code: `EspnBasketball(client, "ncaab")` in
`src/deepsports/sources/espn.py`; our league key is `ncaab` (raw cache `espn/ncaab/...`, calendar
key `deepsports:ncaab:<id>`). Checked 2026-11-03 with fixtures `tests/fixtures/espn_ncaab_*.json`.

| Endpoint | Notes |
|---|---|
| `/teams?limit=1000` | 362 D1 teams (the default page is 50). Abbreviations are unique within D1. Nevada Wolf Pack = **2440** (`NEV`, Mountain West) |
| `/scoreboard?dates=YYYYMMDD&groups=50&limit=1000` | `groups=50` = all of D1 (without it you get a featured subset). 155 games on Sat 2026-02-07; 29-35 per day in opening week |
| `/summary?event=<id>` | Same box-score keys as the NBA; the parsers work unchanged. ~36 KB gzipped for a final game |
| `/teams/<id>/schedule[?season=2026]` | One team's season (Nevada: 34 games in 2025-26 incl. the MWC tournament). Not used by the pipeline yet |
| core `/events/<id>/competitions/<id>/odds` | Open/close lines like the NBA (one book, `Draft Kings`); empty `items` for some games |

What differs from the NBA:
- **Team ids collide across leagues** (NBA 5 = Cleveland, NCAA 5 = UAB; 25 = OKC / California).
  Every team key is `(league, team_id)` (docs/DATA_MODEL.md). **Event ids don't collide**: NBA and
  NCAA fixture ids are disjoint, and the NCAA summary/core API returns 404 for an NBA event id.
- **Two halves** (`linescores` has 2 entries) instead of quarters. We don't store linescores, so
  nothing changes; box-score totals and the player-points-sum check hold (NEV 89-76 UNLV).
- **Non-D1 opponents** appear on D1 scoreboards (10 of 58 sides on 2026-11-03, e.g. Lincoln (MO))
  but not in `/teams`. They're stored as `teams.listed = false` from the scoreboard so those games
  can be shown.
  `listed` follows ESPN's **current** `/teams` list, not each season's membership: Lindenwood (LIN),
  Queens (QUC), Saint Francis PA (SFPA), and Southern Indiana (USI) play full D1 schedules
  (30-35 games in each of 2023-24 → 2025-26) but are missing from `/teams`, so they're stored as
  `listed = false` and their games count as "non-D1" (checked 2026-11-05).
- **Neutral sites are common** (early-season events, conference and NCAA tournaments:
  Stateline, Palm Springs, Las Vegas). ESPN's home/away is nominal there; titles use "vs".
  `venue_cities` only has NBA cities, so `travel_km` is mostly NULL for college.
- **Odds are sparse:** 3 of 29 scoreboard games had pregame odds on opening night; summaries'
  `pickcenter` and the core API carry DraftKings lines for many games. The provider name is
  `Draft Kings` (with a space); `choose_book` prefers it after `DraftKings`.
  Older seasons differ (checked 2026-11-05): 2023-24 and 2024-25 summaries have **no `pickcenter`**,
  so every line comes from the core API (`odds-history --with-opening`), with opening and closing on
  the same games. The book changes by season: 2023-24 is mostly `DraftKings` (5,326 games) plus
  ESPN BET (368), accuscore (65), and a few others; 2024-25 is only `ESPN BET`; 2025-26 is
  `Draft Kings` (4,805) plus `ESPN BET` (944). Moneylines are missing on ~2-5% of closing rows.
- **Conference flags:** `header.competitions[0].conferenceCompetition` is set (true/false, never
  null) in every 2023-24 → 2025-26 summary, and each competitor's `team.groups` carries the
  conference id/slug (missing on only 2-4 competitor sides per season). Neither is stored in the
  warehouse yet.
- **No injury reports:** college summaries have no `injuries` key at all, so injury snapshots yield
  nothing (they're still taken for followed teams in case ESPN adds them).
- **Season shape:** ~124 game days (Nov → early April; `season_dates` uses Nov 1 → Apr 15).
  About **6,000-6,300 games** per season: 362 teams x ~31-34 games / 2, plus ~700-1,000 games against
  non-D1 schools and ~130 postseason games (NCAA, NIT, CBI). Conference tournaments are season type 2.

## In use: Circa odds board screenshots (owner uploads)
Circa (where the owner bets by hand) isn't in The Odds API feed and isn't scraped (its lines also come from
OddsPapi since 2026-11-14, below). The owner uploads
phone screenshots of its board (`POST /api/circa/screenshots` or the iCloud inbox); `deepsports circa
read` has headless Claude (Sonnet, Read only) transcribe them to JSON lines, which are validated and
matched to ESPN game_ids by team names (Circa rotation numbers only pair a game's two sides; they aren't
in any feed we have). No network fetch, no warehouse table: files under
`/Volumes/ExFATStorag/DeepSports/circa/` (contract in docs/API.md, Circa). Known limits: transcription
can misread; a line Claude can't place stays `game_id: null`; prices without a printed price default to
-110 per the prompt.

## In use: OddsPapi (Circa + William Hill lines, since 2026-11-14)
`deepsports books grab` (src/deepsports/books/) pulls Circa's (`circasports`) and Caesars' (`caesars`) pre-match
NBA + NCAAB lines from OddsPapi's v4 REST API (`https://api.oddspapi.io/v4`): one
`odds-by-tournaments?tournamentIds=132,648&bookmaker=<slug>` call per book (132 = NBA, 648 = "NCAA, Regular
Season") plus `markets?sportId=11` (the market-id catalogue, cached, refetched only when an unknown id shows up).
Free tier: 250 requests a month (resets on the 1st), every billable call counts even on a 4xx; the daily grab
is ~2 requests and the 21:00 evening grab (`books grab --early`, William Hill/Caesars only, tomorrow's games, into
`books/williamhill/early/<date>.json`; since 2026-11-14) ~1, so ~3 a day (~90 a month). The key is a query parameter (`apiKey`) read from `~/.config/deepsports/oddspapi-key` (mode
600); error messages mask it, httpx request logging is off, and cached responses never contain it.
`PoliteClient` at 2.5 s between calls (documented cooldowns 0.5-2 s), raw responses under
`/Volumes/ExFATStorag/DeepSports/books/raw/`. Checked 2026-11-14:
- **William Hill:** OddsPapi's `williamhill` is the UK book; there is no Nevada feed. Caesars' feed stands in
  (owner: "just use Caesars I think that's pretty close"); its links point to `sportsbook.caesars.com/us/az/`,
  so it is an out-of-state Caesars line, not William Hill NV's.
- **Circa:** NBA and NCAAB spreads, totals and moneylines, one main line each; Circa posts and pulls lines,
  so only `active` prices are kept. College lines go up on game day (first seen 07:00 Pacific); the night
  before, only NBA is posted. The two NBA games checked matched the owner's app.
- The feed doesn't say which team is home: lines are oriented by matching both team names to an ESPN game
  starting within 6 h; unmatched fixtures are dropped. A spread market's handicap is participant 1's line.
Screenshots stay the fallback and win over the feed where both have a line (moon `--circa auto`).

## In use: GeoNames gazetteer (venue coordinates, elevation, time zone; since 2026-11-22)
`deepsports venues fetch|build|status` (`src/deepsports/sources/geonames.py`, `venue_geo.py`, `venues_cli.py`).
- **What:** the free GeoNames dumps at `https://download.geonames.org/export/dump/`: `cities500.zip` (every
  populated place in the world with >= 500 people, ~14 MB) and `US.zip` (every US feature, ~71 MB; only
  populated places are used, for small college towns and campus CDPs). Each place has WGS84 coordinates, an
  elevation (often empty) and a DEM value (SRTM3/GTOPO30, m) at the point, and an IANA time zone.
- **Access:** keyless, plain HTTPS download, no browser-like headers. Two requests in total through
  `PoliteClient.get_bytes`, saved to `data/raw/geonames/`; re-downloaded only with `venues fetch --refresh`.
  Everything after that is offline. (GeoNames' web services need a username; the dumps don't.)
- **Licence:** CC BY 4.0. Credit "GeoNames (geonames.org)" when venue geography is shared.
- **Matching (2026-11-22):** ESPN gives a venue's city and state (USPS code, province code or country name),
  never coordinates or a zip code. A venue gets the most populous GeoNames place with that name (or an
  alternate name) in that state/country. Reviewed overrides in `geonames.py`: `Maui, HI` → Lahaina (ESPN's
  city for the Lahaina Civic Center), `Morehead, KY` → Morehead State's town (the more populous western-KY
  Morehead is wrong), NBA's state-less `San Juan` → San Juan PR, and venue 2014 (Clune Arena, ESPN city
  Colorado Springs) → the Air Force Academy CDP. 571 of 579 college venues match on name, 5 on an
  alternate name, 3 by override. Arena-level points were checked and dropped: only 68 of 579 arena names
  appear in GeoNames.
- **Precision:** city level. Elevations agree with known arena elevations to within ~150 m (Laramie 2,184,
  Flagstaff 2,104, Air Force 2,069, Boulder 1,624, Denver 1,609, Fort Collins 1,525, Albuquerque 1,511,
  Provo 1,387, Reno 1,373, Salt Lake City 1,299, Lawrence 263). The USGS Elevation Point Query Service
  was not needed (without arena coordinates it would only re-measure the same city points).

## Collected, not in the warehouse yet: cbbdata (Barttorvik T-Rank daily archive, since 2026-11-19)
`deepsports torvik fetch|map|status` (`src/deepsports/sources/cbbdata.py`, `torvik_cli.py`; files only, never
DuckDB). One request per season: `GET https://www.cbbdata.com/api/torvik/ratings/archive?year=<season end
year>&key=<key>` returns Parquet, one row per D1 team per rating day (rank, team, conf, record, barthag,
adj_o, adj_d, adj_tempo, wab, their ranks, projected records, date, year). ~3 MB a season.
- **Key:** free, from cbbdata's sign-up; read from `~/.config/deepsports/cbbdata.key` (mode 600). It is a query
  parameter, so httpx URL logging is off, errors never quote it, and file names don't contain it.
- **Fetching:** `PoliteClient.get_bytes` (≥1 s between requests, retries). Raw files under
  `data/raw/cbbdata/torvik_archive/<year>.parquet`; past seasons are cached forever (an empty one is
  retried), the current season is refetched on every run.
- **Coverage (checked 2026-11-19):** 2015 (2014-15) to 2025 (2024-25), 347-364 teams, 134-232 days a season
  (2025 runs to 2025-06-30). **2026 and 2027 come back empty**, and so does the plain `/torvik/ratings`
  for those years: cbbdata stopped updating after 2024-25 (GitHub `andreweatherman/cbbdata`, last push
  2024-10-31; open issue "No Bart Torvik Data for 2025-26 Season", 2025-11-11). 2025-26 and today need
  another source (barttorvik.com itself, below).
- **Date semantics (checked 2026-11-19 against cached ESPN finals, 2021-22, 2023-24, 2024-25):** a row dated
  D already includes the games of ESPN game day D. For isolated games on D, the record moves on row D in
  ~99.7% of cases (e.g. 2022: 9,632 of 9,662) and tempo moves ~0.18 on row D against ~0.05 on row D+1. So it
  is an end-of-day snapshot. **Leak-free join for a game on day D: the latest row with `as_of_date <= D - 1`.**
- **Team map:** `config/torvik_teams.csv` (Barttorvik name → ESPN `team_id`; `torvik map` appends new names
  and keeps reviewed rows). 379 names: 339 matched automatically on normalized location or short name, 39 by
  hand (`MANUAL_MATCHES`: renames like IPFW/Fort Wayne → Purdue Fort Wayne, Dixie St. → Utah Tech,
  Houston Baptist → Houston Christian, LIU Brooklyn → LIU). Unmatched: Savannah St. (2015-2019, left D1
  before our ESPN cache). Checked against ESPN game dates: 1,082 of 1,084 team-seasons agree on ≥90% of
  record changes (the two at 88% are 2025 Grambling and Lamar).
- **Terms:** none published. The R package's site (`cbbdata.aweatherman.com`) lists an MIT licence for the
  package, a free key, and "updated every 15 minutes during the season"; there is no API terms page, no
  stated rate limit and no attribution rule. The data is Barttorvik's: credit T-Rank (barttorvik.com) when
  results are shared.
- **barttorvik.com directly:** plain clients get HTTP 403 at the CDN, robots.txt included (checked
  2026-11-19), so it needs a browser-like approach the owner hasn't agreed to. The toRvik R package reads
  a GitHub mirror that stops in 2023.

## Planned (paid month): The Odds API historical odds
`deepsports odds-api-history plan|probe|pull|manifest-pull|event-pull|status|live` (`src/deepsports/sources/oddsapi_history.py`,
`oddsapi_cli.py`; files only, never DuckDB; built 2026-11-19, not run at scale). Step 6 of
`docs/research/historical-data-plan.md`: one month of the 100K-credit plan, buy, pull, cancel.
- **Endpoint:** `GET https://api.the-odds-api.com/v4/historical/sports/{basketball_ncaab|basketball_nba}/odds`
  `?regions=..&markets=totals,spreads&oddsFormat=american&date=<ISO8601>` returns the snapshot at or
  before `date` as `{timestamp, previous_timestamp, next_timestamp, data: [events]}` (events shaped
  like the live `/odds` list: `id, commence_time, home_team, away_team, bookmakers[].markets[].outcomes[]`
  with `name, price, point`; market-level `last_update`). Snapshots every 10 min from June 2020, every
  5 min from September 2022.
- **Cost:** 10 credits per market per region per call; an empty `data` costs nothing. `bookmakers=`
  (any region's books) replaces `regions`, and every 10 books bill as one region. `GET /v4/sports` is
  free and carries the usage headers (`x-requests-remaining|used|last`), which `pull` reads first.
- **Access:** paid plans only. On the free key the historical endpoint answers HTTP 401 "Historical odds
  are only available on paid usage plans" (checked 2026-11-19); the live endpoint works (1 credit).
- **Key:** env `ODDS_API_KEY` or `~/.config/deepsports/oddsapi.key` (mode 600). A query parameter, so
  request URLs are never logged and error messages never quote params. (ManualBets keeps its own copy
  as a literal; new code never reads it.)
- **Default plan (2026-11-19):** college 2021-22 → 2025-26 (2020-21 skipped) + NBA 2021-22 → 2025-26,
  21:00 PT the night before and 09:00 PT game-day morning: 3,624 snapshots. Totals+spreads with
  `us,eu` = 144,960 credits (over the 100K plan); with ≤10 `--bookmakers` (e.g. Pinnacle + 9 US books)
  = 72,480. College totals alone: `us` 14,980, `us,eu` 29,960.
- **Fixtures:** `tests/fixtures/oddsapi_live_ncaab_totals_us_20261119.json` (real, trimmed) and
  `oddsapi_historical_ncaab_synthetic.json` (synthetic, the documented historical shape).
- **Per-event history (period markets), added 2026-11-30:** `deepsports odds-api-history event-pull
  --manifest <csv> --max-credits N` (columns `event_id, request_ts[, game_id]`) calls
  `GET /v4/historical/sports/{sport}/events/{id}/odds?markets=totals_h1&bookmakers=..&date=..`, which returns
  `{timestamp, previous_timestamp, next_timestamp, data: event}`. Period markets (`totals_h1`, `spreads_h1`)
  exist only here. Billed 10 x markets returned x regions (10 credits for `totals_h1` at the 10 capture books;
  checked on 2024-25 college: WH, DK, FD, Pinnacle and others quote it). Event ids come free from the cached
  bulk snapshots. Files: `data/raw/oddsapi/historical/events/<sport>/<markets>/<scope>/<event_id>/<stamp>.json.gz`,
  ledger `historical/events/ledger.jsonl`. Fixture `oddsapi_historical_event_ncaab_totals_h1_20250302.json`
  (real, 3 books). First use: the 1H check (`docs/results/2026-11-30-ncaab-1h-*.md`).
- **Snapshots at arbitrary times, added 2026-12-08:** `deepsports odds-api-history manifest-pull
  --manifest <csv> --reserve N --max-credits N` (columns `request_ts, game_day`; others ignored) buys
  league-wide snapshots at the listed request times, e.g. one shortly before each distinct college tip
  time (one call serves every game on it). Same files, ledger, reserve and stop rules as `pull`.
  First use: the December near-tip college totals (`docs/research/2026-12-07-odds-api-credit-plan.md`).
- **Reuse and stop rules (2026-12-08):** `pull` and `manifest-pull` treat a timestamp as saved when its
  file exists in the requested markets folder or in a folder whose markets include them (a `totals`
  request is served by a saved `totals,spreads` file). Paid runs stop with exit 1 when the quota headers
  are missing, a call costs more than planned, or the balance rises between calls (a quota reset).

## The Odds API live capture (owner's key, until about 2026-12-23)
`deepsports odds-api-history live`, run by launchd `com.deepsports.oddsapi-live`
(`tools/oddsapi-live.sh`; owner-approved 2026-11-23). Forward-test lines through the day.
- **Key:** the owner's own paid-month key in `~/.config/deepsports/oddsapi.key` (mode 600; not
  ManualBets' key). About 41.6K credits left on 2026-11-23, valid until about 2026-12-23. A missing,
  expired or exhausted key (HTTP 401/403) is one log line and exit 0.
- **Endpoint:** `GET /v4/sports/{basketball_ncaab|basketball_nba}/odds?bookmakers=..&markets=totals,spreads&oddsFormat=american`
  (bare event list, same event shape as historical; no `commenceTimeFrom/To`, so every upcoming event,
  next-day games included). `GET /v4/sports` first (free) for the remaining-credits header.
- **Books (one billing region):** draftkings, fanduel, betmgm, williamhill_us, betrivers, espnbet,
  bovada, betonlineag, lowvig, pinnacle.
- **Schedule and budget:** 09:00 PT and every 30 min 12:00-21:30 PT = 21 runs × 2 leagues × 2 credits
  = **84 credits/day** (~2,600 for the month). Guards: `--reserve 2000` (a league is skipped when its
  call would leave fewer), `--until 2026-12-24` (Pacific date; nothing runs after it), one file per
  league per 30-min slot (a re-run in the same slot spends nothing).
- **Storage:** `data/raw/oddsapi/live/<sport>/<UTC slot>.json.gz` = `{timestamp, snapshot_ts (both the
  request time), sport,
  markets, scope, credits_last, credits_remaining, data: [events]}`; `live/ledger.jsonl` one line per
  call (`snapshot_ts, slot, sport, events, rows, last, used, remaining`). Contract: DATA_MODEL.md. Used by the
  momentum forward test (pre-registered 2026-11-23), whose model inputs `deepsports momentum-freeze` freezes at
  18:30/19:00/19:30 PT. Files only, no table yet. The 2026-11-19
  key check is in the older layout `live/basketball_ncaab/totals/us/<stamp>.json.gz` (bare list).
- **Parser:** `sources/oddsapi_live.py` (`read_live_file`, `live_rows`, pure): one row per event × book ×
  market × outcome with `side` (over/under, home/away). Not matched to ESPN game ids yet (the et-v2
  matcher, PR #45, wasn't on main when this was built).

## Tried and not used
| Source | Result (2026-11-03) | Decision |
|---|---|---|
| `stats.nba.com` (what `nba_api` uses) | Connection timeout | Not used; it's known to block non-browser and cloud clients |
| `cdn.nba.com` static schedule JSON | HTTP 403 | Not used yet; could be reached with browser automation if needed (allowed since 2026-11-03) |

## Candidates for later
- **Advanced NBA metrics** (pace, ratings): compute ourselves from box scores first. Add a
  licensed source only if needed.
