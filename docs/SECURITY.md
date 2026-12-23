# Security

Found a vulnerability? Please report it privately through **Security > Report a vulnerability** on GitHub, not in a public issue.

RepoGuardian reads code you may not trust, so the design assumes **imported repositories are hostile**. This is a
description of the controls and of what remains your responsibility. The project was reviewed and attacked by an AI assistant
(Claude), see [REVIEW.md](REVIEW.md). That is not a professional security audit.

## Hard rules

- Imported code is **never executed** (no imports, no test runs, no build scripts, no `git` hooks). Analyzers parse text.
- Python files are parsed in a separate process, because a file can crash Python's own parser. A crash costs the scan of that
  one file, which is reported, and never stops the application.
- Nothing is sent over the network except (a) a GitHub archive download you request and (b) prompts to Ollama **on this computer**.
- The API listens on `127.0.0.1` only. There is no authentication because there is no remote access by design.
- AI is optional and its output is never trusted: it is schema-validated, bounded and labelled unverified.

## Archive import (`importers/zip_import.py`)

Two passes: validate all metadata, then stream-extract into a `.partial` directory and rename atomically. Rejected: path
traversal (including backslash forms), absolute and drive-letter paths, symlinks and other special files, encrypted entries,
Windows reserved names (`CON`, `NUL`, `CONIN$`, ...), trailing dot/space names, case-insensitive and Unicode-normalised duplicates,
file/directory conflicts, excess depth or entry count. Limits are enforced on **actual bytes read**, not declared sizes:
50 MB archive, 200 MB expanded, 5 MB per file, 50 000 entries, 10 000 files, depth 20, compression ratio 100 (above a 1 MiB floor).

## GitHub import

Strict parser: `https://github.com/<owner>/<repo>[/tree/<ref>]` only, ASCII only, no credentials, port or query. The archive
comes from `codeload.github.com`; every redirect hop is re-validated; size is capped, and the download stops after 60 s without data
or 30 minutes in total; the result must start with the
ZIP signature and then goes through the same hardened import. Private repositories and tokens are not supported.
The error cases are tested against a local server. A real import from github.com was checked by hand.

## Analyzer execution (`scanner/runner.py`)

Absolute executable path, argument list with `shell=False`, scrubbed environment (no tokens/proxy secrets), `stdin` closed,
timeout, output cap (the process is killed when exceeded), empty temporary working directory. A repository cannot change
its own analysis (tested with the real tools in `tests/test_hostile_repo.py`):

- Ruff runs `--isolated --no-cache --no-respect-gitignore` and gets an explicit file list, so its default excludes
  (`dist`, `.eggs`, ...) do not apply. Bandit gets RepoGuardian's own config, exclude list and `.bandit` replacement.
- `noqa`/`nosec` are ignored.
- Each tool reports which files it read. Missing files are listed, and the scan is then "completed with warnings".
- **Limit:** files in folders skipped at import (`venv`, `.venv`, `node_modules`, `site-packages`, `.git`, `.tox`, caches) and
  files over 5 MB are never scanned. The import summary shows how many were skipped, not which ones.

## API hardening

- `TrustedHost`: only `localhost` and `127.0.0.1` (DNS-rebinding defence).
- CORS allows no other origin unless `REPOGUARDIAN_FRONTEND_ORIGIN` is set.
- Writes require `X-RepoGuardian-Client: 1`, which a cross-site HTML form cannot send (CSRF defence); tested.
- Body limits: 2 MiB JSON; uploads limited to the archive limit + 1 MiB, enforced for chunked bodies too.
- Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and a CSP of
  `default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`
  (no inline scripts). The browser test run recorded zero CSP violations.
- SQL is parameterised; sort columns come from a whitelist. 500 errors hide internals.

## Web UI

All repository-derived text (messages, file names, code, AI output) is inserted with `textContent`/text nodes, never `innerHTML`.
A browser test imports a file containing `<img onerror>` and `<script>` payloads and checks that nothing is created or run.
Links from tool metadata are only made clickable for `http(s)` URLs.

## AI

- The Ollama URL is read from the environment only and must be a loopback address; the client refuses redirects and ignores
  proxy environment variables. It cannot be changed from the UI or API, so source cannot be redirected elsewhere.
- Repository text goes into prompts inside nonce-delimited **UNTRUSTED** blocks with control characters stripped; text is
  bounded and secrets are redacted on a best-effort basis (regex; it will miss some). Models can still be manipulated by
  prompt injection; that is why every AI result needs human review and nothing is applied automatically.
- A regular-expression DoS in the redaction step was found by a test during development and fixed (regression tests added).

## Fix proposals

A proposal replaces one existing file. It is stored with the base file hash, a diff and **structural** checks only
(readable, size, no NUL bytes, changes something, parses as Python, change is bounded). **These checks cannot detect a change
that is valid Python but wrong or destructive**, which is why approval is a human decision, why imported source is never
modified, and why proposals are always labelled "not verified". Approval re-checks against the current file, so stale proposals
cannot be approved. Only approved proposals export a patch.

## Residual risks / your responsibility

- Zero-day bugs in Python's `zipfile`, Ruff or Bandit could be triggered by a malicious archive; keep them updated.
- Another process or user on the same computer can reach `127.0.0.1:<port>`; do not run on a shared machine.
- Data is stored unencrypted in the data directory (repositories may contain secrets). Delete data via Settings when done.
- Bandit is run on RepoGuardian's own code too. Four rules are switched off after reading each place, with the reasons in
  `backend/pyproject.toml`.
- Best-effort secret redaction is not a guarantee. Use only a local model for private code.
- Path length limits and antivirus programs that lock files on Windows have not been tested.
