# Changelog

All notable changes to **Bonobo-mem** are documented in this file.

## [1.0.0] - 2026-12-02

### Added
- Canonical cross-LLM skill (`skills/bonobo-mem/SKILL.md`) supporting `/bonobo-mem`, `/handoff`, `/all-mem-session` (including `/all-men-session`), and `/project-memory`.
- Bounded, deterministic, silent-fail SessionStart indexer (`scripts/bonobo_index.py`) with ANSI stripping, symlink protection, and Claude Code / Codex `--hook --json` output.
- Atomic SHA-256 deduplicated daily pending-snapshot archiver (`scripts/bonobo_daily.py`) with midnight & 12-hour recency guards.
- Cross-platform zero-dependency installer, health checker, and safe uninstaller (`scripts/install.py`) supporting `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, and `~/.cursor/skills`.
- Compatibility alias skills (`handoff`, `all-mem-session`, `project-memory`) and ready-to-use `RECORD` / `HANDOFF` templates.
- Portable verification suite (`tests/test_bonobo.py`) covering syntax, empty/missing dirs, determinism, ANSI stripping, hook JSON, limit clamping, daily dedup, and installer lifecycle.
- English (`README.md`) and Traditional Chinese (`docs/zh-TW/README.md`) documentation plus architectural reference (`docs/ARCHITECTURE.md`).
