# Changelog

## Unreleased

Fixes from the review in [REVIEW.md](REVIEW.md):

- Ruff and Bandit are found inside the virtual environment, so scans work when the app is started with the scripts.
- A repository can no longer hide code through folder names, `.gitignore`, `.bandit` or upper-case `.PY`.
- Scans and reports show how many files each tool analysed and list the ones it could not read. Such a scan is
  "completed with warnings".
- One hostile file no longer switches off the built-in checks for the whole repository.
- Patches are valid for files with form feeds, U+2028, lone CR or a BOM. Browser edits keep the original line ends.
- Archives with too many entries are refused before they are loaded. More Windows device names are refused.
- GitHub downloads may be slow as long as data keeps arriving; a download that is cut off is reported.
- AI: 10-minute default limit, installed models offered in Settings, progress shown, cloud models refused.
- CORS allows no other origin by default. Deeply nested JSON returns 422 instead of 500.
- A file with thousands of findings can no longer push out the findings of other files, cost the Ruff or Bandit results of the whole
  repository, or slow a scan down for minutes.
- A file that crashes Ruff no longer costs the Ruff results of the whole repository.
- Python files are parsed in a separate process, so a crash of Python's parser cannot stop the application.
- A slow start of Ruff or Bandit on a busy computer is no longer remembered as "unavailable" until the next restart.
- Browser checks use an installed Chrome or Edge if Playwright's Chromium is missing.
- Added a small evaluation of the AI explanations, see [evaluation/README.md](../evaluation/README.md).
- Exact package versions are pinned in `backend/requirements-lock.txt`.
- Documentation rewritten from what was observed on Windows. PHASE_STATUS was merged into [TESTING.md](TESTING.md).
- The Overview page no longer prints the word "null" under its heading.
- CI on GitHub: tests on Windows and Linux with Python 3.12, 3.13 and 3.14, browser checks and a dependency audit.
- Tests pass on Windows; a missing Ruff is a test failure instead of a skip.

## 0.1.0 (first build, unreleased)

- Hardened ZIP import and public-GitHub import (download path tested against a stub only).
- Scanning with Ruff, Bandit (optional) and three built-in AST heuristics; inline suppressions and repo config ignored.
- SQLite storage with migrations 001-003.
- Optional local AI (Ollama): explain, ask, propose fix, suggest tests, with schema-validated output.
- Fix proposals with structural validation, diff review, approve/reject and patch export.
- JSON and Markdown reports; analytics; settings; data export/clear/delete.
- Web UI with 10 screens, light/dark themes, responsive layout.
- PowerShell scripts, MIT license.
- Desktop launcher (`repoguardian.launcher`), `Start RepoGuardian.bat`, and tooling to build a Windows exe/installer (PyInstaller + Inno Setup; **the exe itself has not been built**).
- Tests: 392 backend tests and 26 browser checks, run on Linux.
