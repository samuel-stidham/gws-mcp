# gws-mcp

Minimal Google Workspace MCP server for Claude Code. Thirteen tools
across Gmail, Drive, Docs, Sheets, and Calendar, for exactly two
fixed accounts (aliases `personal` and `professional`). Python 3.12,
FastMCP over stdio, plain httpx against Google REST endpoints. It
replaces workspace-mcp, whose same-service surface cost roughly
28,000 schema tokens against this server's roughly 1,750.

This file is the single source of truth for every AI agent working in
this repo. The root `CLAUDE.md` and `AGENTS.md`, plus the entries
under `.cursor/rules/`, `.github/copilot-instructions.md`, and
`.agents/rules/`, are thin pointers here. Change agent guidance in
this file only. Never restate it in a pointer file.

## Tooling

- `uv` runs everything: `uv sync`, `uv run pytest`, `uv run gws-mcp`.
- `direnv` loads `.envrc` (never committed): the two account emails
  and the OAuth client credentials, pulled from safetybox.
- `uv run python scripts/measure_schema.py` measures the advertised
  tool schema in approximate tokens.
- `uv run python scripts/smoke.py` is the only check that touches
  live Google APIs. Run it by hand, never in CI.

## Conventions

- Conventional commits, lowercase, imperative mood, for example
  `feat(calendar): add calendar_event_create tool`.
- The schema budget is a hard ceiling: 2,000 tokens for the full tool
  list, enforced by `tests/test_meta.py`. Keep docstrings to one
  line, return plain strings, and prefer sentinel defaults (`""`,
  `-1`) over `| None` unions that bloat the schema.
- The advertised tool list is pinned in `tests/test_protocol.py`.
  Adding a tool means updating that contract, the count in
  `test_meta.py`, the README table, and re-measuring the schema.
- Tests fake every Google endpoint with respx. Never add a test that
  reaches the network.

## Gotchas

- stdio transport: stdout belongs to the MCP protocol. All logging
  goes to stderr. One stray `print` breaks the server, and a test
  enforces a clean import.
- A scope added to `SCOPES` in `config.py` never reaches an
  already-stored grant. Each alias must re-run `gws-mcp-auth`,
  otherwise the new tool fails with an insufficient-scope 403.
- `~/.local/share/gws-mcp/tokens.db` holds refresh tokens carrying
  the full restricted `drive` scope. Never print, copy, or commit it.
- No tool may permanently delete anything. Trashing is the designed
  ceiling of destructiveness. Keep it that way.
- `sheets_write` uses `USER_ENTERED`, so a value starting with `=`
  becomes a live formula. Never write untrusted text to sheets
  verbatim.
- The OAuth app is unverified on purpose and serves only the owner's
  two accounts. Do not try to "fix" the unverified-app warning.

## Local planning workspace

`projects/` is gitignored and stays on this machine. It holds private
planning documents unrelated to this codebase. When a task concerns
those plans, read `projects/CLAUDE.md` first and treat it as
authoritative. Never reference the contents of `projects/` in any
committed file, including the README.
