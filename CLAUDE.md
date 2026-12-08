# SportsRLAgent

Repo-wide rules, agents and the project map:
@AGENTS.md

Claude-specific notes:
- Claude loads `CLAUDE.md` files from the start folder upward, and a subfolder's `CLAUDE.md`
  only when it reads files there. When you work in a project, read its `CLAUDE.md` first
  (`DeepSports/CLAUDE.md`, `ManualBets/CLAUDE.md`).
- A root session doesn't see the agents in `DeepSports/.claude/agents` (bettor, calendar-agent).
  Its skills show up only after you work on files under `DeepSports/`, and they assume that
  folder as the working directory. Run `/ensemble-betting` and `/sync-game-calendar` from a
  session started in `DeepSports/`.
- Codex also works in this repo and can't see Claude's memory. Follow "Session handoff" in
  `AGENTS.md`: owner preferences go into `docs/OWNER-PREFERENCES.md` (memory may hold a pointer,
  never the only copy), work in flight into `docs/HANDOFF.md`.
