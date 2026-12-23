# Testing

> **Latest run, 2026-12-23:** Windows 11, Python 3.14.6, Ruff 0.17.8, Bandit 1.9.4: 431 passed, 4 skipped (symlink rights);
> browser checks 25 of 26. Details in [REVIEW.md](REVIEW.md), "Status after phase 1". The results below are from an older
> Linux build and will be rewritten in phase 3 of [PLAN.md](PLAN.md).

Every result below was produced by actually running the command in the build environment (Linux, Python 3.13.18,
Starlette 1.7.0, Ruff 0.16.9, Chromium via Playwright). Nothing here was run on Windows, on Python 3.12, or in CI.

## Backend (pytest)

```
cd backend ; python -m pytest -q      ->  392 passed, 1 skipped
cd backend ; python -m ruff check .   ->  All checks passed!
```

The skipped test needs Bandit installed (`bandit is not installed in this environment`), so the Bandit analyzer is tested
only against recorded-format fixtures, never against a real Bandit.

| Area | Tests |
| --- | ---: |
| ZIP import hardening (`test_zip_import`) | 42 |
| GitHub URL parser / downloader against a local stub server | 46 / 21 |
| Patch creation and validation | 36 |
| AI client, prompts, schemas (stub Ollama) | 54 |
| HTTP API (Starlette TestClient) | 41 |
| Scanner: runner, normalisation, Ruff (real binary), AST, Bandit parser | 10 / 29 / 11 / 9 / 8 |
| Store, service, review, extras (analytics/settings/reports), CLI | 19 / 14 / 25 / 20 / 3 |
| Launcher (environment setup, port choice, probe) | 5 |

Real binaries used: Ruff. Stubs: Ollama (`tests/stub_ollama.py`, test-only) and a local HTTP server for the GitHub download.
Passing against a stub proves the code handles the documented shape, **not** that a real Ollama or GitHub behaves identically.

## Browser end-to-end (Playwright, `e2e/`)

`e2e/serve_e2e.py` starts the real server on a throw-away data directory (once with the stub model, once with AI
unreachable); `e2e/e2e.js` drives Chromium against it. Run: `bash e2e/run-e2e.sh` (needs `npm i playwright`).
Result: **see PHASE_STATUS.md for the last recorded run (26 checks).** The checks cover: shell and 10 screens; ZIP upload
and bad upload; GitHub URL validation; scan with real Ruff and the AST analyzer (Bandit reported unavailable); filters,
search, detail, review status persistence; hostile repository text rendered inertly; AI explain, fix, diff, approve, patch
export; manual edit; rejected invalid edit; test draft label and export; AI chat; analytics (single scan shows no fake trend,
second scan enables it); report downloads; settings and theme persistence; confirmation dialogs; CSRF refusal; mobile layout
without horizontal scroll; keyboard skip link; no console errors/CSP violations; the AI-unavailable mode.

## Not tested

- Windows, PowerShell scripts, Python 3.12, GitHub Actions workflows.
- **The PyInstaller exe and the Inno Setup installer** were never built. The launcher they package was run on Linux (serves the UI, reuses a running instance, falls back to another port) but never frozen.
- Real Ollama and any real model's behaviour; quality of AI answers.
- Real Bandit; real downloads from github.com.
- Full accessibility audit (no axe/screen-reader run; only the keyboard/skip-link/contrast-by-design basics above).
- Performance with large repositories (limits exist, but no benchmark was run) or on 8 GB RAM hardware.
- Cancelling AI requests server-side ("Stop waiting" only abandons the response in the browser).
