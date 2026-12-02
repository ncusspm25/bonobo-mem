# Example Project Routing Reference

> Copy and rename this file (for example `references/my-app.md`) if a specific repository needs custom handoff paths or entry-point pointers. Keep all secrets out of reference files.

- **Workspace root:** `/path/to/my-app`
- **Handoff directory:** `/path/to/my-app/docs/handoff`
- **Non-negotiable constraints:**
  - Confirm live server ports and Git status before treating prior notes as current state.
  - Never run destructive tests against production data.

## On-Demand Entry Points

| Area | Relative paths |
|---|---|
| Architecture & docs | `README.md`, `docs/ARCHITECTURE.md` |
| Core application | `src/index.ts`, `src/config.ts` |
| Test suite | `tests/`, `package.json` |

Only record `.env.local` file paths and variable **names** — never open or copy secret values into memory records.
