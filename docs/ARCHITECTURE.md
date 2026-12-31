# Architecture

```
Browser (static HTML/CSS/ES modules, no build step)
   |  HTTP, same origin, JSON  (+ X-RepoGuardian-Client header on writes)
   v
Starlette app  (backend/repoguardian/api/main.py)   <- also serves /frontend as static files
   |  thin handlers: validate input, call one service method, map errors to a single JSON shape
   v
RepoGuardianService (services.py)  +  ReviewService (review.py)
   |            |              |                |
   v            v              v                v
importers/   scanner/        ai/              storage/ (sqlite3, numbered SQL migrations)
zip + github runners +      Ollama client     reports.py, patching.py
             analyzers      + agents + prompts
```

## Layers

- **api/main.py** - routes, security middleware (trusted host, CORS, client header, body limits, response headers), one
  error shape: `{"error": {"code", "message", "details?"}}`. 500 responses never include internals.
- **services.py** - import, scan orchestration (one scan at a time via a semaphore), settings, analytics, system status.
- **review.py** - findings detail, AI explain/ask/propose/suggest, proposals (create, approve/reject, patch export),
  test suggestions, report assembly and Markdown rendering.
- **importers/** - `zip_import.py` (two-pass validated extraction), `github_url.py` (strict parser),
  `github_download.py` (streamed download from codeload.github.com with per-hop redirect checks).
- **scanner/** - `runner.py` runs an external tool safely; `ruff_analyzer.py`, `bandit_analyzer.py` wrap tools;
  `ast_analyzer.py` is built in; `parsing.py` parses Python files in a child process, because a hostile file can crash
  Python's parser; `normalize.py` maps tool output to one `Finding` shape and a severity with a recorded basis.
- **ai/** - `client.py` (loopback-only Ollama client), `prompts.py` (untrusted-text fencing, redaction, bounds),
  `schemas.py` (Pydantic output contracts), `agents.py` (explain / ask / plan_fix / design_tests).
- **patching.py** - diff creation and the structural validation of proposals.
- **reports.py** - JSON report and Markdown rendering (escapes untrusted text). The "review summary" is deterministic
  code, not a model.
- **storage/store.py** - all SQL, parameterised, sort columns whitelisted, `foreign_keys=ON`, WAL.

## Data on disk (`REPOGUARDIAN_DATA_DIR`, default `backend/data`)

```
repoguardian.sqlite3        metadata, findings, explanations, proposals, test drafts, settings
repos/<repo-id>/src/        the unpacked copy of an imported repository (never executed)
tmp/                        in-flight uploads/downloads; cleaned at startup
```

### Tables (migrations 001-003)

`repositories`, `repository_files`, `scans`, `findings`, `finding_explanations`, `fix_proposals`, `test_suggestions`,
`application_settings`, plus a migrations bookkeeping table. The original spec also listed `ai_conversations`,
`ai_messages` and `verification_records`; **they were not created** (chat history is kept in the browser page only, and
nothing is ever verified by execution).

## Scan flow

1. `POST /scans` -> service takes the scan slot (a second concurrent scan gets `409 scan_in_progress`).
2. Python files are enumerated from the stored copy (symlinks and ignored directories skipped).
3. Each analyzer runs and returns findings or a status (`ok`, `unavailable`, `failed`, `timeout`). A missing analyzer is
   reported in the result, never hidden.
4. Findings are normalised, capped (`max_findings`, shared fairly between the files), stored, and the scan status is `completed` or
   `completed_with_warnings`.

## Why Starlette and the standard library

The first version was built without network access, so FastAPI, SQLAlchemy, Alembic and httpx could not be installed. The
code uses Starlette (HTTP and static files), Pydantic (validation), `sqlite3` with hand-written migrations, and `urllib` for the
two outbound clients. This was kept: a tool that reads hostile input is easier to audit with few dependencies. See
[LIMITATIONS](LIMITATIONS.md).
