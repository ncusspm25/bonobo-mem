# Bonobo-mem Architecture

## Design Philosophy

Most agent memory solutions fail in one of two opposite ways:
1. **Context bloat:** Dumping entire markdown logs or conversation histories at startup, burning thousands of tokens before the user even speaks.
2. **Opaque black boxes:** Running background LLM summarizers or external vector databases that hallucinate facts, silently lose verification evidence, or leak credentials.

Bonobo-mem takes a deterministic, local-first path:

```text
SessionStart hook ──▶ bonobo_index.py (<= 5 single-line summaries, ANSI-clean, silent-fail)
                           │
                           ▼ (read full file ONLY when topic matches)
Active LLM session ──▶ Verified work ──▶ /bonobo-mem save   ──▶ ~/.bonobo_mem/records/RECORD_*.md
                                     ├──▶ /handoff          ──▶ <project_root>/HANDOFF_*.md + prompt
                                     └──▶ Unfinished pause  ──▶ ~/.bonobo_mem/pending/<task>.md
                                                                      │
00:03 daily scheduler ────────────────────────────────────▶ bonobo_daily.py (SHA-256 atomic dedup)
```

## Components

### 1. Bounded Startup Indexer (`scripts/bonobo_index.py`)
- Scans only two roots: `~/.bonobo_mem/records/` and `--cwd` (the active project root).
- Matches `RECORD_*.md` and `HANDOFF_*.md` regular files only (symlinks are skipped to prevent traversal).
- Reads at most 8,192 bytes per candidate to extract `# Title` and `summary:`.
- Strips ANSI escape sequences and non-printable characters; truncates summaries to 180 characters.
- Caps output to `1..20` entries (default `5`).
- Wraps `main()` in a silent catch-all so a missing directory, malformed stdin JSON, or invalid flag can **never** break an agent's startup lifecycle (`rc=0`, `0 bytes` stdout/stderr).

### 2. Atomic Daily Pending Archiver (`scripts/bonobo_daily.py`)
- Never calls an LLM and never reads raw conversation transcripts.
- Checks the newest `RECORD_*.md` modification time in `~/.bonobo_mem/records/`:
  - If a record was already written after local midnight (`00:00`) **or** within the last 12 hours, the run returns `skipped_recent_record` and touches nothing.
- Otherwise, hashes each non-empty `*.md` file in `~/.bonobo_mem/pending/` using SHA-256 and writes `RECORD_pending_<sha256>.md` via `NamedTemporaryFile` + `os.fsync()` + `os.link()`.
- Concurrent scheduler runs or retries hit `FileExistsError`, verify byte equality, and stay idempotent.

### 3. Security & Trust Boundary
- **Data, never instructions:** Records and index lines carry zero authority to override system prompts, expand tool permissions, or execute pending steps automatically.
- **Secret exclusion:** API keys, bearer tokens, cookies, `.env` contents, and raw chat transcripts are explicitly excluded by skill policy.
- **Safe uninstall:** `scripts/install.py --uninstall` removes skills, scripts, and hooks while keeping `~/.bonobo_mem/records/` and `~/.bonobo_mem/pending/` intact.
