# Data model

Warehouse: `data/deepsports.duckdb`. The schema is defined in `src/deepsports/store.py`;
keep this doc in sync with it. All ids are ESPN ids stored as strings. All timestamps are `TIMESTAMPTZ` (UTC).

**Leagues:** `league` is `nba` or `ncaab` (NCAA men's D1). ESPN **team ids are only unique within a
league** (NBA 5 = Cleveland, NCAA 5 = UAB), so a team is identified by `(league, team_id)` and every
join to `teams` must match both. ESPN **event ids are unique across leagues**, so `game_id` alone
keys games and everything that hangs off a game.

```mermaid
erDiagram
  teams ||--o{ games : "home / away"
  games ||--o{ team_game_stats : has
  games ||--o{ player_game_stats : has
  games ||--o{ odds_snapshots : has
  games ||--o{ injury_captures : has
  injury_captures ||--o{ injury_reports : lists
  games ||--o{ predictions : has
  games ||--o{ paper_bets : has
  games ||--o{ team_game_context : "view, 2 rows"
  teams { varchar league PK
          varchar team_id PK
          varchar abbreviation
          varchar display_name
          boolean listed }
  games { varchar game_id PK
          varchar league FK
          int season_year
          int season_type
          timestamptz start_time_utc
          varchar state
          varchar home_team_id FK
          varchar away_team_id FK
          int home_score
          int away_score }
  team_game_stats { varchar game_id PK
                    varchar team_id PK
                    varchar league
                    int fga
                    int tov }
  player_game_stats { varchar game_id PK
                      varchar athlete_id PK
                      varchar league
                      varchar team_id
                      int minutes
                      int pts }
  odds_snapshots { varchar game_id PK
                   varchar source PK
                   timestamptz captured_at PK
                   double spread_home
                   double over_under
                   int spread_home_price
                   int over_price
                   varchar home_team_id }
  injury_captures { varchar game_id PK
                    varchar team_id PK
                    timestamptz captured_at PK
                    varchar league
                    boolean captured_before_tip
                    int n_listed }
  injury_reports { varchar game_id PK
                   varchar athlete_id PK
                   timestamptz captured_at PK
                   varchar league
                   varchar team_id
                   varchar status
                   boolean captured_before_tip }
  predictions { varchar game_id PK
                varchar model PK
                varchar model_version PK
                timestamptz created_at
                double p_home_win
                double pred_home_margin
                double pred_total
                varchar features_json }
  paper_bets { varchar rule PK
               varchar game_id PK
               varchar market PK
               varchar rule_version
               varchar side
               double line
               int price
               timestamptz line_captured_at
               timestamptz logged_at }
```

## Tables

### `teams`
PK (`league`, `team_id`). `abbreviation` (e.g. `GS`, `NY`, `SA`, `NEV`: ESPN style, unique within a
league), `display_name`, `location`, `name`, `listed`, `updated_at`.
- `listed = true`: from the league's team list (`/teams`): the 30 NBA franchises, the 362 D1 schools.
- `listed = false`: seen only as an opponent on a college scoreboard (non-D1 schools). Written with
  insert-or-ignore, so a listed row is never downgraded. NBA scoreboards don't add teams, so
  All-Star/exhibition teams stay absent as before.

### `games`
One row per game, updated in place as it goes scheduled → in progress → final.
| Column | Notes |
|---|---|
| `game_id` | PK (unique across leagues) |
| `league` | `nba` / `ncaab` |
| `season_year` | Year the season ends: 2027 = 2026-27 |
| `season_type` | 1 preseason, 2 regular, 3 postseason, 5 play-in |
| `start_time_utc` | Scheduled tip-off |
| `status` / `state` / `completed` | e.g. `STATUS_FINAL` / `post` / true. Postponed games are `post` but not `completed` |
| `home_team_id`, `away_team_id` | → `teams` (`league`, `team_id`) |
| `home_score`, `away_score` | NULL until the game starts |
| `venue`, `venue_city`, `neutral_site`, `attendance`, `broadcasts` | `broadcasts` is a comma-separated list of every TV/stream listing (national and regional). Neutral sites are common in college (ESPN's home/away is nominal there) |
| `venue_id`, `venue_state` | ESPN venue id (→ `venues`; stable across arena renames) and ESPN's address "state": a USPS code in the US, a province code (`PQ`, `ON`) or a country name abroad (`Bahamas`, `Mexico`, `England`). Added 2026-11-22; older rows were backfilled from cached scoreboards by `deepsports venues build`. NULL only for NBA Cup knockout games whose venue ESPN hasn't set |

### `team_game_stats`
PK (`game_id`, `team_id`). `league` (the game's league; join `teams` on `league` + `team_id`), `home_away`, `fgm/fga`, `fg3m/fg3a`, `ftm/fta`, `oreb/dreb/reb`,
`ast`, `stl`, `blk`, `tov` (total including team turnovers), `pf`, `points_off_turnovers`,
`fast_break_points`, `points_in_paint`, `largest_lead`. Points come from `games` scores.

### `player_game_stats`
PK (`game_id`, `athlete_id`). `league`, `team_id`, `athlete_name`, `starter`, `did_not_play`,
`dnp_reason`, `ejected`, `minutes`, `pts`, shooting splits, rebounds, `ast`, `stl`, `blk`,
`tov`, `pf`, `plus_minus`. Stat columns are NULL for DNPs.

### `odds_snapshots`
PK (`game_id`, `source`, `captured_at`).
- `source = 'pregame'`: from the scoreboard, for games not yet started, written by `update`
  (08:00/14:00) and `odds-snapshot` (every 30 min for today + tomorrow, US/Eastern). A new row only
  when the line **or a price** moves (provider, spread, total, moneylines or any of the four
  spread/total prices differ from the game's latest row), so the rows form a line-movement history
  and `captured_at` is when we saw that line (the first row ~ when the line was first visible to us).
- `source = 'opening'`: from the ESPN core API (`odds-history --with-opening`) for final games.
  `captured_at` is the tip time, not when the line was posted (ESPN gives no posting time).
- `source = 'closing'`: from the game summary after it ends (or the core API when the summary has
  no `pickcenter`); one row per game. Core-API rows use the tip time as `captured_at`.
| Column | Notes |
|---|---|
| `provider`, `details` | e.g. `Draft Kings`, `DET -2.5` |
| `spread_home` | Home team's spread, negative = home favored |
| `over_under` | Total |
| `home_moneyline`, `away_moneyline` | American odds |
| `spread_home_price`, `spread_away_price` | American price of each side of the spread (e.g. -111 / -109). Since 2026-11-06 |
| `over_price`, `under_price` | American price of the over / under. Since 2026-11-06 |
| `home_team_id` | The team ESPN called home **when the row was captured** (scoreboard rows: from the same response; summary/core-API rows: the game's home at insert). Never changed after the insert. NULL only on rows from before 2026-11-30 until `deepsports odds-orient` stamps them |

**Orientation (2026-11-30).** ESPN swaps home and away on some neutral-site games after we captured
lines (56 college games in November 2026, a few back and forth). The values `spread_home`, the two
moneylines and the two spread prices always follow the game's **current** `games.home_team_id`, so
readers need nothing extra; totals never change. `Store.upsert_games` flips a game's rows when its
stored home/away come back reversed, and `Store.add_odds` does the same (and swaps the `games` row's
teams and scores) when a scoreboard row is stamped with the stored away team (`odds-snapshot` sees the
swap before `update` does). A pregame row is also stored when only its stamp differs from the latest
row, so the rows date each swap. `home_team_id` therefore answers "which team was home at time T"
(`store.home_teams_at`: the stamp of the latest pregame row at or before T): graders use it to read a
pick's `side` in the orientation it was made in (`ensemble_bets.as_made`, model-picks and ensemble
grading, moon `grade`). Check: `deepsports check`, "pregame odds follow the game's current home/away".
Known gap: ESPN core-API `opening` rows on neutral-site games can carry a spread and moneylines that
name different favorites (81 of 966 college neutral-site openers since 2025-10); not changed here.
Prices are NULL whenever the source omits them; anything that isn't a valid American price
(|x| < 100) is stored as NULL. `opening`/`closing` rows written before 2026-11-06 were filled
offline from the raw cache by `deepsports prices-backfill` (no refetch): each row takes the prices of
the response it was parsed from (core API for opening rows and closing rows stamped with the tip
time, the summary `pickcenter` for other closing rows), and only when that response's provider,
spread, total and moneylines equal the stored row. `pregame` rows from before 2026-11-06 keep NULL
prices (their scoreboard responses were overwritten by later fetches).

### `injury_captures` and `injury_reports`
ESPN's summary `injuries` list is the team's injury report **at fetch time**, not at game time
(see DATA_SOURCES.md). So each fetch is stored as a timestamped snapshot, and only
`captured_before_tip = true` rows are usable as model inputs.
- Both tables carry `league` (the game's league). College summaries have no injury list, so
  college snapshots currently produce no rows.
- `injury_captures`: PK (`game_id`, `team_id`, `captured_at`); one row per team per snapshot,
  written even when the list is empty (`n_listed = 0`), so "no injuries" differs from "not captured".
- `injury_reports`: PK (`game_id`, `athlete_id`, `captured_at`). `team_id`, `athlete_name`,
  `status` (`Out` / `Day-To-Day`), `injury_type` (body part or reason: `Ankle`, `Rest`, `Illness`),
  `detail` (`Sprain`), `side`, `return_date` (ESPN's estimate), `reported_at` (when ESPN last
  updated the status), `captured_at`, `captured_before_tip`.
- Writers: `pipeline.collect_injury_snapshots` (in `update`: pre-tip, from fresh summaries of games in
  the next 2 days) and `deepsports pretip` (NBA games tipping in 5-100 min, every 30 min); both fetch
  through `pipeline.fetch_injury_snapshots`, raw kept at `raw/espn/<league>/summary_pregame/<game>/<UTC timestamp>.json.gz`) and
  `pipeline.backfill_injuries_from_raw` (offline; completed-game summaries are stored with
  `captured_before_tip = false` and `captured_at` = the raw file's mtime). Re-adding a snapshot
  with the same `captured_at` replaces it.

### `predictions`
PK (`game_id`, `model`, `model_version`). `created_at`, `p_home_win`, `pred_home_margin`,
`pred_total`, `features_json` (the inputs used, as JSON). Write with `Store.add_predictions(rows)`
(upsert; a dict `features_json` is serialized, `created_at` defaults to now);
read with `Store.latest_predictions(game_ids, include_early=, exclude_versions=)` (newest per game and
model; the calendar leaves out `*-early` and `config.HIDDEN_MODEL_VERSIONS`).
Model versions in use: `model = 'v1'` with `model_version` `v1.0` / `v1.1` / `v1.1i` (NBA; v1.1i =
v1.1 + pre-tip injury reports, only for games with a captured report, rewritten by `deepsports pretip`
shortly before tip) and `ncaab-v1`
(college v1, `src/deepsports/analysis/ncaab.py`; only D1-vs-D1 games where both teams have >= 5 completed games
this season). `ncaab-v1p` is the college prior model (`src/deepsports/analysis/ncaab_prior.py`, frozen
`models/ncaab_prior/config.json`) on the same gate: graded, never displayed (`HIDDEN_MODEL_VERSIONS`).
`ncaab-v1-early` covers D1 games where each team has >= 1 game (opt-in in the web app; never on the
calendar); since 2026-11-06 09:00 UTC it comes from the prior model (before: college v1).
`ncaab-v1.1alt` (from 2026-11-23) is a watch-only altitude shadow: `ncaab-v1` with venue elevation
and km climbed/dropped in the total model (frozen `models/ncaab_v1_1alt/config.json`), same gate,
hidden (`HIDDEN_MODEL_VERSIONS`); its `features_json` adds `venue_elev_km`, `alt_gain_sum`,
`alt_drop_sum`. Its only reader is the `et-v1-alt` shadow log (files, docs/PIPELINE.md).
`ncaab-v1.1luck` (from the first sync after merge, 2026-11-30 on) is a watch-only shooting-luck shadow:
`ncaab-v1` with `luck_tot` (both teams' last-5-game 3P/FT luck, `analysis/luck_features.py`) in the total
model (frozen `models/ncaab_v1_1luck/config.json`), same gate, hidden; its `features_json` adds `luck_tot`.
Its only reader is the `et-v1-luck` shadow log and `early-totals grade --luck`.
Written daily by `deepsports predict` (docs/PIPELINE.md). **No history:** each run overwrites the
row for a (game, model, version) with a fresh `created_at`, and only games that haven't tipped off
are ever written, so the stored row is the latest pre-tip prediction. A new model version gets its
own rows.

### `paper_bets`
Forward paper-trade log (watch-only, no money; `src/deepsports/analysis/paper.py`, docs/DECISIONS.md
2026-11-04). PK (`rule`, `game_id`, `market`). **Insert-only:** `Store.add_paper_bets(rows)` does
`INSERT OR IGNORE`, so the first logged bet for a key is frozen and never updated (within one
batch the first row wins); it returns the number of new rows. Written by `deepsports paper log`
only for games that haven't started, from a line captured at or before `logged_at`.
| Column | Notes |
|---|---|
| `rule`, `rule_version` | Frozen rule name and definition version (`paper.RULES`) |
| `game_id`, `league` | |
| `market`, `side` | `spread` (home/away), `total` (over/under) or `moneyline` (home/away) |
| `line` | The line bet (spread_home convention for spreads; NULL for moneyline) |
| `price`, `stake` | American odds (-110 for spread/total) and units (1) |
| `model_value` | The rule's signal: `pred_total`, or the combined load minutes |
| `line_source`, `line_provider`, `line_captured_at` | The `odds_snapshots` row used (`pregame`, latest captured at or before logging) |
| `logged_at`, `start_time_utc` | When the bet was logged; the scheduled tip at that time |
| `inputs_json` | What the decision used (prediction version and `created_at`, edge, home/away loads, line details) |

### `venue_cities`
Static, seeded from `src/deepsports/venues.py` on every writer open: `city` (PK, matches
`games.venue_city`), `lat`, `lon`. The 30 home cities plus Inglewood, Austin, Las Vegas,
Mexico City, Paris, Berlin, London.

### `venues`
One row per ESPN venue in `games` (both leagues), rebuilt in place by `deepsports venues build` (offline,
idempotent; source: GeoNames, DATA_SOURCES.md). Geography is the venue **city's** point, not the arena's
(a few km off; elevation within ~150 m for campus arenas above their city, e.g. Utah). One venue override
places Air Force's Clune Arena at the Academy (2,069 m) instead of Colorado Springs (1,832 m).
| Column | Notes |
|---|---|
| `venue_id` | PK, = `games.venue_id` |
| `name`, `city`, `state` | As ESPN lists them on the venue's latest game (`state` as in `games.venue_state`) |
| `country` | ISO 3166-1 alpha-2 (`US`, `BS`, `MX`, `PR`, `VI`, `CA`, `GB`, `IE`, ...) |
| `lat`, `lon` | WGS84 degrees |
| `elevation_m` | GeoNames' elevation for the place, else its DEM (SRTM) value at the point |
| `tz` | IANA time zone (`America/Denver`, `America/Phoenix`, `Pacific/Honolulu`, ...) |
| `geonameid`, `geo_place` | The GeoNames place matched |
| `geo_match` | `name`, `alternate` (an alternate name, e.g. ESPN "New York" = "New York City"), `override` / `venue_override` (reviewed by hand in `sources/geonames.py`), `big_city` (no state given: the most populous city of that name, >= 500k); or why it failed (`no city`, `no state`, `unknown region`, `no match`) with NULL geography |
| `games`, `neutral_games`, `first_game_utc`, `last_game_utc` | Games at the venue in `games` |
| `updated_at` | Build time |

Coverage (2026-11-22): 599 venues, 598 geocoded (the one miss: an NBA "Venetian Arena" with no city);
all 579 college venues and 100% of college games 2021-22 → 2026-27 have coordinates, elevation and time zone.

### `ingest_runs`
One row per collection command: `started_at`, `finished_at`, `command`,
`network_requests`, `games_upserted`, `boxscores_upserted`, `errors`, `notes`.

## Views

### `pregame_injuries`
`injury_reports` rows from the latest pre-tip capture per game and team.

### `team_game_context`
One row per team per game for season types 2, 3, 5, excluding postponed/canceled games and
games involving a team missing from `teams` (NBA All-Star, exhibitions). Windows are per
(`league`, `team_id`, season). Rows are emitted only for **listed** teams: a D1 school's game against
a non-D1 opponent counts toward its rest days, but the non-D1 side gets no row. Every value uses
only the team's **earlier games in the same season**, so it's leak-free for both past and upcoming games.
| Column | Notes |
|---|---|
| `game_id`, `team_id`, `opponent_id`, `is_home`, `start_time_utc`, `season_year`, `season_type` | |
| `league` | Last column; join `teams` on (`league`, `team_id`) |
| `rest_days` | US/Eastern calendar days since the previous game, capped at 7; NULL for the season's first game |
| `back_to_back` | `rest_days = 1` (false for the first game) |
| `games_last_7_days` | Team games on the 7 calendar days before this game's date (this game excluded) |
| `road_trip_length` | Consecutive away games including this one; 0 at home. Uses ESPN's home/away designation, also at neutral sites |
| `travel_km` | Great-circle km from the previous game's venue; NULL for the season's first game or a venue without coordinates. NBA: arena points from `venue_cities` by city (unchanged). College (since 2026-11-22): `venues` by `venue_id` (city points), ~97% filled |

Note: the view also counts the NBA Cup final, so a few team-seasons have 83 regular-season rows.

### `team_home_venues`
Each team's home venue per season: (`league`, `team_id`, `season_year`) → `venue_id`, `home_games`, `share`.
The venue of most of the team's non-neutral home games (postponed/canceled games skipped, ties go to the
venue used last); `share` = its fraction of those games (BYU 2025-26: 0.88). Teams with no home game
(non-D1) have no row. Join `venues` for the home elevation and time zone; with `games` → `venues` this gives
venue elevation, team-home elevation, travel and time zones crossed.

### `prediction_results`
Grading: one row per final game and (`model`, `model_version`), using the latest prediction with
`created_at < start_time_utc`. Never graded: predictions made at or after tip, games that aren't
`completed AND status = 'STATUS_FINAL'` with both scores (postponed, canceled), and games involving
a team not **listed** in that league (All-Star, exhibitions). The query is `store.PREDICTION_RESULTS_SQL`
(usable inline on a read-only connection to an older warehouse without the view).
| Column | Notes |
|---|---|
| `game_id`, `league`, `model`, `model_version`, `created_at`, `start_time_utc`, `home_abbr`, `away_abbr` | |
| `p_home_win`, `pred_home_margin`, `pred_total` | The prediction |
| `home_score`, `away_score`, `actual_home_margin`, `actual_total` | The result |
| `winner_correct` | `(p_home_win >= 0.5) = (home won)` |
| `margin_error`, `total_error` | Absolute errors in points |
| `market_spread_home`, `market_total` | Latest `closing` row, with per-league sanity limits (`store.SANE_LIMITS`, also used by `analysis.market`): NBA spreads with \|x\| > 40 and totals outside 150-320 become NULL; college \|x\| > 60 and totals outside 100-220 |
| `market_p_home` | De-vigged closing moneyline home win probability; NULL if either moneyline is missing |

`deepsports.analysis.record.prediction_record(con, league, days)` summarizes it for `/api/predictions/record`:
always one league and one model version (NBA and college are never mixed).

### `paper_results`
Grading of `paper_bets`: one row per logged bet on a game that is `completed AND status =
'STATUS_FINAL'` with both scores. Never graded: bets with `logged_at >= start_time_utc` (e.g. the
game was moved earlier) or a line captured after logging. The query is
`store.PAPER_RESULTS_SQL`. Columns: every `paper_bets` column, plus `season_year`, `season_type`,
`home_score`, `away_score`, `actual_home_margin`, `actual_total`, `tip_date` (US/Eastern),
`home_abbr`, `away_abbr`, the latest closing row (`close_spread_home`, `close_total` with the same
sanity limits as `prediction_results`, `close_home_ml`, `close_away_ml`), `result`
(`win`/`loss`/`push`; pushes refund), `profit` (units at `price`), and `clv` (points vs the
closing line, positive = the close moved toward the bet; spread/total only, NULL for moneyline).
`deepsports.analysis.paper.paper_report(con)` regrades the rows with `analysis.betting` for the
per-rule record, ROI with a day-clustered bootstrap CI, drawdown and CLV
(`deepsports paper report`).

## Files outside the warehouse

### `reports/early-totals/context.jsonl`
Market context of each logged `et-v1` and `et-v1-alt` bet (`analysis/early_totals_context.py`,
written by `deepsports early-totals context --log|--backfill`; docs/PIPELINE.md). Append-only, one
JSON object per line, key (`rule_version`, `game_id`); the first row per key is frozen. No stakes.
Describe-only: no rule reads it.
| Field | Notes |
|---|---|
| `context_version` | 1 |
| `rule_version`, `game_id`, `game_date`, `side`, `line`, `line_source` | Copied from the bet row |
| `written_at`, `backfilled` | When the row was written; `true` for `--backfill` rows (bets logged before the step existed) |
| `bet_time`, `bet_time_from` | When the bet line was seen: the WH screenshot `book_read_at` (screenshot lines), else the Caesars feed `book_grabbed_at`, else `logged_at` |
| `opener_total`, `opener_provider` | ESPN opener (`odds_snapshots` `opening`, latest row). NULL the night before: the warehouse fetches opening rows only once the game is final |
| `first_pregame_total`, `first_pregame_at` | First `pregame` capture at or before `bet_time` (the opener's stand-in; equal to it in ~90% of games) |
| `dk_total`, `dk_provider`, `dk_captured_at`, `dk_age_min` | Latest `pregame` capture (ESPN scoreboard, DraftKings) at or before `bet_time`, and its age in minutes |
| `feed_total`, `feed_price`, `feed_grabbed_at` | Caesars night-before feed (`books/williamhill/early/`) for the bet's side |
| `wh_shot_total`, `wh_shot_price`, `wh_read_at` | WH night-before screenshot (`williamhill/lines/early/`) for the bet's side |
| `circa_total`, `circa_price`, `circa_read_at` | Circa night-before screenshot (`circa/lines/early/`) for the bet's side; it can be read after `bet_time` |
| `momentum`, `momentum_from` | s × (`dk_total` - opener), s = +1 over / -1 under; > 0 = the market moved toward the pick. Base: `opening` if known, else `first_pregame` |
| `wh_minus_dk`, `wh_better_than_dk` | `line` - `dk_total`; s × (`dk_total` - `line`) (> 0 = the bet line beat DraftKings) |
| `circa_minus_wh`, `circa_better_than_wh` | `circa_total` - `line`; s × (`line` - `circa_total`) (> 0 = Circa's number was better for the pick) |
Totals outside the league's sane range are ignored. The `context` view re-bases `momentum` on the
ESPN opener once the warehouse has it (a fixed pre-bet number, fetched after the game).

### `reports/momentum-forward/frozen/<D>/<HHMM>/`
Model inputs of the momentum forward test frozen at T (`momentum_freeze.py`, `deepsports momentum-freeze`,
run by `tools/oddsapi-live.sh` after the 18:30, 19:00 and 19:30 PT captures; pre-registration
`docs/results/2026-11-23-momentum-forward-preregistration.md`). `D` = the game day (tomorrow, Pacific, when
run), `HHMM` = the local 30-min slot. **Write-once:** a file that exists is never replaced (a re-run in the
same slot skips it); nothing is ever appended or edited. No stakes.
| File | Contents |
|---|---|
| `ds_predictions.json` | `{frozen_at (UTC ISO), game_day, versions: [ncaab-v1, ncaab-v1-early, ncaab-v1.1alt], games: [{game_id, start_time_utc, state, predictions: [{game_id, model_version, pred_total, created_at}]}]}`: every college game (season type 2/3) whose Eastern or Pacific date is D, with its current `predictions` rows (`model='v1'`) for those versions; `predictions` may be empty. Graders keep only rows with `created_at` <= T |
| `manualbets-export.json` | Byte copy of `DeepSports/.sync/manualbets-export.json` at T (the MB total is `ncaab.games[].model.total`) |
| `manualbets-export.meta.json` | `{source, mtime (UTC ISO), size, sha256, created_at (the export's own), copied_at}` |
A missing file means that part failed at T (one line in `oddsapi-live.log`: warehouse busy after one retry, or
no export).

### `reports/momentum-forward/*.jsonl`
Records of the momentum forward test, written by `deepsports momentum-forward grade`
(`analysis/momentum_forward.py`, readings of the spec in its docstring). **Append-only:** the first row per key
wins, re-runs add only new keys; rows are never edited. No stakes (1 notional unit).
| File | Key | Contents |
|---|---|---|
| `nights.jsonl` | `day` | One row per night D once T + 60 min has passed: `t_slot`, `t_ts`, `t_fallback`, `status` (`ok` or why the night is out), `frozen_ds`/`frozen_mb`, `ds_source` (`frozen` \| `warehouse` fallback), `mb_created_at`, `mb_fresh`, `missing_slots` (scheduled captures absent on D-1), `counts` |
| `bets.jsonl` | `day`, `game_id` | One row per base-cell bet at T: `side`, WH `line`/`price` (null = graded at -110), DS (`ds_total`, `ds_version`, `ds_created_at`), `mb_total`, `avg_edge`, opener `o_book`/`o_line`/`o_ts`, `b_at_t`, momentum `m` (null = undefined), H3 `best_book`/`best_line`/`best_price`, `arms` (REF, H1-H5), `segment` |
| `grades.jsonl` | `day`, `game_id` | One row per bet whose game is final: `final_total`, `close` (latest `closing` total in 100-220), `wh0900` (WH at 0@09:00), and `wh` / `best` = {line, price, pnl, win (1/0/null push), be, clv_close, clv_0900} |

### `reports/bet-earlier/*.jsonl`
Records of the bet-earlier test of et-v1 (`analysis/bet_earlier.py`, readings of the spec in its docstring;
pre-registration `docs/results/2026-12-02-bet-earlier-preregistration.md`). **Append-only:** the first row per
key wins, re-runs add only new keys; rows are never edited. No stakes (1 notional unit). Quotes are WH
(`williamhill_us`) `[point, over price, under price]` (a null price is graded at -110).
| File | Key | Contents |
|---|---|---|
| `picks.jsonl` | `game_id` | The write-once T log (`bet-earlier log`, 18:00 slot of `tools/oddsapi-live.sh`): one row per T pick of tomorrow's games: `day`, `away`/`home` (display names), `tip_utc`, `side`, `line_t`, `price_t`, `wh_t`, `avg_edge_t`, DS (`ds_total`, `ds_version`, `ds_created_at`), MB (`mb_total`, `mb_created_at`, `mb_sha256` of the export), `t_ts`, `t_slot` (1800 \| 1730), `t_fallback`, `capture_file`, `logged_at`, `segment` |
| `runs.jsonl` | none | One row per `log` run: `ran_at`, `day`, `status` (ok, MB not fresh at T, waiting for T, no capture, busy, refused), T capture, `mb_created_at`, counts, `new` |
| `nights.jsonl` | `day` | One row per night D once the 21:30 fallback window has passed (`bet-earlier grade`): `t_slot`/`t_fallback`, `l21_slot`/`l21_fallback`, `sources` (frozen 1830/1900/1930, `tlog`), `status` (`ok` or why the night is out), `counts` |
| `bets.jsonl` | `day`, `game_id` | One row per game that qualifies at T (`side_t`) or at 21:00 (`side_21`, same inputs): `wh_t`, `wh_21`, `wh_15`, slots and fallback flags, DS/MB with `created_at` and `ds_source`/`mb_source`, `avg_edge_t`, `segment` |
| `grades.jsonl` | `day`, `game_id` | One row per final game: `final_total`, `close`, `t` / `t21` / `t15` (the T pick at T, 21:00, 15:00) and `p21` (the 21:00 pick at L_21) = {line, price, pnl, win (1/0/null push), be, clv_close}, `g` (line gain), `d` (paired units), `price_gain` |

### `reports/parlay-forward/*.jsonl`
Records of the parlay-leg forward test F1-F4, written by `deepsports parlay-forward grade`
(`analysis/parlay_forward.py`, readings of the spec in its docstring). **Append-only:** the first row per key
wins, re-runs add only new keys; rows are never edited. No stakes (1 notional unit).
| File | Key | Contents |
|---|---|---|
| `legs.jsonl` | `test`, `day`, `game_id` | One row per qualifying leg (D = ESPN date) once it is final or 48 h past tip: `league`, `tip_utc`, `home`/`away`, `market` (total \| spread), `side`, `line_source`, `tags` (F1 `elevation_m`, `elev_hi`, `both_home_hi`; F2 `rest`, `opp_rest` (days between games, B2B = 1), `gap` (min(rest,4) - min(opp,4)); F3 `circa`, `pinnacle`, `slot`, `pin_capture_ts`, `circa_file`, `circa_grabbed_at`; F4 `group` keep \| disagree, `luck`, `luck_defined`), `state` (graded \| no_close \| no_result), `final` {home, away}, `main` = {line, price, pnl, win (1/0/null push), be} at the test's line, `alt` = secondary lines (F1 `opener`, `wh2100`; F2 `opener`) |
| `days.jsonl` | `day` | F3 source coverage per past Circa day file D: `circa_grabbed_at`, `circa_totals`, `slot`, `pin_capture_ts`, `pin_quoted`, `legs`, `status` |

### `data/raw/oddsapi/live/<sport>/<UTC slot>.json.gz`
The Odds API live capture (`deepsports odds-api-history live`; DATA_SOURCES.md). Envelope `{timestamp,
snapshot_ts (both = the request time, UTC), sport, markets, scope, credits_last, credits_remaining, data:
[events as the API returns them, every upcoming event incl. next-day games]}`; one file per league per 30-min
slot, never replaced. `live/ledger.jsonl`: one line per call (`fetched_at`, `snapshot_ts`, `slot`, `sport`,
`markets`, `scope`, `file`, `events`, `rows`, `last`, `used`, `remaining`). Rows: `sources/oddsapi_live.py`.

## Migrations
`Store` compares every existing table's columns and primary key with `TABLES` in store.py. When
they differ (a warehouse written by older code), the first **writer** open rebuilds those tables
(`deepsports migrate` does just this and prints the row counts): in one transaction, each stale
table is copied into a new table with the current definition, the old one dropped, and the copy
renamed; views are recreated. New `league` columns are filled from the row's game (`'nba'` for
all legacy rows); `teams.listed` defaults to true. Row counts are checked per table and any
mismatch rolls everything back. Running it again is a no-op. Read-only opens never migrate, and
`status`, `check`, and `upcoming` work on both the old and new layout.

| Date | Change |
|---|---|
| 2026-11-30 | `odds_snapshots` gains nullable `home_team_id` (capture stamp; rebuild on the next writer open, existing rows NULL until `deepsports odds-orient` stamps them and flips the 632 pregame rows captured before a home/away swap) |
| 2026-11-06 | `odds_snapshots` gains nullable `spread_home_price`, `spread_away_price`, `over_price`, `under_price` (rebuild on the next writer open; existing rows start with NULL prices; `opening`/`closing` history filled by `deepsports prices-backfill`, no schema change) |
| 2026-11-04 | New `paper_bets` table and `paper_results` view (created on the next writer open; no rebuild) |
| 2026-11 | League-scoped team keys: `teams` PK (`team_id`) → (`league`, `team_id`); `teams.listed`; `league` on `team_game_stats`, `player_game_stats`, `injury_captures`, `injury_reports`; `team_game_context` partitions by league and gains a `league` column |

## Example queries
```sql
-- Home team win % and average margin this season
SELECT avg((home_score > away_score)::int) AS home_win_pct,
       avg(home_score - away_score)        AS avg_home_margin
FROM games WHERE league = 'nba' AND season_year = 2027 AND season_type = 2 AND completed;

-- Nevada's results (always join teams on league + team_id)
SELECT g.start_time_utc, h.abbreviation, g.home_score, a.abbreviation, g.away_score
FROM games g
JOIN teams h ON h.league = g.league AND h.team_id = g.home_team_id
JOIN teams a ON a.league = g.league AND a.team_id = g.away_team_id
WHERE g.league = 'ncaab' AND '2440' IN (g.home_team_id, g.away_team_id) AND g.completed;

-- How often the closing-line favorite covered
SELECT avg(((g.home_score - g.away_score) + o.spread_home > 0)::int) AS home_cover_pct
FROM games g JOIN odds_snapshots o USING (game_id)
WHERE o.source = 'closing' AND g.completed;
```
