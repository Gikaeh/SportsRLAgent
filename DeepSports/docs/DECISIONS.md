# Decision log

Append-only. Newest at the bottom. Format: date, decision, why, alternatives.
Find an entry: `grep -n '^### ' docs/DECISIONS.md` (one heading per decision, dated).

### 2026-11-03: Start with the NBA, data collection first
**Why:** The NBA, NHL, and NFL are all in season; the NBA has the most games per team and the best free
data, and every later phase depends on a reliable dataset.

### 2026-11-03: ESPN public site API as the NBA source
**Why:** Responded without a key or any header tricks; covers schedule, scores, box scores, and
pregame + closing odds in two endpoints.
**Alternatives:** `stats.nba.com`/`nba_api` (timed out), `cdn.nba.com` (403). We don't get around
blocks with spoofed browser headers.
**Risk:** It's unofficial and can change. Mitigated by the raw landing zone + fixture tests.

### 2026-11-03: Raw landing zone + DuckDB warehouse
**Why:** Raw gzipped JSON makes parsing reproducible and backfills one-time. DuckDB is a single
file built for analytical queries that works with pandas/polars.
**Trade-off:** One writer at a time, so jobs run one after another.

### 2026-11-03: Python 3.12 + uv; dependencies resolved at least ~2 weeks after release
**Why:** One toolchain; `exclude-newer` in pyproject avoids brand-new releases.
**Note:** TypeScript is reserved for a future UI. Serena is configured for both languages.

### 2026-11-03: Calendar sync is done by the agent, not the Python code
**Why:** Google Calendar access lives in Claude's connector, so no OAuth app or credentials go
in the repo. Python produces `upcoming --json`; the `/sync-game-calendar` skill reconciles
events, matching them by the key `deepsports:nba:<game_id>`.
**Trade-off:** Syncs need a Claude run (interactive or scheduled).

### 2026-11-03: Store pregame odds only when the line moves
**Why:** Keeps a line-movement history without a row per refresh.

### 2026-11-03: Initial followed teams: LAL, LAC, GS, BOS
**Why:** The owner is new to sports and asked Claude to choose: the three Pacific/local teams
plus the most famous (Celtics). About 14 calendar events a week. Change `config/calendar.toml` anytime.

### 2026-11-03: Main session is an orchestrator with specialist subagents
**Why:** The owner wants an agent-driven project. AGENTS.md defines the orchestrator role, four
subagents (data-engineer, data-analyst, calendar-agent, architect), and permission to create
reusable agents, skills, and tools. Imported into CLAUDE.md so every session loads it.

### 2026-11-03: Live scores, a mobile web app, and an Even Realities glasses app are on the roadmap
**Why:** The owner cares most about keeping up with scores and stats while doing other things.
These come before the prediction work; the TypeScript side of the stack goes to the web app.

### 2026-11-03: Historical backfill 2021-22 → present
**Why:** Predictions need several seasons to train on and to backtest walk-forward. Box scores are
consistent back to at least 2016, but 2019-20 (bubble) and 2020-21 (no fans) distort home court,
so we start at 2021-22. Older seasons stay available if a model needs them.

### 2026-11-03: Historical odds from the ESPN core API
**Why:** The summary `pickcenter` is empty for 2023-24 and 2024-25, and the betting market is the benchmark
our predictions must beat. The core API has per-book open/close lines with explicit per-side spreads.
A summary closing line, when present, is kept; the core API only fills gaps (and opening lines).

### 2026-11-03: Live data bypasses the warehouse
**Why:** DuckDB allows one writer and no readers from other processes while it writes. The API serves
live scoreboards and box scores straight from ESPN (in-memory TTL 30s while games are live, 5 min
otherwise) and only reads DuckDB for standings and team pages, returning 503 `warehouse_busy`
during jobs. A shared service layer can come later if this gets limiting.
**Alternatives:** a SQLite live table (adds a second store), or a long-lived API process that
also runs the jobs (couples the server to collection).

### 2026-11-03: Web app = FastAPI + Vite/React/TS PWA on this Mac, port 8787
**Why:** The owner chose local hosting. One process serves the API and the built app, reachable
from the phone at `http://<mac-lan-ip>:8787`.

### 2026-11-03: Data lives on the external drive
**Why:** The owner's request; the internal disk has ~14 GB free. `data/` is a symlink to
`/Volumes/ExFATStorag/DeepSports/data`. DuckDB and its cross-process locking were tested on that exFAT
volume before the move. Commands fail clearly if the drive isn't mounted.

### 2026-11-03: Automation through local launchd agents
**Why:** The warehouse lives on this Mac's external drive and the owner hosts the app locally, so a
cloud routine couldn't reach the data. One agent keeps the server up; another runs update + a headless
Claude calendar sync twice a day, limited to the tools it needs. The owner installs them
(`tools/launchd/install.sh`); agent sessions aren't allowed to create login items.

### 2026-11-03: Men's college basketball next, starting with the Nevada Wolf Pack
**Why:** The owner wants college games; ESPN serves them in the same shape as the NBA. Starting with one
followed team (Nevada, ESPN 2440) keeps calendar and app scope small, but ratings need all D1 games for
opponent strength. Team ids collide across leagues, so keys become league-aware first.

### 2026-11-03: Historical ESPN injury lists are not used as model inputs
**Why:** The data-engineer showed that the summary `injuries` array is the team's injury report at *fetch*
time (a 2021 game fetched in 2026 lists a player who was in college in 2021; 100% of pre-2026 entries
are dated after tip-off). Using them would leak the future. Only pre-tip snapshots
(`captured_before_tip = true`) feed models, so injury features start accumulating from now on.

### 2026-11-03: Model v1 has no market inputs and fixed settings
**Why:** The closing line is the benchmark. Feeding odds in would hide whether the model adds anything.
Model settings (C=1, alpha=10) are fixed in advance rather than tuned on the backtest, to avoid an
optimistic result.

### 2026-11-03: Skip news/social sentiment for now
**Why:** research/fundamental-data-sources.md finds no rigorous evidence that sentiment beats the NBA
closing line, which prices injury news before tip-off. Priority goes to rest/travel, availability-adjusted
team strength, and point-in-time injury reports.

### 2026-11-03: Model v1 baseline result
**Result:** On 4,069 out-of-sample games (2023-24 → now), v1 beats Elo and home-always on every target but
does not beat the closing line (win-prob Brier 0.211 vs market 0.199; margin MAE 11.2 vs 10.8; total MAE
15.1 vs 14.3; ATS 48–50%). That's expected for public box-score data, and it confirms the backtest isn't leaking.
**Next:** availability-adjusted team strength (who's actually playing) and pre-tip injury snapshots are
the most promising ways to close the gap.

### 2026-11-03: SportsRLAgent review: keep our own summary only
**Why:** A DeepSeek research pass over a friend's private betting project produced detailed notes
that quote that project. We keep a summary in our own words (`docs/research/sportsrlagent-review.md`)
and the roadmap items; the raw notes in `collab/` stay local and git-ignored. Headline: their 397 logged
bets showed no significant edge, and fixing their leakage worsened spread MAE by ~2 points, which matches
our own "doesn't beat the closing line" result.

### 2026-11-03: Permission to use the friend's SportsRLAgent data and methods
**Why:** The owner of the friend's project granted full permission. We read their already-collected data
locally (read-only) and record provenance on anything imported. We won't run their collectors: the odds
key is theirs, and their stats/injury scrapers rely on blocked or spoofed access.

### 2026-11-03: Lift the no-spoofing / no-workaround rule (owner)
**Why:** The owner wants the option to use browser automation (Playwright/Selenium) or browser-like
headers when a source blocks plain clients, for example stats.nba.com or cdn.nba.com. Not used yet. When it's
needed: propose it to the owner, keep rate limits, and document the method per source. Supersedes the
"no header tricks" notes in the earlier entries above.

### 2026-11-04: Show model v1.1 in the apps; keep v1.0 running alongside
**Why:** v1.1 adds player-availability features (top-3/6 by pre-game minutes who missed recent games,
missing-minutes share). Backtest: a small, statistically real margin gain (MAE −0.03, paired CI excludes 0),
and a Brier change within noise; still behind the closing line, so it's presented as context, not an edge.
Both versions are predicted daily and graded, so live records can confirm or reject the gain. Top-6
plus-minus duplicated team form (r≈0.96) and added nothing in the ablation.

### 2026-11-04: Modeling methods: ensemble yes (with a locked holdout); RL and genetic search no
**Why:** The gap to the market is information, not algorithm (v1→v1.1 Brier −0.0004 vs a 0.011 gap to the
close). Ensembles give small, reliable gains. RL learns a bet policy from very noisy, scarce rewards, and with no
edge it overfits or learns "don't bet". Genetic/mutation search over a single backtest finds chance winners.
Any search is validated once on a holdout it never saw.

### 2026-11-04: $100 simulation result: no betting use; opening-line totals worth watching
**Result:** At the closing line every v1 strategy busts (mostly the −110 cut). At the opening line, totals grew
$100→$172 (53.4%, CI 51.1–55.6%), but openings lack posting timestamps, so the model may have had later information.
It's a hypothesis to test live (predictions logged before the opening line exists), not an edge. Kelly is off.

### 2026-11-04: Scheduled sync: the script touches the warehouse, headless Claude only touches the calendar
**Why:** Both 2026-11-04 scheduled runs left the calendar unchanged. The script's own update/predict steps
succeeded, but the skill's `deepsports update`/`upcoming` calls hung (or hit EINTR) inside headless
Claude's Bash sandbox, which can't reach `/Volumes/ExFATStorag`. Now the script exports the upcoming games
to `.sync/` (git-ignored) and invokes `/sync-game-calendar prefetched .sync`. This also stops the
double update per run. Verified by hand at 14:32: 14 events updated, 1 unchanged.

### 2026-11-04: Ensemble v2 locked holdout = all of 2025-26 (season 2026), declared before fitting
**Holdout:** every completed NBA game of season_year 2026 (2025-26): regular season, NBA Cup, play-in
and playoffs (season types 2, 3, 5; ~1,326 games), scored **once**, after every choice below is frozen.
**Validation (all tuning, model choice, blend weights):** walk-forward monthly folds on 2023-24 and
2024-25 (seasons 2024, 2025); 2021-22 stays the Elo burn-in, 2022-23 is training only. 2026-27 games are
not used at all (too few, and not complete). Holdout predictions are still walk-forward (each month's
base models train only on games before that month, including earlier 2025-26 games), but with the
hyperparameters and blend weights frozen from validation.
**Why this season:** it's the most recent complete season (the "rest of 2026-27" idea in the roadmap
means waiting until mid-2027). **Known contamination:** v1.0/v1.1 feature lists were fixed before
their backtests, but their reports (which we've read) included 2026; the trees, the blend method and
its weights have never been fit or scored on 2026. Closing lines are the benchmark only, not inputs.
**Ship rule (declared with the holdout):** ship ensemble v2 over v1.1 only if, on the holdout, it is better on
log loss *or* margin MAE with a 95% day-clustered bootstrap CI that excludes 0, and not worse (CI-wise) on
the other. Beating the closing line is not expected and not required.

### 2026-11-04: Ensemble v2 result: don't ship; keep v1.1
**Result (holdout scored once):** ensemble − v1.1 log loss +0.0006 (CI −0.0017 to +0.0029), margin MAE −0.007
(CI −0.046 to +0.032): fails the ship rule. Boosted trees (sklearn HistGradientBoosting, no new dependency) are
worse than the linear models on their own and got ~0 weight on win probability. Still behind the close by
0.024 log loss / 0.36 margin points. The tree grid was searched in two rounds, both on validation only.
Frozen config: `models/ensemble_v2/config.json`; the holdout marker next to it blocks re-scoring.

### 2026-11-04: College (NCAAB) v1 locked holdout = 2025-26 games from Feb 1 on, declared before fitting
**Holdout:** every completed men's D1 game of season_year 2026 (2025-26) that tips off on or after
2026-02-01 00:00 US/Eastern (05:00 UTC) with **both teams D1** (`teams.listed`): the rest of the regular
season, conference tournaments and the postseason (season types 2 and 3; ~2,000 games). Scored **once**,
after every choice below is frozen in `models/ncaab_v1/config.json`; a marker file blocks a second run.
**Validation (all tuning and model choice):** weekly walk-forward folds testing 2025-12-01 → 2026-01-31
(each week's model trains only on games that tipped off before that week); November is training/burn-in
only. Tuned there: Elo K and home edge, the ridge (Massey-style) rating's shrinkage, whether to drop
early-season rows from training, and team-only vs team + player features. 2026-27 games aren't used.
Holdout predictions are walk-forward too (weekly refits on all earlier games, frozen settings).
**Non-D1 opponents:** their games feed history (Elo, ratings, form) with every non-D1 school pooled as one
"non-D1" team (each plays only 1–3 D1 games, too few to rate alone); they are never scored or trained on.
**Declared breakdowns (no others):** closing |spread| ≤ 5 / 5–12 / > 12; conference vs non-conference
regular season vs postseason (season type 3); neutral site vs not. Flat-bet check at −110: against the
closing spread and total at edge thresholds 0 and 3 points (spread) / 0 and 4 (total), labeled a backtest.
**Ship rule (as context in the apps, like NBA v1.1):** ship if, on the holdout, the college model beats Elo
on log loss **and** margin MAE with 95% day-clustered bootstrap CIs excluding 0, and its ECE ≤ 0.05.
Claim a betting edge only if the model − closing line CI excludes 0 in the model's favor (log loss or
margin/total MAE) **and** a declared flat-bet lower 95% bound is above 52.4%. Closing lines are the
benchmark only, never a feature; historical injury lists aren't used (they leak).
**Also reported, outside the ship rule:** a closing-line + model blend (one weight per target, fit on the
validation weeks, frozen) to test whether the model adds anything beyond the close.

### 2026-11-04: College (NCAAB) v1 result: ship as context (not wired yet); no betting edge
**Result (holdout scored once, 1,949 games):** college v1 − Elo log loss −0.0081 (CI −0.0158 to −0.0010), margin
MAE −0.65 (CI −0.86 to −0.46), ECE 0.024: passes the ship rule. College v1 − closing line: log loss +0.013
(CI +0.007 to +0.020), margin +0.14 (+0.06 to +0.24), total +0.28 (+0.15 to +0.42); flat bets 50.7% ATS, 49.5%
totals: no edge. The validation-fit model + close blend gave the model weight 0 on win and margin.
Settings tuned on Dec–Jan only, in two rounds (round 1's best Elo K / home edge / ridge λ sat on the grid edges;
round 2 widened them and the same values won, now interior). Frozen: `models/ncaab_v1/config.json` + marker.
Wiring into `deepsports predict` needs scheduled-game ratings, a cross-season prior and a league-aware
total filter in `PREDICTION_RESULTS_SQL` (the NBA 150–320 filter would NULL college totals).

### 2026-11-04: College v1 in daily use: predict only D1-vs-D1 games with >= 5 games per team this season
`deepsports predict --league ncaab` (model `v1`, version `ncaab-v1`) trains college v1 with the frozen
`models/ncaab_v1/config.json` on every completed D1-vs-D1 game (all seasons; rows with >= `min_games`
rated games per target, as in validation) and predicts the scheduled games in the next 14 days. **Gate:** a
game gets a prediction only when both teams are D1 and each has **>= 5 completed games this season**
(`ncaab.MIN_GAMES_TO_PREDICT`). **Why:** the model was validated on one season where every team started
level; cross-season carry-over (Elo x0.75, a ridge prior from last season) is untested, so ratings restart
each season (Elo `carry_over = 0`, the pooled non-D1 team back to 1200; ridge ratings per season) exactly
as validated, and rows with < 5 games are outside what the model trained on. Cost: no college predictions
until about late November. Revisit when a cross-season prior can be validated on early 2026-27 games.
The validation-fit market blend is not applied (no closing line before tip): the stored numbers are the
model's own. Grading and `/api/predictions/record` are per league (one league and one version per call;
default version per league: `v1.1` NBA, `ncaab-v1` college), so college games never mix into the NBA
record. Closing-line limits in `prediction_results` are per league (`store.SANE_LIMITS`, shared with
`analysis.market`), so college totals of ~120-195 are no longer blanked.

### 2026-11-04: Early-season college predictions as an opt-in (`ncaab-v1-early`)
**Why:** The owner wants college predictions before both teams have 5 games. The 5-game gate stays for
`ncaab-v1` (the validated setting, its record and the calendar). The same frozen model also writes `ncaab-v1-early`
for D1 games where each team has at least 1 game. It's a separate version so it never mixes into the `ncaab-v1`
record. The API marks it `early: true`; the web app hides it behind an "Early-season predictions" switch (off by
default), the glasses never show it, and `upcoming` (the calendar) ignores `*-early`. These predictions aren't
validated (the holdout started in February), so they're labeled "Early prediction" with a "expect bigger misses" note.

### 2026-11-04: Edge hunt verdict: no betting edge; forward paper test instead
**Why:** A DeepSeek session ran a pre-registered search (`collab/deepseek/EDGE_REPORT.md`, local). It covered 11
strategy families (~350 variants) and 9 feature groups, using one shared grader. It checked each family against a
placebo of 1,000 random side-flips, and allowed at most 6 holdout tests (Holm–Bonferroni). No strategy survived.
The only one to pass the dev gate (college streak-fade S7, a control) went 50.7% on its holdout. Claude
re-computed that result and NBA rest-mismatch independently from the warehouse copy and got the same answer
(50.5% / 56.8%). Two lessons: the family-level placebo rejected every attractive dev result, so it is mandatory
for any future strategy search; and dev ROI near +8% on ~500 bets is not evidence. Availability, opponent-3P% luck
and games-remaining predict the closing residual but don't shrink the model's gap to the close, so the models stay
unchanged. Next: log the top 3 candidates as frozen, watch-only paper bets during 2026-27, and backfill
2023-24/2024-25 college data (the college dev window was one season's Nov–Jan).

### 2026-11-04: Port the edge study's reusable code into `src/`
**What:** `collab/deepseek/lab/harness.py` + `audit.py` + `context.py` → `analysis/betting/` (`grading`,
`audit`, `loaders`); `pbp.py` → `parse_pbp.py` (pure, tested on one trimmed real summary per league in
`tests/fixtures/espn_{nba,ncaab}_summary_pbp_*.json.gz`; no warehouse table yet); `v11_rerun/` →
`analysis/feature_test.py` (generic NBA/college feature-injection walk-forward; the bit-exact
baseline-reproduction check is a test on synthetic NBA and college rows); B3's load feature →
`analysis/fatigue.py` (reproduces B3's dev values exactly: 0 mismatches over 4,922 NBA games). Tests ported
with them. **Why:** one tested grader for any future simulation or paper record, instead of re-deriving it.
**Changes in the port:** odds conversions come from `analysis/metrics.py` (no copies); the loaders take any
connection (no hard-coded lab path) and `read_raw_summary` defaults to `config.RAW_DIR`; the audit now also
drops moneyline bets on flagged games (the lab version flagged ML moves under `ml` but compared them with
the bet market `moneyline`, so it never dropped one). **Dropped (one-off study scaffolding):** the
family-specific strategy code (a1–a10, b1–b9), `overlap_matrix.py`, `smoke_harness.py`, the v11_rerun
`run_*.py` scripts and their B4/B5/B8/B9 CSV readers, `games_played_delta`, and the lab-DB-only loaders
(`load_predictions`, `load_teams`, `load_team_game_context`). **Not changed:** `simulate.py` keeps its own
engine: it sizes stakes from the start-of-day bankroll across thousands of vectorized runs, which the flat
grader doesn't model, so swapping it in isn't low-risk.

### 2026-11-04: Forward paper-trade log with three frozen rules (watch-only)
**What:** `paper_bets` (insert-only; PK rule, game, market) + `paper_results` view; `deepsports paper log`
(in the scheduled sync right after the predict steps, non-fatal) and `deepsports paper report [--json]`.
Review date: end of the 2026-27 regular season. None of these is an edge claim; no real money.
**Shared rules (frozen):** regular-season games only (`season_type = 2`, as in the dev studies); only games
that haven't started (state `pre`, tip after now) whose US/Eastern game day is today; the line is the latest
`pregame` odds snapshot captured at or before logging (total within `SANE_LIMITS`); flat 1 unit at -110;
the first log of a (rule, game, market) is frozen, later lines or predictions never change it. Logging on
game day (not days ahead) keeps the model inputs as complete as in the walk-forward dev runs; the 08:00 run
sees the morning line, the closest live proxy to the dev "opening" line (opening rows have no posting time).
CLV is graded against the closing line.
- **`ncaab-total-t7` v1:** `predictions.model = 'v1'`, `model_version = 'ncaab-v1'` exactly (the gated
  version; `ncaab-v1-early` is never used). edge = `pred_total - line`; over if edge >= 7, under if edge <= -7.
  Dev (edge study A1, college 2025-26 before Feb 1, vs the opening total): 223 bets, 57.0%, ROI +8.7%,
  CI -3.6%..+19.1%; failed the family placebo. Live note: no college predictions exist until both teams
  have 5 games (about late November), so the rule logs nothing before then.
- **`nba-total-t4` v1:** `model_version = 'v1.1'`; same rule with 4 points. Dev (A1, NBA 2023-24 + 2024-25,
  vs the opening total): 1,087 bets, 53.2%, ROI +1.5%, mean CLV +1.42; holdout-contaminated by construction
  (the sim-v1 hypothesis), so paper only.
- **`nba-load-under` v1:** for each team, the B3 `min3n` load: minutes by its top-8 (season-to-date minutes
  in earlier regular-season games of the season, ties by athlete_id) in its games tipping in
  [tip - 72 h, tip - 27 h) (the "3-day load excluding the last 24 h": 24 h + 3 h game length). Bet the
  under when home + away load >= **470** minutes. A game is skipped when either team has no top-8 yet
  (season opener) or a finished game in [tip - 72 h, tip) without player box scores. **How 470 was picked
  (exploratory, say so):** the rule "dev mean + 1 SD of the combined load, rounded to 5" was chosen before
  looking at ROI by threshold, but it was computed in the same pass as the grid on the same B3 dev data (NBA
  2021-22 → 2024-25 regular season, n = 4,859: mean 318.3, SD 153.8 → 472.2 → 470). There is no holdout and
  B3's signal was itself exploratory (not pre-registered; slope -0.64 pts/SD vs the closing total, p = 0.012).
  In-sample vs the closing total at 470: 514 bets, 275-234-5, 54.0%, ROI +3.1%, CI -6.0%..+11.8%; by season
  +5.5% / -2.2% / +6.9% / +2.3%. The grid for reference: mean + 0.5 SD 51.7% (-1.3%), + 1.5 SD 55.1%
  (+5.2%, n 326), + 2 SD 55.3% (+5.5%, n 133). Expect this to regress.

### 2026-11-06: College cross-season prior: design, tuning set and locked holdout, declared before fitting
**Question:** does a prior from last season make college v1 trustworthy before both teams have 5 games?
**Candidates (one combined "prior model"; a component tuned to "off" just drops out):**
- **Elo carry-over:** at a team's first game of a new season r = c·r + (1 − c)·start (1500; 1200 for the
  pooled non-D1 team). Grid c ∈ {0, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9} × K ∈ {30, 40, 60}; home edge stays 60
  (v1). Chosen by raw Elo log loss on the tuning games.
- **Ridge (Massey) prior:** each team's offense/defense is shrunk toward ρ × its final rating from last
  season (last season's completed games, v1's λ = 1, no chaining) with weight λp games, instead of toward 0
  with weight 1. Teams with no rating last season keep v1's λ = 1 toward 0. League mean and home edge are
  centered on last season's values with negligible weight (they matter only before the first game).
  The prior's share is λp / (λp + n), so it decays with games played. Grid ρ ∈ {0.4, 0.55, 0.7, 0.85, 1.0} ×
  λp ∈ {2, 4, 8, 16, 32}, chosen by raw rating margin MAE (v1's rule).
- **Conference regression:** skipped (`team.groups` isn't stored).
- **Model:** v1's frozen linear models and per-target feature sets (`models/ncaab_v1/config.json`), fed the
  prior Elo and ratings. Training filter, per target, by the v1 metric: (i) v1's rt_n ≥ 5, or (ii) rt_n ≥ 5
  in the first season (2023-24, no prior exists) and every row of a season that has a prior.
**Arms:** (a) **no prior** = today's live behavior (Elo K 60 / home 60 / carry 0, per-season ridge λ = 1,
trained on all earlier D1 rows of every season with rt_n ≥ 5); (b) Elo: v1's no-prior Elo and the tuned
carry-over Elo (the gate compares with the carry-over Elo, the stronger one); (c) the closing line.
**Tuning set:** 2024-25 D1-vs-D1 games tipping off 2024-11-01 05:00 UTC → 2025-02-01 05:00 UTC, weekly
walk-forward (each week trains on every earlier D1 row, 2023-24 included); prior from 2023-24. Rows at or
after 2025-02-01 05:00 UTC are dropped before anything is fit.
**Locked holdout (scored once, marker `models/ncaab_prior/config.holdout-scored`):** 2025-26 D1-vs-D1 games
2025-11-01 05:00 UTC → 2026-02-01 05:00 UTC, prior from 2024-25, weekly walk-forward with frozen settings;
rows at or after 2026-02-01 05:00 UTC (v1's holdout, 2026-27) are dropped before anything. **Contamination:**
Dec–Jan 2025-26 was v1's validation window for K, home edge, λ and the feature/filter choices that both arms
share, and the edge hunt's college dev window; it is clean for the prior question only.
**Data caveat:** 2023-24 player boxes have ~360 team-games with a dropped line; they enter only as training
rows (player features of margin/total), identically in both arms, and are never scored or summed into team stats.
**Report:** buckets by rt_n (the lower of the two teams' completed games this season, any opponent): 0, 1–2,
3–4, 5–9, 10+, and overall; games with a closing moneyline, spread and total. Log loss, Brier, margin MAE,
total MAE, ECE (10 equal-width bins). Paired 95% day-clustered bootstrap CIs (2,000 resamples): prior − no
prior, prior − carry-over Elo, prior − close. Flat bets at −110 vs the close (spread t 0/3, total t 0/4), both
arms, labeled a backtest.
**Ship rule:** the prior ships if, over the holdout, prior − no prior has CIs entirely below 0 on log loss
**and** margin MAE, and in the 10+ bucket neither CI is entirely above 0. **Gate proposal:** a bucket
qualifies if the prior model's ECE ≤ 0.05 and its log loss and margin MAE point estimates beat the carry-over
Elo; the proposed gate is the lowest bucket floor (0, 1, 3, 5, 10) from which every bucket qualifies. Only
a recommendation: the live gate and `deepsports predict` are not changed by this study.

### 2026-11-06: Store spread/total prices; a price-only move is a line move; 30-min pregame captures
**Why:** Betting results at -110 assumed flat juice, and the opening-line simulation lacked posting
times. ESPN already sends spread and total prices on every odds path (scoreboard `pointSpread`/`total`,
summary `pickcenter` flat `spreadOdds`/`overOdds`, core API `<open|close>.spread/over/under`), so
`odds_snapshots` gains nullable `spread_home_price`, `spread_away_price`, `over_price`, `under_price`.
**Decision:** a pregame row is written when the line **or any price** changes: juice moving from -110
to -120 at the same number is real market movement and changes a bet's value. Cost: more rows (bounded
by the 30-min cadence). The first snapshot after the migration writes one extra row per upcoming game
(old rows have NULL prices).
**Captures:** `deepsports odds-snapshot` (launchd `com.deepsports.odds`, every 30 min at :15/:45) fetches
today's and tomorrow's scoreboards (NBA + college) and writes only pregame odds. It yields to every
other job (skips with exit 0 if the writer lock is held) and holds the lock only for the write, so the
08:00/14:00 sync's 15 s lock wait covers any overlap. The first pregame row per game now bounds when a
line became visible (within ~30 min for lines posted inside the 2-day window).
**Not done:** no history refetch; old rows keep NULL prices. Cached summaries and core-API responses
do hold closing/opening prices, so an offline price backfill is possible later (match on game_id +
source, keep `captured_at`). Paper-trade rules are unchanged (they read the latest pregame row at or
before logging).

### 2026-11-06: College cross-season prior result: ships by the rule; gate stays at 5
**Result (holdout 2025-26 Nov 1 → Jan 31, 3,417 D1-vs-D1 games with full lines, scored once):** prior − no prior
log loss −0.022 (CI −0.037 to −0.009), margin MAE −0.49 (CI −0.77 to −0.27), total MAE −0.13 (CI −0.23 to −0.04);
10+ bucket not worse (log loss −0.007, CI −0.013 to +0.001; margin −0.14, CI −0.24 to −0.03): **passes the ship
rule.** Biggest gains below the gate: 1–2 games log loss −0.10, margin −1.9. Still behind the close (log loss
+0.026, margin +0.45, total +0.43, CIs exclude 0); flat bets 50.5–51.1%, no edge. **Gate:** buckets 0 (ECE
0.058) and 3–4 (ECE 0.056) miss the declared ECE ≤ 0.05 bar, so the mechanical proposal is **5, unchanged**.
Outside the rule: at ~300 games a perfectly calibrated model's median ECE is ~0.050 and the close scores 0.057
in 3–4, so the bar is underpowered for small buckets. A re-test on 2026-27 with a pooled rt_n 1–4 rule is
suggested, declared in advance. **Frozen:** Elo K 60, home 60, carry-over 0.75; ridge prior ρ 1.0, λp 8; training
filter `prior_rows` for all targets (`models/ncaab_prior/config.json` + marker). Tuning took two rounds: round 1's
K grid (30–60) had its best on the edge, round 2 added K 80/100 on tuning data only and K 60 stayed best. ρ = 1.0 is
the grid's top by design. **Not changed:** the live gate, `ncaab-v1`, `ncaab-v1-early` and `deepsports predict`.
Adopting the prior is an orchestrator/owner step: use a new version label, and optionally point the opt-in early
predictions at it. Details: docs/results/2026-11-06-ncaab-prior.md.

### 2026-11-06: College prior model live as `ncaab-v1p`; `ncaab-v1-early` switched to it
**Why:** The prior passed its ship rule (entry above) and the owner approved shipping it. **What:** the frozen
`models/ncaab_prior/config.json` (Elo K 60 / home 60 / carry 0.75, ridge prior ρ 1.0 λp 8, `prior_rows`) is
trained on every completed D1-vs-D1 game of every season, priors carried across seasons exactly as in the
study's walk-forward (`ncaab_prior.live_rows` reproduces the saved holdout predictions to 0 difference on
781 games checked). One fit per run serves two versions: **`ncaab-v1p`** (both teams D1 with >= 5 games,
v1's gate), written beside `ncaab-v1` with its own graded record and never displayed (cards, glasses and the
calendar skip `config.HIDDEN_MODEL_VERSIONS`), and **`ncaab-v1-early`** (same label, same scope: D1 games where
each team has >= 1 game, no upper bound; 0-game games were never included). **Switch time: 2026-11-06 09:00:13
UTC.** Early predictions created before it came from college v1 (no prior); split the early record on
`created_at` there. `ncaab-v1` stays the display and paper-trade version (paper.py untouched); the gate stays 5.

### 2026-11-06: Known college points gaps by team-game; closing moneyline gap is upstream
**Why:** `deepsports check` exited 1 on 7 college team-games whose ESPN raw box is > 2 pts off the score
(verified upstream 2026-11-05). They are now warnings via an explicit `(game_id, team_id)` list
(`quality.KNOWN_POINTS_MISMATCH`), so any new mismatch, including the other team of a listed game, still fails.
The analyst's missing closing moneylines (2025-26 Nov–Jan D1: 233 games without one) are upstream: DraftKings
shows `OFF`, mostly on 20+ point spreads. Not filled from another book: mixing books inside one closing row
would change the benchmark. 61 of those games have an ESPN BET close in the cache if the owner wants that
(ROADMAP, optional). Numbers per field in DATA_SOURCES.md.

### 2026-11-06: Calibration check for displayed win probabilities: calibrated enough; rule-passing fixes built, not wired
**Protocol (declared in docs/results/2026-11-06-calibration.md before tuning or holdout):** walk-forward OOS
predictions of NBA v1.1 (monthly folds) and ncaab-v1 (weekly, live training path, displayed gate rt_n >= 5).
Three candidates: Platt and temperature scaling (refit monthly on every earlier OOS prediction), and stronger
L2 on the logistic win model (C ∈ {0.3, 0.1, 0.03, 0.01}). The best candidate on tuning log loss (NBA 2024-25; college
2024-11 → 2026-01) was frozen: NBA L2 C 0.03, college L2 C 0.1. Holdouts as before: NBA all of 2025-26, college Feb–Apr 2026, each scored once
(`models/calibration/*.holdout-scored`). Ship rule: log loss CI < 0, or ECE lower and log loss CI upper end ≤ +0.001.
**Result:** NBA L2 log loss −0.0014 (CI −0.0028 to +0.0001), ECE 0.0315 → 0.0311. College −0.0001 (CI −0.0002 to
+0.0000), ECE 0.0338 → 0.0320. **Both pass via the ECE branch.** Both ECE changes are far inside their noise: a perfectly
calibrated model's median ECE is 0.028 / 0.023 at these sizes. Platt and temperature corrections were ≈ identity. The moneyline
pick gap (model 48.6% / close 41.3% / actual 41.0%) is the winner's curse. A perfectly calibrated simulated model with no
information beyond the close shows 49.0 / 41.9 / 42.1, and the encompassing weight on the model next to the close is 0.02 ± 0.16.
**What was built:** `v1.1c` (`model.VERSION_WIN_C`; `resolve_version` now maps any registered name) and `ncaab-v1c`
(`ncaab.predict_upcoming_calibrated`; deliberately not in `ncaab.VERSIONS`, so `--model-version all` and the sync
are unchanged). **Not changed:** `deepsports predict` defaults, the scheduled sync, the API and the display versions.
**Recommendation:** keep the display as is. If adopting by the rule, run `v1.1c` hidden and graded first. Use the close,
not the model, for any Kelly sizing. The ECE branch of this rule is too weak: future rules should need an ECE CI below 0.


### 2026-11-06: Offline price backfill for historical opening/closing lines (`deepsports prices-backfill`)
**Why:** Betting simulations assumed -110 juice; the raw cache already holds the real prices (the "Not done"
paragraph of the price-columns entry above). **Decision:** each stored row takes prices only from the cached
response it was parsed from, never from "any response with the same line": opening rows and closing rows stamped
with the tip time from `core_odds/`, other closing rows from the summary `pickcenter`. The two sources can quote the
same number at different prices from different books (NBA 401358773: summary `consensus` -1.5 at -112/-108, core
DraftKings -1.5 at -115/-105). A row is filled only when the cached provider, spread, total and moneylines all equal
the stored ones; `captured_at`, lines and any non-NULL price are never changed, and no rows are inserted. The write
re-checks those conditions, so it is idempotent and safe if a row changed after planning. No network: it reads the
cache and holds the writer lock only for one `UPDATE`. **Result (2026-11-06 live run):** 46,340 rows filled
(NBA 11,386, college 34,954). Skipped: 48 NBA 2025-26 opening rows whose cached core response now picks a different
book (stored ESPN BET vs cached Draft Kings): their prices stay NULL. Every other NULL price is on a row whose line is
also NULL. Closing spreads are exactly -110/-110 on only 34% of NBA and 27% of college games (falling from 50% in
2021-22 to 16-19% in 2025-26); average two-sided hold is still ~4.7%, the same as -110/-110. **Not done:** `pregame`
rows written before the migration (56 NBA, 128 college, all 2026-27) keep NULL prices; their scoreboard responses
were overwritten by later fetches.

### 2026-11-06: Simulation prices each spread/total bet from its own odds row; -110 only as a counted fallback
**Why:** The $100 simulation assumed -110 for every spread/total bet; the price backfill made real prices available.
**Decision:** `simulate.py --pricing real` (new default) pays a bet at the stored American price of its side on the
**same** odds row that supplies the line (latest closing / earliest opening). It never borrows a price from another row,
book or capture time, because a price only means something next to its own number. A NULL/invalid price falls back to
-110 and is counted in the report. `--pricing=-110` keeps the old behavior and, with `--until 2026-11-04`, reproduces
docs/results/2026-11-04-sim-v1-100usd.md exactly. The price never affects which side is picked (tested). **Result:** at the
close real prices ≈ -110 (no change); at the open the model's picks carry worse prices (≈ -113/-114; ≈ -120 at 5+ point
disagreements), which cuts v1's opening-totals run from $171.63 to $111.44 (v1.1 $136.89). Details:
docs/results/2026-11-06-sim-v1.1-prices.md. **Chart:** the new bankroll chart swaps the old chart's red series for purple
(#7b1fa2), because the validator failed the old orange/red pair on normal-vision separation (ΔE 10.3 < 15).


### 2026-11-06: Ensemble betting: independent LLM bettors, strict majority, watch-only
**Why:** The owner asked for N subagents to pick bets for the next 3 days independently and to see what a
majority agrees on. **How independence is kept:** every bettor gets the same facts in its own context file
(games shuffled with a per-agent seed so list position can't drive agreement), has only the Read tool
(`bettor` agent; general-purpose + the same instructions until a new session loads the agent type), and all
are launched in one message; replies are saved only after all finish. **Fairness:** the line and price of
every pick come from the slate, never the agent; picks on games that tipped before the tally are dropped;
games tipping within 60 min are left out; a run is tallied once. Consensus = votes > N/2 of all agents
(a pass counts in the denominator). **Storage:** run files on the external drive
(`reports/ensemble-bets/`), not the warehouse: no schema change and no writer lock. **Caveat recorded
in the brief and the skill:** bettors reading the same facts are correlated, so agreement is not evidence of
an edge; the project's models don't beat the close. Graded with `ensemble-bets grade`.

### 2026-11-06: Daily ensemble vote at 14:00 with 10 bettors, 1-day window
**Why:** owner asked for a daily run with 10 agents. **How:** `tools/ensemble-daily.sh` at the end of the 14:00
scheduled sync (afternoon only: most of that night's lines are posted). Window = games tipping 1 h to 24 h out, so
consecutive daily runs never vote on the same game. The script does every `deepsports` step (headless Claude can't
open the warehouse); headless Claude on Sonnet only launches the bettors and writes their replies. Measured
2026-11-06: ~30k Sonnet tokens per bettor with a 31-game slate (≈$0.06 list each), on the owner's claude.ai
subscription (no API key). Coordinator moved from the default Opus to Sonnet (it cost more than two bettors).

### 2026-11-06: Ensemble betting evolves through versioned context
**Why:** bettors see nothing but their context file, so the context is the tool's main lever (owner's
direction). **Decision:** the brief + facts carry a `CONTEXT_VERSION` (`ctx-v1` = the first run's context);
bump it whenever the brief or the facts change and log what changed here. `slate.json` and `tally.json`
record it and `ensemble-bets grade` reports each version separately (runs without one count as ctx-v1).
A new version replaces the old only when its graded majority record beats the old one, so a context change
can't look like progress just by being richer. Candidate improvements are listed in ROADMAP Phase 4.

### 2026-11-06: Ensemble backtest context `ctx-v1-sim1` (one pick a day, closing lines)
**Why:** owner asked for a 10-bet historical test. **Design:** NBA only, 10 game days 2026-10-23 → 11-04 (after
the bettor models' training cutoff, so results can't be remembered); decision time 1 h before the first tip;
`load_historical_slate` is point-in-time (form from finished games only, walk-forward v1.1, injuries captured
before `now`); lines are the closing (final pre-tip) lines, opening = "first seen"; each bettor makes exactly
one pick; the day's bet is the plurality pick (ties: confidence, then game_id). Known leak: closing-line
movement can carry news from after `now`. **Result (5 bettors × 10 days):** ensemble 5-5, −0.25 units; model's
biggest edge 5-5, −0.40; all 50 agent picks 24-26, −4.0. Ten bets can't distinguish skill from luck.
Files: `/Volumes/ExFATStorag/DeepSports/reports/ensemble-bets-sim/` (`results.txt`).

### 2026-11-06: Ensemble context ctx-v2 (more pre-tip data), live default stays ctx-v1 until tested
**Why:** owner: use all data that could improve the picks, measured by the versioned-context rule. **ctx-v2 adds**
(point-in-time, `analysis/ensemble_context_v2.py`): last-season record/margin/final rating; rating now (college
ridge net rating + D1 rank; NBA Elo + net rating per 100); pace and off/def per 100; NBA injury impact (share of
minutes/points missing, v1.1 availability terms); live-only line timing from the 30-min captures; base-rate table
(home ATS, favorite cover by spread bucket, over by total bucket) from earlier seasons only, labelled descriptive.
Brief otherwise unchanged. ~1.46x v1 tokens on 25-game college slates, ~1.67x on small NBA slates. **Test:** 10 fresh
anonymized 2025-26 college days, v1 and v2 arms on identical games, 5 bettors each, plan pre-declared in
`reports/ensemble-ctx-test/PLAN.md` (primary: units on all 50 picks per arm; paired day-clustered bootstrap).
Underpowered (MDE ~0.5-1.2 units/pick), so v2 goes live only if its CI excludes 0, or after ≥200 live picks show it
isn't worse. Live flag: `ensemble-bets context --context v1|v2` (default v1). Known non-point-in-time bits: today's
D1 list; prior-model config tuned on 2024-25.

### 2026-11-07: Scheduled jobs touch the external drive only through uv's Python
**Why:** the first scheduled ensemble vote (2026-11-07 14:02) saved 0 of 10 replies. Under launchd, macOS refuses
`/bin/bash` globs, `ls`, `cp` and `/usr/bin/python3` on the drive (`Operation not permitted`; a plain `-e` test still
passes), while uv's Python 3.12 can read and write it. A throwaway launchd job confirmed this. **Change:**
`tools/ensemble-daily.sh` does its drive file work through `uv run python` and skips the vote (with a Discord alert) if
the context files didn't all copy. Also fixed an f-string that is a SyntaxError on the system Python 3.9. Chosen over
granting more macOS permissions: it needs no owner action on the Mac's screen and doesn't widen access. **Rule:** new
launchd scripts must not read or write the drive with shell tools or the system `python3`.

### 2026-11-08: Live game detail polls ESPN every 10s and infers possession conservatively
**Why:** the Gamecast-style live screen needs play-by-play soon after it happens. 10s is compliant: requests still go
through `PoliteClient` (1 req/s), it costs ~6 requests a minute per live game someone is viewing and nothing otherwise,
and `src.summary` only reuses a completed game from disk, so the TTL is the only delay. **Possession:** whether ESPN sends a live
value for basketball is unverified (finished summaries say `false` for both teams; a saved live scoreboard has none), so
the API uses ESPN's value if present, else infers from the latest play, labels it `"inferred"`, and returns `null` rather
than guess (timeouts, ordinary fouls, tips, period ends). Plays' scores use a
running max without parse_pbp's anchor to the header's final, because a live header can run ahead of the plays.
Parsing lives in `api/views.py` and reuses parse_pbp's helpers; parse_pbp itself is unchanged because models depend on it.

### 2026-11-10: Drive access errors fail fast and alert; only a real lock counts as "busy"
**Why:** on 2026-11-08 from about 13:57 until the macOS 27.2 update restarted the Mac (15:37), every launchd open of
the warehouse failed with `Operation not permitted`. The 14:00 sync ran all six update/predict steps anyway (each waited
15 s, because `Store` retried every IOException) and sent no alert. The odds job and the API reported the same error as
"warehouse busy". After the restart it worked again with no permission change, so the fix is in how jobs fail, not in macOS
settings. **Change:** `store.is_lock_conflict()`; `Store` retries only lock conflicts; `odds-snapshot` exits 1 with
`FAILED, cannot open the warehouse` on other errors; the API returns `warehouse_unavailable` for them; `scheduled-sync.sh`
preflights a read-only open (3 tries, 60 s apart), then alerts on Discord and exits 4.

### 2026-11-10: Injury-aware NBA model v1.1i as a separate graded version, refreshed by a pre-tip job
**Why:** live NBA predictions ignored the injury report: v1.1 only knows who played the previous game. The pre-tip
snapshots (`injury_captures`/`injury_reports`, since 2026-11-03) and the players.py `injury_override` hook already existed
but were off everywhere. **Change:** `v1.1i` = v1.1's frozen model and features with the override on (a team's latest
pre-tip snapshot: top-6 players listed `Out` count as missing, instead of "played last game"). A team without a capture
keeps the box-score rule; a game where neither team has one gets no v1.1i row. The override is tied to the label
(`model.INJURY_OVERRIDE_VERSIONS`; `predict_upcoming` no longer takes an `injury_override` flag), so a stored label and
its behavior can't disagree. New `deepsports pretip` (launchd `com.deepsports.pretip` at :20 and :50, `Nice` 10, low-priority
I/O): for NBA games tipping in 5-100 minutes it fetches one fresh summary each with no lock held, then in one short writer
session stores the snapshots and writes v1.1i for exactly those games; it yields to every other writer like
`odds-snapshot`. The 08:00/14:00 sync also predicts v1.1i (after v1.0 and v1.1) for games whose report `update` captured.
**Why a separate version, not a replacement for v1.1:** snapshots only start 2026-11-03, so there's no history to
backtest on (training rows are identical to v1.1: completed games never use snapshots). The live record is the test.
**Where it shows:** the app prefers v1.1i, then v1.1 (labelled by `model_version`); `/api/predictions/record` stays on
v1.1 by default (`?model_version=v1.1i` for its record). The calendar (`config.CALENDAR_EXCLUDED_VERSIONS`), the paper
log and the ensemble vote stay on v1.1, so frozen rules and calendar text don't change underneath them.
**How to judge it:** compare v1.1i with v1.1 **paired on the same games** (both versions exist for every v1.1i game).
Their overall records cover different games (v1.1i only where a report was captured) and are not comparable.
**Known limits:** only ESPN status `Out` counts, so Questionable/Day-To-Day players who are scratched late are missed
(and a listed Day-To-Day player who sits is still "available"); the last run is 5-35 minutes before tip, so later news
is missed; college has no injury source (ESPN lists none), so there is no college equivalent.

### 2026-11-10: Dev agents move to the repo root; runtime agents and skills stay; basketball only
**Change:** `architect`, `data-engineer`, `data-analyst` and `frontend-dev` moved from `DeepSports/.claude/agents/`
to the repo root's `.claude/agents/` (registry and orchestrator rules in `../AGENTS.md`). `bettor`, `calendar-agent`,
`/sync-game-calendar` and `/ensemble-betting` stay in `DeepSports/.claude/`. DeepSports' CLAUDE.md, AGENTS.md and
docs now hold only DeepSports specifics and point to the root for repo-wide rules; README.md's Docs table is the one doc index.
**Why:** a session started at the repo root can't see `DeepSports/.claude/`, while a session started in `DeepSports/`
still sees the root agents (verified), so the root is the one place every dev session finds them. The runtime agents and
skills are called by DeepSports' headless scheduled jobs, which run from `DeepSports/`.
**Scope:** basketball only (NBA + NCAA men's D1). The other-sport plans were removed from PRODUCT, ROADMAP, HANDOFF and
DATA_SOURCES; DeepSports and ManualBets will be integrated step by step, each step logged in `../docs/DECISIONS.md`.

### 2026-11-10: web/ frozen; BetDesk mirrors the read API (pusher replaced by a tunnel 2026-11-11, below)
**Why:** both owners need the app away from the home Wi-Fi; the owner chose a separate Cloudflare-hosted
project, `../BetDesk`, which copied `web/` and now gets all new UI work. `web/` stays as the LAN build
(fixes only). BetDesk's pusher reads this API over HTTP every minute (`../AGENTS.md`, edge 3), so the
API contract in `API.md` now has a second consumer: changes to it should be mirrored in BetDesk's
pusher plan and Worker allowlist. Repo-wide entry: `../docs/DECISIONS.md`.

### 2026-11-11: Player impact ratings dropped; slate-clustered intervals govern correlation tests
**What:** NBA player ratings (game-level ridge "RAPM-lite") and injury impact in points, tested as a v1.2
candidate (v1.1 + `imp_avail_diff` + `imp_missing_diff`) under a pre-registration (docs/results/2026-11-11-player-impact.md).
**Why dropped:** the pre-registered ship rule fails on the locked 2025-26 holdout (margin MAE -0.049, CI -0.159 to
+0.061); the train gain is team strength, not injury information; there is no edge vs opening or closing lines; and the
star ratings fail face validity (a Jokic absence comes out at ~1.5-2 points), so the output isn't usable as an "injury
impact in points" number either. The "ensemble context only" fallback needed the missing-impact vs open-to-close
correlation to exclude 0 in both periods; it does with Fisher intervals but not with the slate-cluster bootstrap.
**Rule from here on:** for this and future correlation (and other per-game) tests, the slate- or day-clustered
interval governs over Fisher or other independence-assuming intervals: games on one slate share news and market moves,
so they aren't independent. Report both when a pre-registration names Fisher, and say which one decided.
**Scope:** analysis only. `player_impact.py` / `player_impact_eval.py` stay as research tooling with tests; nothing is
wired into `predict`, `pretip`, the API or the ensemble context. Revisit only with better ratings (box-score prior or
stint-level RAPM) that pass a face-validity check first (ROADMAP).

### 2026-11-11: ensemble bettors see ManualBets and the Odds API (`+mb1`)
**Why:** the owner found the daily vote used only DeepSports facts, against the standing rule that betting
analysis uses all of the repo's tools (`../AGENTS.md`). The bettors stay Read-only on one context file (their
independence is the experiment), so the tools reach them as facts: `tools/ensemble-daily.sh` runs
`../ManualBets/tools/export_predictions.py` (2 Odds API credits/day, +3 for college once teams have 5 games)
and `ensemble-bets context --manualbets` attaches it. Runs with it carry `context_version` `ctx-v1+mb1`, so
`grade`'s `by_context_version` keeps their record apart. A failed export doesn't block the vote. Repo-wide
entry (edge 4): `../docs/DECISIONS.md`.
**Pi (same day):** nba.com blocks NordVPN even on a dedicated IP, so the NBA half runs on the owner's Raspberry Pi
(`tools/manualbets-export.py`, PIPELINE.md). The owner asked that access there stay inside one folder,
`~/SportsRLAgent`, uv included.

### 2026-11-11: BetDesk reads this API live through a Cloudflare Tunnel
Replaces the pusher of the 2026-11-10 entry above: BetDesk's Worker forwards allowlisted GETs to
`localhost:8787` through `cloudflared` on this Mac, so `serve` must stay up for the phone app to work.
No change to the API itself; contract changes the app uses go into BetDesk's Worker allowlist.
Repo-wide entry: `../docs/DECISIONS.md`.

### 2026-11-11: ensemble bettors may research (`+tools1`); Discord gets a table
**Why:** the owner wants the 14:00 vote to use every tool of the repo (DeepSports and ManualBets) and to
arrive on Discord as a table of what to bet. Bettors now have Read/Grep/Glob, `curl -s` on the read API
(`localhost:8787`), WebSearch/WebFetch, and ManualBets' folder (`--add-dir`). Kept out on purpose: other
shell commands (one DuckDB writer: the pretip/odds jobs write during the vote; the API handles the lock),
per-bettor Odds API calls (20× the quota; the context already carries the 14:00 lines and ManualBets'
best prices, and picks are graded at the slate's price anyway), and reading other bettors' picks or
earlier runs (permission deny rules plus the bettor brief: independence is the experiment). Runs carry
`context_version` `…+tools1` (`ensemble-bets context --tag`), so `grade` keeps their record apart.
The Discord post is `ensemble-bets table`. Owner asked for 20 bettors on 2026-11-12 only:
`.sync/ensemble-agents.<date>` is a one-day override read by `tools/ensemble-daily.sh`.

### 2026-11-11: ensemble run hardening (two-reviewer pass)
**Why:** the owner asked for recommendations agreed between Claude and a second agent before the +tools1 PR.
Done now: (1) 0 replies → "blocked" alert and the run is left untallied, since a tally would freeze it as "no
majority" and `grade` would count it (run `20261107T220208Z` was exactly that); fewer than N replies is stated in
the post. (2) `timeout` on `claude -p` (2400 s; 20 researching bettors have no timing yet) and cost/duration in the
log. (3) `parse_reply` takes the last JSON object with a `picks` list, and the coordinator must save replies
verbatim (on 11-11 it "corrected" a reply with two objects, which hid a bettor mistake). (4) Discord's record line
covers the run's context version only, not all versions pooled. (5) Bettors date their web queries and ignore
pages older than 48 h (a test search returned 2024 injury pages). Later items (CLV grading, model-only baseline,
bettor count, worktree on `main`, `sources`, version tag) are in ROADMAP.

### 2026-11-12: ensemble run hardening, round 2
**Why:** a second two-reviewer pass over the first `+tools1` runs. Done now:
(1) Picks carry a `bet` text (`TOR +5.5`, `Over 214.5`, `TOR ML`) that `validate_picks` checks against `side`: a clear
contradiction drops the pick, a missing `bet` only logs a problem. Run `20261111T223533Z` agent a01 picked `side: away`
(BOS) with the reason "TOR +5.5"; nothing caught it. The check is lenient ("TOR +5.5 at -108" passes) and old replies
(no `bet`) are unaffected. The opponent's abbreviation must match in exact case, since college codes `WIN`, `NO` and
`OU` are ordinary words ("Duke to win" against Winthrop is not a contradiction). The BRIEF change also reaches the backtest/sim contexts (same `render_context`).
(2) A confidence below the price's break-even is logged as a problem, pick kept: it shows a bettor betting against
its own number, but dropping it would second-guess the vote.
(3) Bettor brief: about 8 tool calls / 10 min of research, then answer: the run has a hard cap and a late answer is lost.
(4) `ensemble-daily.sh`: the one-day override accepts only a number 1-30 (the old `tr -dc 0-9` turned "1 5" into 15);
a failed `ensemble-bets context` is retried once after 60 s (a writer may hold the lock briefly), then a "blocked" alert.
(5) The ManualBets export is capped at 1200 s (a hung ssh/nba.com call must not eat the vote; the vote still runs
with `--manualbets none`), and the `claude` cap is now 3000 s (more headroom for researching bettors; the export cap keeps the total bounded).
(6) The picks copy to the drive is counted: fewer files than replies → "blocked" alert and no tally, since a tally
would freeze the run without them.
(7) Bettors may not read `.sync/ensemble-sim/` or `~/Library/Logs/DeepSports/` (other runs' picks and the sync log).

### 2026-11-12: ensemble replies are saved outside any deny rule
**Why:** the 14:00 run (`20261112T220340Z`, 20 bettors) saved 0 of 20 replies. `cdd93d7` added the deny rule
`Read(./.sync/ensemble/picks-*)` to keep bettors from reading each other's picks, but `--disallowedTools` covers
the whole session, coordinator included, and a Read deny also blocks Write to that path. The coordinator now
saves replies to `.sync/ensemble/replies/` with no deny rule, and only after all N bettors have finished, so no
bettor can still be running to read them (the folder is emptied at the start of each run; earlier runs on the
drive stay denied). The bettor brief still forbids opening it. The run was recovered by hand: the 20 replies,
taken verbatim from the blocked writes recorded in `.sync/ensemble-claude.json`, were tallied at 14:31 PT,
before any picked game tipped (the earliest at 16:00 PT).

### 2026-11-13: daily models-only picks replace the scheduled ensemble-agent vote
**Why:** the owner asked to drop the daily agent vote and keep the "models only" view used by hand on
2026-11-12: DeepSports' model and ManualBets' model against the 14:00 lines. The vote cost a 10-20-agent
Claude run every day, failed outright once (0 of 20 replies saved on 2026-11-12), and its picks are not
better grounded than the two models they read. A fixed rule is repeatable, free and gradable.
Rule `mp-v1` (`analysis/model_picks.py`): per game, for spread and total, each model's edge is its number
past the line in points; both models on the same side, strong if both >= 4, lean if both >= 3; top 5, one
per game, ranked by the smaller edge, leaving out college spreads beyond 15 (early-season models pull
lopsided games to the middle). Replayed on the 2026-11-12 slate, it reproduces that day's hand-made table
(9 strong, 3 lean). Moneylines stay out. Neither model beats the close, so this stays watch-only
and is graded (`model-picks grade`). The ensemble code, skill and `bettor` agent stay for runs by hand and
for grading the existing record.

### ~~2026-11-13: the calendar sync runs on the keychain login, not the setup-token~~ (superseded the same day: calendar sync scrapped, below)
**Why:** the 08:00 run synced nothing: "no Google Calendar tools are available" (claude still exited 0, so
no alert). The long-lived token from `claude setup-token` (added 2026-11-12) is inference-only and
doesn't load claude.ai connectors; a test with the token found no `list_events`, the keychain login did.
The calendar `claude -p` now unsets `CLAUDE_CODE_OAUTH_TOKEN`. That login ends 2026-11-16..19, so it needs
`claude auth login` on the Mac before then (and after each expiry) until the calendar step stops
depending on a claude.ai connector.

### 2026-11-13: scheduled calendar sync scrapped for now
**Why:** owner's call after the 08:00 run synced nothing (setup-token has no claude.ai connectors; the
keychain login that has them expires every few days). `tools/scheduled-sync.sh` no longer exports
`.sync/upcoming*.json` or calls Claude, so no scheduled job needs a Claude login. The skill,
`calendar-agent`, `config/calendar.toml` and `deepsports upcoming` stay for runs by hand; existing
calendar events are left as they are.

### 2026-11-13: mp-v1 graded: no edge; stays a watch-only list
**Why:** first grade (docs/results/2026-11-13-model-picks-grade.md). Live: 2 graded slates, too small
(top 7-3, strong 14-17). Walk-forward reference, college 2025-26 with both models out of sample vs the
close: strong 50.6% (n 1,679, ROI -3.5%), top 5 52.2% (n 628, ROI -0.3%), all at or below break-even;
model agreement doesn't create an edge. The rule keeps running as the daily list; the Discord post now
says so in one line and shows at most 10 rows per tier (it reached ~3.1k characters on a Friday slate).
No rule changes before a few hundred live picks; a sub-rule (college lean spreads, 56.4%, 1 of 9 cells)
is only a candidate for a pre-registered forward test.

### 2026-11-14: Circa and William Hill lines from OddsPapi; Caesars stands in for William Hill
**Why:** the owner bets at Circa and opened a William Hill account on 2026-11-14, sticks to the daily top 5,
and wanted both books' lines grabbed instead of only screenshots. Neither book has a public API or a desktop
site in Nevada, and neither is in The Odds API feed (`williamhill_us` there is Caesars, paid plans only, no
Circa). OddsPapi's free tier (250 requests a month) carries Circa and Caesars for NBA and NCAAB; one grab a
day costs ~2 requests. There is no William Hill NV feed anywhere we looked (OddsPapi's `williamhill` is the UK
book), so Caesars' out-of-state line stands in (owner: "just use Caesars I think that's pretty close"). The
first pull's Circa NBA numbers matched the owner's app. Scraping the books' apps was rejected (terms, account
risk, a stored password). **What:** `deepsports books grab` before `circa read` at 14:00; the top 5 show both
books' line and price (display only, rule `mp-v1` unchanged); the moon proposal reprices at Circa's feed lines
merged with the screenshots, which win. Key in `~/.config/deepsports/oddspapi-key` only (DATA_SOURCES.md, OddsPapi).

### 2026-11-14: screenshot reminder removed; weekend picks run in the morning
**Why:** with Circa's lines coming from OddsPapi, the 11:00/13:00 "upload your screenshots" message is noise
(owner: "remove the upload photo reminders"). Weekend games tip from ~9 AM, before the 14:00 run, and Circa
posts the day's college lines ~7 AM, so on weekends the 14:00 run priced Saturday's and Sunday's early games
the afternoon before, without Circa's college lines. **What:** `com.deepsports.circa-remind` unloaded and
deleted (screenshots and `circa read` stay as the fallback). The picks job runs once a day: weekdays after the
14:00 sync, Saturday and Sunday after the 08:00 sync. Each run covers the games until the next run (Friday
18 h, Sunday 30 h, else 24 h), so no game is picked twice and there is still one moon proposal a day. As a
backstop (and for the first switch, when Saturday's 14:00 run already covered Sunday morning), a run leaves out
any game a run in the last 36 h posted, and says how many (`model_picks.posted_games`).


### 2026-11-14: pre-registered forward test of night-before college totals (`et-v1`); picks graded at the book price
**Why:** a research pass found 2025-26 college totals where DS and MB agree and average 4+ points past the
opening total won 56.8% (n 1,574, ROI +8.3% at opening prices, day CI +3.7% to +12.9%), with nothing left
against the close; opening rows have no posting time, so that is an upper bound. The only honest test is
forward, at a line the owner could really take. **What:** `deepsports early-totals log|grade|status`
(watch-only): at 21:00 the evening before, against Caesars' night-before total, rule, sample size (300,
one extension to 600) and pass/fail fixed in `docs/results/2026-11-15-early-totals-preregistration.md`
before any such line was seen. No rest filter (it was a leak check for undated openers; recorded per bet
instead). ManualBets numbers reuse the day's model-picks export (its college window is 2 days, so it
already covers tomorrow; no new Odds API credits). Separately, `model-picks grade` adds `top_books`: top
picks graded at the better Circa/WH quote beside the same picks at DraftKings; `mp-v1` is unchanged.
Data for it: `books grab --early` (launchd `com.deepsports.books-evening`, 21:00, William Hill only, ~1 OddsPapi
request a night) writes `books/williamhill/early/<date>.json`, then `early-totals log` runs; opening lines had
stopped on 2026-11-03 (never scheduled), so they were backfilled and every sync now fetches them for recent
finals (`odds-history --with-opening --days 4`).

### 2026-11-16: picks judged at the best book line (`mp-v1.1`); earlier picks at a better line listed; uv pin settled
**Why:** the owner bets at Circa and William Hill, but `mp-v1` judged and ranked every pick at DraftKings'
line, so a better book line (GS -3 at Circa vs -3.5) showed as a lean, and a pick only a book offered was
missed. The one-post-per-game backstop also hid games whose line had since moved the bettor's way (TLSA
-7.5 the night before, -6 at 14:00). **What:** `mp-v1.1` judges each side at the best quote for the bettor
among DraftKings and today's Circa/WH `books/` files (line first, then price, DraftKings on a tie); a pick
taken at a book's quote carries `book`, `dk_line`, `dk_price`. The `top` record is now graded at that
quote; `top_books_dk` grades the same picks at DraftKings. Tiers and thresholds are unchanged and the rule
is still watch-only with no edge shown (2026-11-13 entry). Games posted in the last 36 h still stay out of
the top 5, but a side whose line now beats the best one posted is listed under "Posted earlier, now at a
better line" (`repriced` in `picks.json`; not graded). Separately, `exclude-newer` moved to 2026-11-10 to
match `uv.lock`, so a plain `uv run` no longer rewrites the lock (HANDOFF item 7).

### 2026-11-16: William Hill screenshots, same upload page and reader as Circa
**Why:** OddsPapi has no William Hill NV feed; Caesars' (out-of-state) feed stands in, so WH's real NV
lines were missing from the picks. The owner asked for a WH upload next to Circa's. **What:** the `/circa`
page gets a Circa / William Hill tab; the existing endpoints take `?book=williamhill` (own folder
`williamhill/screenshots/`, own daily limit, `williamhill/lines/<date>.json`); `circa read --book
williamhill` reads them with a WH prompt, no iCloud inbox. `model-picks run` now merges each book's
screenshot lines over its OddsPapi feed (screenshot wins per game, market and side; `moon.circa.merge`),
so Circa's screenshots also reach the picks, not only the moon proposal. Reused the Circa code path rather
than a new module: one upload code, one auth path, one reader. Watch-only as before.

**Same day, opening lines:** the owner wants the night-before pattern for screenshots too. `?early=1` /
the page's "Tomorrow (opening)" switch files uploads for tomorrow's games under `screenshots/early/<game
day>/`; the 21:00 `books-evening.sh` reads them (`circa read --early`) into `lines/early/<game day>.json`,
after the et-v1 log, and the 14:00 job catches late uploads. Kept out of the picks (openers aren't the
current price) and out of et-v1, whose input (Caesars feed at 21:00) is pre-registered; a later rule can
compare screenshot openers with the feed once there is a record. ~~Kept out of et-v1~~: reversed the same
evening, see the next paragraph.

**Same day, et-v1 uses the WH openers:** the owner: the upload exists to fix et-v1, whose night-before
Caesars pull came back empty (0 lines for 2026-11-16), and they have WH's opening lines in the app. WH NV is
the book Caesars stood in for, and no et-v1 bet had been logged yet, so the pre-registration is amended
(its "Amendment 2026-11-16"): screenshot lines first, the Caesars feed for gaps, `line_source` on each bet.
`books-evening.sh` now reads WH openers before the et-v1 log (Circa's after; recorded only).

### 2026-11-22: venue altitude for college totals: proposed as watch-only `ncaab-v1.1alt`, not a change to `ncaab-v1`
**Why:** the situational study found games at >= 1,200 m venues beat both models and the close; the owner
approved testing altitude as a feature. **What:** walk-forward 2021-22 -> 2025-26 with the frozen v1 path,
6 variants (4 feature sets, 2 post-hoc offsets). Altitude halves the model's under-shoot at high venues but
total MAE gains are tiny and not significant (fails the MAE bar); the et-v1 cell gains +0.4 win pts / +0.8%
ROI paired (all three opener seasons), from ~45 swapped bets a season. Approved by the owner 2026-11-22: variant
`gd` (venue elevation + km climbed + km dropped, total model only) as hidden watch-only `ncaab-v1.1alt`, with a
shadow `et-v1-alt` log beside et-v1 and a verdict at the end of the 2026-27 regular season. `ncaab-v1`,
`models/ncaab_v1`, et-v1 and the live predict pipeline are unchanged; et-v1 keeps `ncaab-v1` until its
300-bet verdict. Feature code: `src/deepsports/analysis/altitude.py` (tested). Result:
`docs/results/2026-11-22-altitude-feature.md`.

**Same day, built (branch `feature/ncaab-alt-shadow`):** `ncaab-v1.1alt` = `ncaab-v1`'s rows, gate, win and
margin fits, with `venue_elev_km`, `alt_gain_sum`, `alt_drop_sum` appended to the total model only; frozen
`models/ncaab_v1_1alt/config.json` pins v1's config by SHA-256 (the alt refuses to run if v1's changes). Hidden
(`HIDDEN_MODEL_VERSIONS`), accepted by name only so `predict --model-version all` is unchanged; the scheduled sync
predicts it after the other college versions, non-fatal. `et-v1-alt` runs inside `early-totals log` after et-v1
has written its files (`--no-alt` skips it; any shadow error goes to stderr and `alt/runs.jsonl`, never into
et-v1's files, stdout or exit code; a golden test pins et-v1's output). Choices the pre-registration left open:
(1) where et-v1 uses `ncaab-v1-early`, the shadow uses it too (the alt only replaces `ncaab-v1`); (2) a missing
alt row, or one more than 1 h older than the v1 row (its predict step failed), falls back to the v1 number, so
a failed step can only make the rules agree, never differ; (3) "paired nights" = game days with an alt run row
that isn't busy/error; (4) the MAE and bias metrics use `prediction_results` (latest pre-tip row per version,
2026-27 games with both versions), so they score the model as predicted closest to tip, not the 21:00 number;
(5) the verdict counts games through 2027-03-14 (Selection Sunday). Alternative considered: a separate 21:00
job for the shadow; rejected, since the pre-registration asks for the same run and inputs.

### 2026-11-23: et-v2 candidates pre-registered before the Odds API pull
**Why:** et-v1's backtest edge is measured against untimestamped ESPN openers, live CLV from the bet line is
~0, and its cell won only 52.6% / 51.2% in 2023-24 / 2024-25. The owner is buying one month of The Odds API's
history; fixing every rule before the pull keeps the backtest from being tuned on it. **What:** 7 candidates
(C0 = et-v1 re-scored at the 21:00 PT `williamhill_us` line; C1 altitude DS total; C2 early-season avg >= 8 with
< 10 games; C3 Pinnacle at or past WH on our side; C4 opener -> 21:00 move toward the pick >= 0; C5 edge shrunk
by factors fitted on earlier seasons only, s >= 1.5; C6 skip when WH is >= 1 pt off the other books' median in
our favor) and 2 combinations (C1+C6, C3+C4), graded at the 21:00 WH price over 2021-22 .. 2025-26. Pass = ROI
> 0 in every season with >= 100 bets and pooled win % above break-even after Holm across all 9; practical only
with >= 150 bets a season. If none pass, et-v1 continues and there is no v2. et-v1 and its live test are
unchanged. Doc: `docs/results/2026-11-23-et-v2-preregistration.md`; deviations go in its Amendment section.

### 2026-11-23: et-v2 phase 1, lines-only sanity checks (before grading)
**Why:** the pre-registration requires the data checks on lines only, committed before any candidate is scored.
**What:** coverage, timestamps, event matching, line agreement and drops on the 2,916 Odds API snapshots, read
with the new `analysis/et_v2_lines.py` (reused by phase 2). Outcomes were not loaded. Findings and choices:
(1) snapshots include in-play games, so only events starting after the snapshot time count as quotes;
(2) the first match pass was 96.1%; vendor names of renamed schools (Fort Wayne, Appalachian St, UMKC, Houston
Baptist, Texas A&M-Commerce, Dixie State, ...) were added as aliases, giving 99.35%; (3) no line-agreement pair
is near the 2-pt bug threshold (WH vs DraftKings at T: mean abs 0.23); (4) under the 60% rule, computed on all D1
games, 2021-22 is dropped (WH 57.6%, DK 54.5% at T from Dec 1) and 2022-23 .. 2025-26 grade at `williamhill_us`.
This is provisional: phase 2 recomputes the rule on the pre-registered denominator (games with both model
numbers), which this lines-only step did not open. Open for an Amendment before scoring: whether C5's 2022-23
fit uses 2021-22 games if that season is dropped from grading. Doc: `docs/results/2026-11-23-et-v2-sanity.md`.

### 2026-11-23: et-v2 phase 2 scored: none of the 9 candidates pass, so no et-v2
**Why:** this is the pre-registered backtest of et-v2 (`2026-11-23-et-v2-preregistration.md`, `3970720`) on the
Odds API history. **Amendment 1** (`0458f6b`) was committed before any outcome was loaded:
- the 60% rule on games with both model numbers drops 2021-22 (WH 57.8%, DK 54.8%) and grades 2022-23 .. 2025-26
  at `williamhill_us`;
- C5's fit may use 2021-22 games with a WH line at T, because grading coverage doesn't limit which earlier games
  inform a rule and there is no leakage;
- quotes are matched per snapshot, pre-game only, and gp and the D-1 flag come from the warehouse games table.

**Outcome:** no rule passes. Every rule fails the every-season test, and none survives Holm (smallest p 0.165).
- C0, et-v1's cell at the 21:00 WH line, has pooled ROI -3.9% (CI -7.2 to -0.7) on 3,470 bets, losing in 3 of
  4 seasons, including the 2025-26 tuning season.
- C4 (+0.6%) and K2 (+3.6%) are positive pooled but below the volume floor and mixed by season.

Per the pre-registration, **et-v1 continues unchanged** toward its 300-bet verdict, and there is no v2 from this
data. Filters noticed afterwards (unders drain every rule, market-momentum rules) are exploratory and would need
a new pre-registration plus forward data. Doc: `docs/results/2026-11-23-et-v2-results.md`.

### 2026-11-23: momentum leads from et-v2 pre-registered for a live forward test
**Why:** et-v2 passed nothing, but its only positive rules were the market-momentum ones (C4, K2; K2 overs +9.4%
on 350), and DraftKings lost less than WH. Those were seen after outcomes, so they need new data; the live Odds
API job (every 30 min 12:00-21:30 + 09:00 PT, 10 books, until ~2026-12-23) supplies it. Fixing the rules before
the first capture keeps the test from being tuned on it. **What:** T = the 19:00 PT capture on D-1 (the middle of
the owner's 18:00-20:00 WH betting window); base cell = et-v1's rule at T's `williamhill_us` line with DS/MB as
of T (frozen at T, because `predictions` is upserted and the MB export is overwritten); O = the first D-1 capture
quoting the game at or before T - 60 min, WH else DraftKings. H1 momentum >= 0, H2 H1 + overs, H3 the H1 bets at
the best of the 10 books; et-v1-at-T is a reference arm. Primary ROI with day-clustered bootstrap, Holm across 3.
Verdict once, at H1 n = 400 or D = 2027-03-07; one month (~180-250 H1 bets) can only detect ~+20% ROI, so the
owner decides the continuation source by 2026-12-16 (renewed key, or OddsPapi + ESPN DK, H3 then stops).
Pass -> a watch-only `mom-v1` rule version; real money only by the owner. et-v1 is unchanged.
Doc: `docs/results/2026-11-23-momentum-forward-preregistration.md`.

### 2026-11-27: the glasses plugin becomes a bets tracker (v0.3.0)
**Why:** the owner tracks only the web app's Bets screen (games with open bets + parlays) and asked for the same
on the G2, with the old features removed. **What:** the plugin polls `/api/bets` + `/api/parlays` instead of the
followed-team scoreboards; two tabs (tap switches, swipe pages): each bet game with its bets' status (totals with
points and a pace projection, spreads covering/short, ML up/down, 1H on first-half points), and each parlay's legs
(W/L/P, live, not started). Followed-team scores, the game detail view and predictions are gone from the glasses.
`/api/parlays` legs gain `away_abbr`/`home_abbr` (additive) for short leg lines. Labels and odds only, never stakes.

### 2026-11-28: et-v1 factors in history: no new rule; momentum lead noted for the live test
**Why:** the owner asked which factors go with et-v1 wins (teams, line moves, etc.). On the et-v2 C0 set (3,470
bets, 2022-23 to 2025-26, reproduced at -3.95%), 218 pre-bet slices with BH found nothing at q 0.05. Teams and
conferences show no persistence across seasons; overs beat unders only through overtime. The one lead positive in
every season is a strict 15:00 -> 21:00 move toward the pick (+5.7%, n 686, q 0.093), the same idea as the
already pre-registered momentum forward test. **What:** no change to et-v1 or any rule. Candidate amendment for
the momentum test (before its verdict, owner's call): add "> 0" and "skip against" arms. Results:
`docs/results/2026-11-28-et-v1-factors-history.md`; helpers `analysis/factor_slices.py`.

### 2026-11-29: momentum forward test gets H4 (strict move) and H5 (skip against), owner OK
**Why:** the 2026-11-28 factor scans (history and live) found one lead that held everywhere: a pre-bet market move
toward the pick wins, against loses. The owner asked to forward-test it. **What:** Amendment 1 to
`docs/results/2026-11-23-momentum-forward-preregistration.md`: H4 (m > 0) and H5 (drop m < 0), a separate Holm
family, counted only from night D = 2026-11-30 because the live scan saw et-v1 outcomes on overlapping nights.
No change to et-v1, H1-H3 or the verdict date.

### 2026-11-29: momentum forward test grading code, readings of the pre-registration
**Why:** build item 3 of `docs/results/2026-11-23-momentum-forward-preregistration.md`. **What:**
`analysis/momentum_forward.py` + `deepsports momentum-forward status|grade [--verdict]`. Where the text is not
explicit, the closest reading was taken and listed in the module docstring (no amendment). The one that matters:
the opener O_b is b's own earliest quote in the D-1 window (09:00 to T - 60 min). The other reading (the first
capture quoting the game with any book, b required in it) left m undefined on 82 of the first 101 base bets,
because BetOnline/LowVig post hours before WH/DK. Chosen before any ROI was computed (`status` shows counts and
CLV only). Rows on the real files are written only from the first `grade` run after review.

### 2026-11-29: parlay meta-model: no combined model beats the market; no pick list built
**Why:** the owner asked for anything that gives an edge on parlay legs. A walk-forward meta-model (6 regularized
configs chosen on training seasons only) over DS + MB numbers, line/price, book dispersion, pre-bet moves and team
to-date form was scored on 7 bet sets (college + NBA, totals + spreads, WH 21:00 D-1 and ESPN close). Out of sample
its log loss is equal to or worse than the no-vig market in every set, and the training-chosen margin rule places
few bets, losing at the 21:00 line. Top-2/3 college legs per night beat random same-night legs (p 0.01-0.06) but
fail in 2025-26 and don't survive 12-test correction. **What:** no rule, model or pick list changes. Results in
`docs/results/2026-11-29-parlay-meta-model.md`; module `analysis/leg_meta.py`. A top-k forward test needs a
pre-registration if the owner wants one.

### 2026-11-29: parlay-leg investigation: one solid leg type, four leads pre-registered (F1-F4)
**Why:** the owner asked for anything that improves parlay odds. Seven studies (~1,500 tests,
`docs/results/2026-11-29-parlay-*.md`): no parlay is +EV without a boost; boosts on 2-leg tickets are the
biggest lever; college overs at 1,200 m+ venues are the only solid leg type; heavy college ML favorites are
the cheapest legs (~-1%); soft-line, market-behavior, recent-form and meta-model angles found no betable edge.
**What:** watch-only forward test `2026-11-29-parlay-forward-preregistration.md` (F1 altitude overs, F2 NBA
rest edge, F3 Circa vs Pinnacle totals, F4 et-v1 luck filter), counted from D = 2026-12-01, one look after
2027-04-11. Spread-side flips in the OddsPapi/screenshot lines go to data-engineer.

### 2026-11-29: book spreads stay on the matched ESPN home/away (neutral-site flips fixed)
**Why:** the soft-line study (`docs/results/2026-11-29-parlay-softline.md`) found sign-flipped spreads in the
OddsPapi grabs and WH screenshot lines, mostly at neutral sites. Two causes: (1) OddsPapi copies Circa's
handicap, which is the line of the team Circa calls Home; when OddsPapi's participant 1 is Circa's Away
(neutral sites), the parser read it as participant 1's line (10 of 10 such markets wrong, 296 of 296 Home ones
right; Caesars, without Home/Away tags, 665 of 665 right). 12 Circa games in `books/circa/` are affected.
(2) ESPN swaps home and away on some neutral-site games after the lines were matched (56 college games this
month, 25 of them before tip), so stored `side`s go stale against the warehouse: 492 stored rows (Caesars
feed, WH and Circa screenshots, Circa feed). **What:** the parser takes the handicap from the book's Home tag;
`books grab` and `circa read` drop a spread that doesn't mirror, contradicts the book's own moneyline, or sits
5+ points sign-flipped from ESPN's DraftKings line (its moneyline too in that case); readers re-orient stored
lines by team name (`circa.match.reorient_payload`, used by `model-picks run` and moon `--circa auto`). Stored
files are history and stay as written. Contract note in `docs/API.md` (Circa).

### 2026-11-29: parlay-leg forward test F1-F4: grading code and its readings of the spec
**Why:** build item of `docs/results/2026-11-29-parlay-forward-preregistration.md`, written before any counted
game. **What:** `analysis/shooting_luck.py` (F4 input; equivalent to the form study's `form_lib.py` +
`build.py`: identical on 400 sampled real games and on a synthetic fixture that runs the vendored,
hash-checked copy), `analysis/parlay_forward.py` (pure) + `parlay_forward_cli.py`
(`deepsports parlay-forward status|grade [--verdict [--final]]`), append-only
`reports/parlay-forward/{legs,days}.jsonl`; `grade` runs in `tools/scheduled-sync.sh` after the momentum
grade. `status` shows counts and coverage only. Readings where the text is not explicit (closest reading; not
amendments; the pre-registration is unchanged):
1. D = the US/Eastern date of the warehouse tip for every test (et-v1's `game_date` is the Pacific date and is
   not used). "Postseason excluded" = `season_type = 2`; college conference tournaments before 2027-03-08 stay in.
2. Close = the latest `closing` row by `captured_at`, opener = the earliest `opening` row; the needed field must
   be on that row, else the leg is recorded as `no_close` and is not in n. Price from that row, else -110.
3. F1 "both teams D1" = `teams.listed`; venue elevation = `venues.elevation_m` via `games.venue_id` (neutral
   sites count, "no other filter"). Secondary "both teams' home venues" = `team_home_venues` (most home games
   that season). WH secondary = the 21:00 PT D-1 capture (request within 10 min), WH over point and price.
4. F2 rest = `team_game_context.rest_days - 1` (US/Eastern days; capped at 7 days, which cannot change a
   qualification since the opponent's rest must be <= 2; the season's first game has no rest). The spec's
   "opponent's rest <= 2" (up to 3 days between games) is applied as written, although the discovery rule N05
   used opponent rest <= 2 *days* (and clipped both at 4): F2 as written is a slightly wider rule than N05.
5. F3: Circa line = the over (under) line for the game in `books/circa/<D>.json`, games tipping after
   `grabbed_at` only (a later grab the same day overwrites the file; the file's own `grabbed_at` is used).
   Pinnacle = the capture with the latest envelope timestamp at or before `grabbed_at`; it must be no older
   than 24 h (how "both sources exist" on D is read) and must quote the game itself (no fall back to an
   earlier capture). Both sides qualifying -> no leg. Totals only, so the neutral-site spread flips do not
   matter. On weekends the grab is ~08:05 PT, before the 09:00 capture, so Pinnacle comes from D-1 21:30
   (tagged `pin_prev_day`, reported as a secondary split).
6. F4: et-v1 rows with `rule_version = et-v1`, first row per `game_id`; luck from completed games with box
   scores and ESPN date < D, computed when the leg is recorded (after the final).
7. n = graded legs, pushes included; no final 48 h after tip -> `no_result`, out of n. F4's "n >= 40
   disagreeing legs" replaces n >= 100 for F4. F4 date halves = all graded F4 legs split by night, the
   difference > 0 in each. PASS also needs the point effect > 0.
8. Verdict from US/Eastern date 2027-04-12 with no leg pending, or with `--final`.

### 2026-11-29: parlay forward F2/F3 follow the discovery code (pre-registration Amendment 1)
**Why:** the pre-registration's F2 rest wording did not match the tested rule N05, and its F3 Pinnacle
wording did not match the soft-line study's Circa cell. Both are fixed by Amendment 1 (orchestrator) before any
counted game; this entry supersedes readings 4 and 5 of the entry above. **What:**
- F2 = N05 (`situational/build.py`, `analyze.py` line 137): rest = days between the team's NBA regular-season
  games on venue-local dates (venue tz, else UTC-5), B2B = 1; edge = min(rest, 4) - min(opp rest, 4) >= 2 and opp
  rest <= 2 days. One deviation from N05's code: postponed/canceled rows are not counted as games played.
- F3 = the soft-line `vs_pin` method (`softline/s2_analyze.py`, `s1_build.py`): each `books/circa/<D>.json`;
  slot = `grabbed_at` floored to the 30-min UTC grid; the capture file of exactly that slot, used if its envelope
  time is within 30 min of the slot (it can be up to ~26 min after the grab: Nov 23's was 11 min after); no
  capture at the slot (weekend ~08:05 grabs) -> no F3 that day; Circa total needs equal over and under lines
  (missing price -> -110); Pinnacle totals from events tipping after the capture, both prices, 100-220, first
  event per game; matched among college games within 4 h; a leg counts under its game's ESPN date, once.
- Reproduction (counts only, pre-period): 14 F3 legs on Nov 23-27 and 62 Pinnacle-quoted Circa totals, the
  study's n = 14 and base n = 62. The earlier reading gave 33 legs because it took weekend Pinnacle quotes from
  the previous night (22 legs on Nov 28-29) and rejected Nov 23 (capture after the grab).

### 2026-11-30: warehouse odds follow the game's current home/away; rows carry a capture stamp
**Why:** follow-up to 2026-11-29. ESPN swapped home/away on 56 college games after we captured pregame lines, so
632 `odds_snapshots` pregame rows were mis-signed (spreads, moneylines, spread prices) against `games`, and
graders read a pick's `side` against the final's current home/away. **Options:** (a) team ids on each row,
oriented at read time, would touch ~15 readers and the views; (b) a one-time fix plus swap detection keeps
the one invariant every reader already assumes. **What:** (b) plus a stamp. `odds_snapshots.home_team_id` =
ESPN's home at capture (never changed); values always follow `games.home_team_id`; `upsert_games` and `add_odds`
flip a swapped game's rows (`add_odds` also swaps the `games` row when `odds-snapshot` sees the swap first); a
stamp change stores a row, so the rows date each swap. `deepsports odds-orient` (one-time, writer) stamps legacy
rows and flips those whose ESPN `details` favorite contradicts the spread sign. Model-picks, ensemble and moon
grading read finals in the pick-time orientation (`ensemble_bets.as_made`, `store.home_teams_at`): on the
corrected copy 9 model-pick spread/ML picks sat on games swapped since their run; strong 192-152-5 → 189-155-5,
top unchanged. Not changed: `predictions` (home-view outputs made before a swap) and core-API `opening` rows
whose spread and moneylines name different favorites at neutral sites (81 college openers).

### 2026-11-30: college 1H totals vs the spread: stop (partly priced, not bettable at WH)
**Why:** lead 3 of `2026-11-29-parlay-markets.md` (the 1H share of the total rises with |spread|) had no real
1H lines. The owner approved up to 3,500 credits of his key to check it (2026-11-29). **What:** pre-registered
(`docs/results/2026-11-30-ncaab-1h-preregistration.md`, committed before the pull), then 3,400 credits for
`totals_h1` on 340 seeded-random 2024-25 games (170 |s| < 4, 170 |s| >= 15) at tip - 60 min. Books move the 1H
line with the spread by +0.0037 of the full-game total (WH; actual gap 0.013), so about a quarter is priced, but
big 1H overs + close 1H unders at WH's line and price went 51.9%, ROI -2.9% [-14.0, +8.2] (n = 270) against
WH's -115 1H vig. Decision rule fails on Q2 → no ~10K follow-up pull. Tooling kept: `odds-api-history
event-pull` (historical per-event odds, files only; DATA_SOURCES.md). Results:
`docs/results/2026-11-30-ncaab-1h-results.md`.

### 2026-11-30: shooting luck for college totals: hidden shadow `ncaab-v1.1luck` + `et-v1-luck` (owner-approved 2026-11-29)
**Why:** the parlay form study found recent shooting luck under-corrected before the close and both models chasing
it (miss slope ~-0.06); the owner approved a watch-only shadow like the altitude one, built only if the luck
version is not worse on MAE out of sample in most seasons. **Backtest** (`docs/results/2026-11-30-ncaab-luck-shadow-backtest.md`,
weekly walk-forward 2021-22 .. 2026-27 to date, 2 variants): `luck_tot` lowers total MAE in 4 of 5 full seasons
(pooled -0.004, CI spans 0), moves the miss-vs-luck slope from -0.057 to +0.038 (it over-corrects), and the et-v1
cell at the 21:00 WH line goes -3.7% -> -3.2% ROI (paired +18 u, CI spans 0, one season carries it). Passes the bar,
so built. **What:** `ncaab-v1.1luck` = `ncaab-v1`'s rows, gate, win and margin fits with `luck_tot`
(`analysis/luck_features.py`, the F4 definition in one pass) appended to the total model only; frozen
`models/ncaab_v1_1luck/config.json` pins v1's config by SHA-256. Hidden (`HIDDEN_MODEL_VERSIONS`, so also off the
calendar, cards, glasses and picks), accepted by name only; the scheduled sync predicts it after the altitude shadow,
non-fatal. `et-v1-luck` runs inside `early-totals log` after et-v1-alt, files under `reports/early-totals/luck/`,
fallbacks as et-v1-alt. Choices: (1) its summary line goes to **stderr**, so et-v1's and et-v1-alt's stdout (and
`books-evening.sh`'s `head -1`) are byte-unchanged; the alt golden test's `--no-alt` run now also passes `--no-luck`;
(2) the existing `shooting_luck.py` (F4's pinned port) is untouched; the bulk module reuses its functions and a test
pins bulk == per-game; (3) `luck_tot` only, unshrunk, as backtested. Pre-registration (written and committed before
any live row): `docs/results/2026-11-30-ncaab-luck-shadow-preregistration.md`: paired MAE <= 0 and differing-bet
units >= 0, games through 2027-03-08, no early stop. `ncaab-v1`, et-v1, et-v1-alt and their files are unchanged.

### 2026-12-02: Torvik T-Rank adds no edge to night-before totals; recommend not buying KenPom's API
**Why:** the KenPom API (~$125/yr) is the only clean live tempo/efficiency source this season (cbbdata stops
after 2024-25). **What:** pre-registered test (`docs/results/2026-12-02-torvik-totals-preregistration.md`,
`f1ea690`; Amendment 1 `7ea6f96` before outcomes) of 5 Torvik rules at the 21:00 WH line, 2022-23 to 2024-25,
walk-forward. None pass: Torvik alone -3.8% pooled (loses every season), Torvik as a filter or third model
-6.9% / -8.1% (worse than C0's -4.5%), stacked fits put ~0 weight on it, and its gap to the line has r = -0.02
with the result. Results: `docs/results/2026-12-02-torvik-totals-results.md`. The owner decides the purchase.

### 2026-12-02: extended ratings-edge test: Torvik adds no edge at earlier/softer lines, on spreads, early season or via moves; still don't buy KenPom
**Why:** the first Torvik test was narrow (totals, 21:00 WH); the owner wanted the plausible places tested before
ruling KenPom out. **What:** pre-registered 8 rules + 2 move hypotheses (`docs/results/2026-12-02-ratings-edge-extended-preregistration.md`,
`31d9d60`; Amendment 1 `048b08a` before outcomes: the 15:00 book is WH, else DraftKings, else FanDuel, since WH
quotes only 257 games at 15:00 in 2024-25). 2022-23 to 2024-25, walk-forward. None pass. Torvik is -3.5% at the
15:00 line, -2.2% at the best of 10 books, -3.9% vs ESPN openers (upper bound) and -5.9% / -6.1% on spreads.
Nov-Dec is -3.4%, against both models -2.6% and with the move -1.8% (n 392). Torvik's 15:00 gap predicts ~5% of
the overnight totals move in 2 of 3 seasons (fails), and no spread move. Results:
`docs/results/2026-12-02-ratings-edge-extended-results.md`. Exploratory lead, not about KenPom: the models'
own C0 cell is +0.3% / +1.3% at 15:00 (book / best line) vs -4.5% at 21:00, so line timing may matter more than
ratings. That needs its own pre-registration. The owner decides the purchase.

### 2026-12-02: pre-register a "bet earlier" test of et-v1 (18:00 PT at William Hill vs 21:00); no scoring yet
**Why:** the ratings-edge study found, by looking, that et-v1's cell (C0) does better at the 15:00 lines (+0.3%
book, +1.3% best line) than at the 21:00 WH line (-4.5%). That fits et-v2's momentum finding (the market takes part
of the edge before 21:00), but none of it is significant. **What:** `docs/results/2026-12-02-bet-earlier-preregistration.md`.
- **Bet time:** T = 18:00 PT on D-1 at WH, using The Odds API `williamhill_us` capture.
  - WH is the only book the owner can bet the night before; Circa posts tomorrow's college lines around 07:00 on
    game day.
  - The et-v1 inputs exist from about 14:05 every day.
  - WH's feed quotes about 70% of games (75% of et-v1's bets) at 18:00, but only 4-31% at 15:00.
- **Primary test (H1):** a paired comparison of the same et-v1 picks, qualified at the 18:00 line, graded at
  18:00 vs 21:00. It passes if the line-gain CI is above 0, the paired units are > 0 and n >= 500.
- **H2:** standalone ROI at 18:00.
- **Verdict:** at D = 2027-03-14, with one extension to 2027-04-05 if n < 500. No interim ROI.
- **Audit:** the 2025-26 held-out part is **compromised**. et-v1 was tuned on 2025-26 against the opener, and
  2025-26 C0 outcomes split by the 15:00 -> 21:00 move were seen in the factor scan. So it is descriptive only.
- **Counts only were computed** (`work/bet-earlier-2026-12-02/`).
- **Unchanged:** et-v1 and its 21:00 log.
- **Proposed builds for the owner** (none built): a grading module and CLI; a write-once 18:00 picks log; an 18:00
  data source after the Odds API credits end (renewed key, or an 18:00 OddsPapi Caesars grab). The last is decided
  with the momentum continuation by 2026-12-16.

### 2026-12-03: FanDuel-line college totals for a friend: accepted as a watch-only sheet, not built yet
**Why:** owner's notebook (2026-12-03): use FanDuel's lines for predictions for a friend, college basketball only.
FanDuel is already in the Odds API live capture (`DATA_SOURCES.md`, until 2026-12-24); at the 21:00 PT slot it
quoted 411 of 448 next-day college totals on 2026-11-23 → 2026-12-02 (WH 413, DraftKings 448). So no new source is needed for now.
**What (planned, ROADMAP › Betting research):**
- Same inputs and rule as et-v1 (DS + MB agree, same edge threshold), qualified at **FanDuel's** 21:00 line.
  Labelled `et-v1-fd`. It is a sheet, not a test: it is not part of et-v1's record, changes nothing in et-v1 or its
  21:00 log, and claims no edge (et-v1 has none proven; the 2026-11-19 book split shows a different book's line
  can grade very differently).
- Picks only: side, FanDuel line and price, DS/MB numbers. No stakes, no Kelly, no bet-log rows. ~~The owner passes it
  on by hand; the repo sends nothing to third parties~~ (superseded the same day: a Discord update to a friends'
  channel, entry below; rule 1; stakes never leave the Mac).
- Data after 2026-12-24 is decided with the momentum continuation source by 2026-12-16.
**Alternatives:** WH lines (the friend bets at FanDuel, so WH numbers would mislead); a full forward test
(no reason yet: it would duplicate et-v1 at another book).

### ~~2026-12-03: offense-vs-defense matchup score for college totals: app number, not a model feature~~ (app half reversed the same day by the owner, entry below; "not a model feature" stands)
**Why:** owner's notebook (2026-12-03) asked which. **Team level:** the college total model already has it:
`rt_total` (ridge ratings, offense vs defense), `eff_sum` and `pace_sum` (`analysis/ncaab.py` `TOTAL_FEATURES`), and
the Torvik tests (the two 2026-12-02 entries above) found no edge left once such ratings are in: it is priced in. A new
feature would only re-encode these and would need a pre-registered test against DS + MB at the 21:00 WH line, with
little prior. **Coach level:** no coach data, so it can't be either yet.
**What:** not a model feature. If wanted, show the team-level score in the owner's local web app as context,
built from the inputs the models already use (no new data), labelled "context, not an edge", and never used to
qualify picks. Coach level stays parked until the owner names a source; a model test then needs its own
pre-registration first. Recorded in ROADMAP › Glasses and app and › Features and ratings.
**Alternatives:** model feature (rejected: priced in, frozen models change only through new versions with a
pre-registered test); drop it (the owner finds the number useful for reading games).

### 2026-12-03 (later): owner's answers on the FanDuel sheet, the matchup number and coach data
Owner's answers to the open questions above, relayed from the owner's notebook the same day.
1. **`et-v1-fd` uses FanDuel's night-before line.** The friend bets the night before, so the sheet qualifies at
   FanDuel's 21:00 PT line, as planned. No change to et-v1.
2. **Delivery: a Discord update to a channel for friends** ("its just a discord update"). The owner makes the
   channel. What may be posted there is recorded repo-wide (`../docs/DECISIONS.md` 2026-12-03, friends' channel):
   picks only, a separate webhook kept on the Mac, nothing from `logs/**`. Still not built.
3. **No matchup number in the app** ("nothing needs to be added to the app"). This reverses the app half of the
   matchup entry above. Team offense-vs-defense stays as it is: already in the model's inputs (`rt_total`,
   `eff_sum`, `pace_sum`), priced in, not a new feature.
4. **Coach-level offense/defense: an idea, parked (no data yet).** The owner finds it interesting but didn't know
   what "coach data" meant. It means a table of which head coach ran which team in each season (with mid-season
   changes), so a coach's teams' offense/defense ratings can be followed across seasons and schools. The ratings
   side exists (warehouse box scores, Torvik); the coach-team-season table doesn't. Candidate sources, none checked:
   ESPN's team/coach endpoints (same family as the current ESPN source), Barttorvik team pages, Wikipedia program
   pages; Sports-Reference has it cleanly but its terms limit scraping (owner's OK needed, CLAUDE.md sourcing rule).
   Where it could add anything: early season and after coaching changes, when a team's own ratings are thin (in
   season, team ratings already absorb the coach). **Next step, only on the owner's OK:** a small coverage check
   of one free source (data-engineer, read-only, no warehouse write), then a pre-registered test against DS + MB at
   the 21:00 WH line before any model use (rule 4: only coach info known before tip-off).

### 2026-12-08: December paid Odds API purchase executed; `manifest-pull` and quota stop rules
Owner approved the reviewed plan (`docs/research/2026-12-07-odds-api-credit-plan.md`) on Dec 7: code changes,
pilots and bulk purchases within its caps, the 10-15 min college near-tip window kept, college totals first for the
owner and NBA spreads for the friend.
1. **`odds-api-history manifest-pull`** (new subcommand, `oddsapi_cli.py`): league-wide historical snapshots at
   arbitrary request times from a CSV. Needed because one near-tip snapshot serves every game on that tip time;
   `event-pull` bills per game (~224K credits for the same coverage). Reuses `_run()`, so cache, ledger, reserve
   and caps are the same as `pull`.
2. **Superset cache check** for `pull`/`manifest-pull`: a saved `totals,spreads` file serves a `totals` request,
   so the 49 near-tip times already in the November pull were not bought again.
3. **Quota stop rules** in paid runs (`pull`, `manifest-pull`, `probe`, `event-pull`): exit 1 on missing quota
   headers, a call costing more than planned, or a balance that rises between calls. `probe`'s default reserve
   goes from 0 to 2,000.
Pilots, batch ledger, coverage checks and the output tables: `work/oddsapi-december-2026-12-07/` and
`reports/oddsapi-december-2026/` on the external volume.
