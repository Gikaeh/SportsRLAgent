# HANDOFF.md: repo-wide work board (Claude Code and Codex)

Two coding agents work in this repo and neither sees the other's chat or private memory. This file
and the project state docs are how one picks up where the other stopped. Keep it short: one entry
per piece of work in flight, deleted once it's merged or dropped (git history keeps the record).
How to use it (start, end, mid-task stops): root `AGENTS.md` "Session handoff".

## In flight
<!-- Entry format:
### <short name> (<agent>, updated YYYY-MM-DD)
- Branch / uncommitted: …
- State: …
- Next: …
- Waiting on owner: … (or none)
-->

### December paid Odds API purchase (Claude Code, updated 2026-12-08)
- Branch / uncommitted: committed on `feature/oddsapi-december-and-docs` (PR to `main`). DeepSports:
  `src/deepsports/oddsapi_cli.py` (new `manifest-pull`, superset cache check, quota stop rules, `probe` reserve 2,000),
  `tests/test_oddsapi_history.py` (+6 tests), `docs/{PIPELINE,DATA_SOURCES,ARCHITECTURE,DECISIONS,HANDOFF}.md`.
  Data and scripts on the volume only: `work/oddsapi-december-2026-12-07/`, `reports/oddsapi-december-2026/`.
- State: **done.** All purchases in `DeepSports/docs/research/2026-12-07-odds-api-credit-plan.md` bought and saved
  (95,940 credits = the reviewed ceiling); balance 3,428 = live-capture reserve. Details, coverage and tables:
  DeepSports `docs/HANDOFF.md` ("December Odds API purchase").
- Next: merge the Dec 8 PR (branch `feature/oddsapi-december-and-docs`), then delete this entry.
  Nothing else may spend the owner's key before Dec 24 except the scheduled live capture.
- Waiting on owner: PR review and merge.

### Bet logs kept local (Claude Code, updated 2026-12-08)
- Branch / uncommitted: on `main`, `logs/college_basketball/betting/bets.csv` and `logs/moon/bets.csv` have
  uncommitted rows (Dec 2-8 bets and owner-approved grading edits). Everything else went to `main` through the
  Dec 8 PR (branch `feature/oddsapi-december-and-docs`).
- State: the owner left the public-repo choice to Claude, which kept real stakes off GitHub (the repo is public).
- Next: leave them uncommitted until the owner decides (make the repo private, or stop pushing `logs/**`).
- Waiting on owner: the public-repo decision under "Waiting on the owner" below.

### Friends’ FanDuel sheet (Codex, updated 2026-12-06)
- 2026-12-07: processed 11 screenshots for Dec 8; all archived/imported; 13 WH qualifiers in `/private/tmp/deepsports-preview-20261208`; sent 13 FanDuel qualifiers to friends using the 20:00 capture, receipt `reports/friends-sheet/2026-12-08.0.sent`. Seven Dec 7 singles graded 4-3 with owner approval; moon parlay 99 settled by appended row 101. Owner's Dec 8 13-leg parlay is moon row 102; receipt archived. Appended 13 confirmed straight bets at the same lines; owner confirmed -110 and approved filling their prices and potential profits.
- Branch / uncommitted: main; `DeepSports/src/deepsports/analysis/friends_sheet.py`, `DeepSports/tests/test_friends_sheet.py`, `DeepSports/tools/oddsapi-live.sh`, DeepSports architecture docs/diagram and handoff, root owner preferences and handoff.
- State: on 2026-12-06 processed four SFTP screenshots from `DeepSports/Images/` for Dec 7 WH predictions; archived and imported to the volume. Manually matched NC Central–VCU in the read output. Sent seven screenshot-game qualifiers using 20:30 FanDuel prices to friends' Discord at the owner's request. The scheduled send stays removed; existing module still hardcodes the 21:00 capture. No automatic receipt was created for this manual send.
- Next: on later requests check `DeepSports/Images/`, process screenshots, and send only on request; avoid duplicate Dec 7 delivery. Implement a reusable screenshot-driven on-request workflow if needed. See DeepSports handoff for checks and capture expiry.
- Waiting on owner: future screenshots and prediction request.

## Not in flight (don't pick these up)
- Claude worktrees under `.claude/worktrees/` (`feature/bet-earlier`, `research/ncaab-luck-shadow`,
  `research/ncaab-1h-lines`) and local branches `worktree-agent-*`: leftovers, all merged (checked
  2026-12-06: `worktree-agent-*` are 0 commits ahead of `main`; `feature/bet-earlier` shows 3 commits
  in `git log main..` but `git cherry main feature/bet-earlier` marks all 3 as already in `main`
  under other IDs, via PR #64). Safe to remove when the owner wants a cleanup.
- Old unmerged branches `feature/betdesk-tunnel`, `feature/injury-adjustment`, `pipeline-fixes`: stale.

## Waiting on the owner (repo-wide)
- **The GitHub repo is public** and `logs/**` (real stakes) is on `origin/main`. Make the repo private,
  or stop pushing `logs/**` (and decide whether `docs/OWNER-PREFERENCES.md` may be pushed)? Until then:
  ask before pushing anything under `logs/**`.
- By 2026-12-16: how to keep the bet-earlier and momentum tests going after the Odds API capture
  ends ~2026-12-24 (renew the key, or a cheap 18:00 Caesars/OddsPapi grab). `scheduled-sync.sh`
  sends the Discord reminder.
