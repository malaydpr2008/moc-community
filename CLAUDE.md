# CLAUDE.md

@AGENTS.md

## Claude Code only

- Shared project rules belong in `AGENTS.md`, so Antigravity gets them too. Keep this file for Claude Code specifics.
- The Spec Kit skills are in `.claude/skills/`. Run them as `/speckit-plan`, `/speckit-implement` and so on.
- Their setup scripts are PowerShell (`.specify/scripts/powershell/*.ps1`); run those with the PowerShell tool. Run `just`
  recipes and `scripts/*.sh` with Bash.
- The API and web checks don't depend on each other. Run them at the same time rather than one after the other.
