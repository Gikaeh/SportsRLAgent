# CODEX.md: notes for Codex sessions

This repo was built mostly by Claude Code sessions, and Codex now works in it too. The shared rules
are in root `AGENTS.md`, which Codex loads by itself; the shared handoff routine (start/end of a
session) is in its "Session handoff" section. This file covers only what differs for Codex: the
files it doesn't load, Discord, and the Claude parts of the pipeline.

## 1. Files Codex doesn't load by itself
Codex loads `AGENTS.md` from the repo root down to the folder it runs in. Claude loads `CLAUDE.md`
files, which mostly import the `AGENTS.md` next to them. Read these by hand:

| Folder | Codex loads | Read by hand |
|---|---|---|
| root | `AGENTS.md` | `docs/HANDOFF.md` (work board), `docs/OWNER-PREFERENCES.md`, `CLAUDE.md` (diagram conventions) |
| `DeepSports/` | `DeepSports/AGENTS.md` (owned paths, workflows, tools registry; points to `CLAUDE.md`) | **`DeepSports/CLAUDE.md`** (one DuckDB writer, external drive, finish line, key commands) |
| `ManualBets/` | `ManualBets/AGENTS.md` (everything) | nothing: its `CLAUDE.md` only imports it |
| `BetDesk/` | `BetDesk/AGENTS.md` (a pointer only) | **`BetDesk/CLAUDE.md`** (rules + finish line) |

**Claude's agents and skills.** `.claude/agents/*.md` (architect, data-engineer, data-analyst,
frontend-dev, reviewer) and `DeepSports/.claude/skills/*/SKILL.md` are plain Markdown briefs. Codex
can't spawn them, but can follow one as a role checklist (e.g. review your diff against
`reviewer.md` before saying "done"). Don't edit them for Codex; Claude sessions and headless jobs
use them.

**Memory.** Codex's own memories and Claude's (`~/.claude/projects/…/memory/`) are private to each.
Anything the other agent needs goes in the repo: owner preferences in `docs/OWNER-PREFERENCES.md`,
work state in `docs/HANDOFF.md` and the project state docs, reasons in `DECISIONS.md`.

## 2. Discord
- **Automatic:** `~/.codex/config.toml` has
  `notify = ["python3", "~/.claude/tools/notify.py", "--codex"]` (absolute path there). Each
  finished Codex turn posts its last message to the owner's Discord as "Codex". So write final
  messages as phone-readable summaries, and never put secrets or stakes in them. Codex treats
  `notify` as a hook: it runs only after the owner trusts it once ("Hooks need review" → "Trust all
  and continue", recorded as `hooks.state` in the config). After any edit to the notify line, Codex
  asks again.
- **By hand**, when the owner must act (decision, upload, verdict):
  `python3 ~/.claude/tools/notify.py --kind input "Message"` (kinds: `input`, `done`, `blocked`, `info`).
- The webhook comes from `$DISCORD_WEBHOOK_URL` or `~/.claude/discord.env`; never print, copy or commit
  it. `notify.py` is global (all the owner's projects, Claude's hooks, the launchd scripts): keep
  its interface. What may be posted: root `docs/DECISIONS.md` 2026-11-14 item 6; the friends' channel
  (2026-12-03 entry) is authorized only when the owner supplies screenshots and requests predictions;
  the screenshot-driven workflow remains to be implemented.

## 3. Things Codex does differently by default (override them)
- **Attribution:** Codex's built-in instructions add `Co-authored-by: Codex …` to commits and a
  "Generated with Codex" line to PR bodies. The owner's rule wins: none (root `AGENTS.md`, Git). Check
  `git log origin/main..` and the PR body before pushing.
- **Sandbox** (set 2026-12-06 with the owner's OK): `workspace-write` with network access and extra
  writable roots `/Volumes/ExFATStorag/DeepSports` and `~/.cache/uv`. So Discord pings, Odds API and
  `uv` work. Writes elsewhere outside the repo, and probably `gh`/`git push`/`ssh rpi`/`launchctl`,
  still need an approved command. `notify.py` swallows errors and exits 0, so a blocked ping is lost
  silently. Commits and pushes need the owner's ask anyway.

## 4. Claude inside the pipeline
- `deepsports circa read` (`DeepSports/src/deepsports/circa/reader.py`) calls headless `claude -p` on a
  schedule (via `tools/books-evening.sh` and `tools/model-picks-daily.sh`), with the token in
  `~/.config/deepsports/claude-oauth-token`. A failing `circa read` may be an expired token, not a code
  bug. `tools/ensemble-daily.sh` also calls `claude -p` but runs by hand only now. Don't switch either to
  Codex without the owner's OK.
- For big jobs the owner may run a DeepSeek-backed session that writes only in
  `DeepSports/collab/deepseek/` (git-ignored). Re-check its numbers before porting anything.

## 5. Machine facts
- Everything runs on the owner's Mac via launchd (`DeepSports/tools/launchd/`), logs in
  `~/Library/Logs/DeepSports/`. App server on `:8787`; after API changes:
  `launchctl kickstart -k gui/$(id -u)/com.deepsports.serve`. Full list: `DeepSports/docs/PIPELINE.md`.
- One DuckDB writer at a time; the warehouse and big outputs live on `/Volumes/ExFATStorag/DeepSports/`.
- `uv` per project: run it inside `DeepSports/` or `ManualBets/`. No imports across projects.
- Credential files (paths only; never print contents): `~/.config/deepsports/{oddsapi.key,
  oddspapi-key, cbbdata.key, circa-upload-code, claude-oauth-token}`, `~/.claude/discord.env`.
  `DEEPSPORTS_*` env overrides: `DeepSports/docs/PIPELINE.md`.
- Git: remote `origin` = `Gikaeh/SportsRLAgent` (**public**), PRs with `gh`. Branches under
  `.claude/worktrees/` belong to Claude subagents; see `docs/HANDOFF.md` for which are live.

## 6. Finish lines
Rule 5 (verify before "done"): DeepSports `CLAUDE.md` ("Finish line"), ManualBets `AGENTS.md`
("Verify", with its known failures), BetDesk `CLAUDE.md` ("Finish line").
