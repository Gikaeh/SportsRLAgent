# OWNER-PREFERENCES.md: how the owner wants things done

The owner's standing preferences, for every agent (Claude Code, Codex, DeepSeek briefs). This is
the one home for them: an agent's private memory may hold a pointer here, never the only copy.
When the owner states a new lasting preference, add it here in the same session with the date and
the owner's words where useful; when one changes, strike the old line through. If a private memory
and this file disagree, this file wins. Hard rules (non-negotiables, git, boundary) stay in root
`AGENTS.md` and are not repeated here.

## Working style
- **The owner runs no commands** (2026-12-02). Never leave a "run X by hand" step. Recurring steps go
  into the launchd scripts (`DeepSports/tools/scheduled-sync.sh`, `oddsapi-live.sh`,
  `books-evening.sh`, `model-picks-daily.sh`). Owner decisions get a Discord ping
  (`python3 ~/.claude/tools/notify.py --kind info "..."`; `--kind input` when a reply is needed) or a one-time dated reminder in a scheduled
  script (example: the bet-earlier verdict in `scheduled-sync.sh`).
- **Replies:** a few phone-readable lines (final messages reach Discord). Say plainly what was
  verified and what wasn't.
- **Basketball only** (NBA + NCAA men's D1, 2026-11-10). Don't bring up hockey or baseball.
- **Local web app first** (2026-11-23): the owner only uses `DeepSports/web` on home Wi-Fi; BetDesk
  isn't in use. Owner-facing UI goes there first (root `docs/DECISIONS.md` 2026-12-06).

## Git
- **No AI attribution** in commits or PRs (2026-11-09): no `Co-Authored-By` AI lines, no "Generated
  with…" footers, no session links. Check unpushed commits before pushing.
- **Data rides along** (2026-11-10): routine data (new `logs/**` rows, odds snapshots, grades) gets no
  PR of its own; it goes in with the next real PR. The owner OK'd pushing `logs/**` (2026-11-22),
  but the GitHub repo turned out to be **public** (found 2026-12-06): until the owner decides
  (`docs/HANDOFF.md`), ask before pushing `logs/**`. Never quote stakes anywhere else.
- Never commit a stray `DeepSports/uv.lock` downgrade or `.serena/` local config.

## Betting work

- **Research focus** (2026-12-07): the owner tracks men's college basketball and their friend tracks NBA. Prioritize college in shared odds research and give NBA a useful allocation of its own.
- **SFTP screenshots** (2026-12-06): the owner sometimes puts prediction screenshots in `DeepSports/Images/` and asks for predictions. Read them, then move the originals to the appropriate dated screenshot archive on the attached DeepSports volume; preserve the image files and keep the inbox ready for future uploads.
- **Friends' FanDuel sheet** (2026-12-06): send qualifying college totals with model predictions and FanDuel lines to a separate friends' Discord webhook only when the owner sends screenshots and asks for predictions; no scheduled sends, personal bets or stakes.
- **All qualifiers** (2026-12-06): show and send every qualifying prediction, not just five; the top five may be labeled. This replaces the previous five-pick presentation limit.
- **Use everything:** any pick or analysis uses DeepSports *and* ManualBets plus fresh Odds API
  lines when they help (root `AGENTS.md`). Report `x-requests-remaining`.
- **Keys** (never print them): shared repo key in ManualBets' `odd_scraping.py` (read it from the
  scraper at runtime; never print a URL that carries it). Owner's own paid key
  `~/.config/deepsports/oddsapi.key` (plan ends ~2026-12-23). December's credits were spent on the
  approved historical purchase (2026-12-08); the balance is the live capture's reserve, so no other
  paid pull on it without the owner's OK. Historical/backfill pulls use the owner's
  key, never the shared one. OddsPapi key
  `~/.config/deepsports/oddspapi-key`. New keys go in files or env vars, never code.
- **Tomorrow's picks = et-v1 only** (2026-11-17): night-before college totals
  (`deepsports early-totals log`; rule in `DeepSports/docs/results/2026-11-15-early-totals-preregistration.md`),
  presented as a forward test with no proven edge; quote the live record, not the backtest. Preview before the 21:00 official run with `--out-dir <scratch>` so
  `reports/early-totals/bets.jsonl` isn't touched. Lotto preview:
  `moon lotto --et-bets <preview>/bets.jsonl --dry-run`. The owner may upload WH screenshots early
  (~16:00) for an earlier preview; those lines also become the 21:00 official lines.
- **Books** (2026-11-19): William Hill is the main book, Circa the second. A game is a pick only if it
  qualifies at WH's line (DS and MB agree, avg 4+ pts past WH's number); list Circa-only qualifiers
  as skipped. Circa gets small stakes, only for WH-qualifiers where Circa's line is better. Label the
  book on every pick line, text/iMessage versions too. Revisit the rule at ~100 bets. The owner often
  adds a college parlay: suggest legs from the WH table. Show all qualifiers, with the top five labeled
  when useful (owner update 2026-12-06).
- **Every game listed** (2026-11-23): team names as the book's app shows them (from the WH lines files
  under `/Volumes/ExFATStorag/DeepSports/williamhill/lines/`), tip time in PT, sorted by time. If a game
  has no screenshot line, say so and give the full school name.
- **Already bet** (2026-11-29): before listing picks, check `logs/college_basketball/betting/bets.csv`
  and `logs/moon/bets.csv` for open rows on the same games; mark them "ALREADY BET (line, time)" and
  show any line change.
- **Line moves:** the rule in root `AGENTS.md` ("Reading line moves"); side, old line and new line in
  every row.
- **"Check cashouts"** = `cd DeepSports && uv run python tools/cashout.py` (`--all` adds first halves).
  Reply with P(win) and fair value per bet as a share of the payout (no stakes); take WH's offer only
  if it beats fair value.
  Heuristic, not backtested.
- **Bet logs:** append-only; an in-place edit (e.g. filling `result`) only with the owner's OK for that
  specific change, logged in `docs/DECISIONS.md`. OK'd edits aren't violations; don't flag them.

## Machines
- **Raspberry Pi** (`ssh rpi`): fetches nba.com data the Mac's VPN blocks. Stay inside
  `~/SportsRLAgent` there (tools live in `~/SportsRLAgent/.tools`, `. .tools/env.sh`; see
  `DeepSports/docs/PIPELINE.md` "Raspberry Pi helper"); ask before touching anything else on the Pi.
