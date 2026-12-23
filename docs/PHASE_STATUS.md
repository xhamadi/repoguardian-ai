# Phase status

Last verified run: 2026-11-21, Linux, Python 3.13.18, Node 22.23.5, Ruff 0.16.9, Starlette 1.7.0, Chromium via Playwright.
Only results that were actually produced are listed. "Unverified" means written but not run against the real thing.

## Summary

| Phase | Scope | State |
| --- | --- | --- |
| 0 | Environment inspection, plan | Done |
| 1 | Backend foundation, hardened ZIP/GitHub import, SQLite storage, scanner (Ruff, Bandit, AST) | Done. GitHub download and real Bandit **unverified** |
| 2 | Optional local AI (Ollama client, prompts, schemas, explain/ask) | Done against a **stub** server. Real Ollama **unverified** |
| 3 | Fix proposals, validation, approve/reject, patch export | Done |
| 4 | AI test drafts | Done against a stub. Drafts are never executed |
| 5 | Reports (JSON/Markdown), analytics, settings, data controls | Done. PDF **not built** |
| 6 | HTTP API | Done |
| 7 | Web UI, 10 screens | Done, verified in Chromium only |
| 8 | Scripts, docs, CI, GitHub readiness | Files written. PowerShell scripts and CI workflows **never run** |
| 9 | Desktop launcher + Windows exe/installer tooling | Launcher tested on Linux. **The exe and installer have not been built** (no Windows/PyInstaller/Inno Setup here) |

## Verified results (this run)

| Command | Result |
| --- | --- |
| `cd backend && ruff check .` | All checks passed |
| `cd backend && python -m pytest -q` | **392 passed, 1 skipped** (skip: Bandit not installed) |
| `bash e2e/run-e2e.sh` (real server + Chromium, test-only stub model) | **26/26 checks passed** |

Details of the 26 browser checks are in [TESTING.md](TESTING.md). Screenshots were reviewed by eye for the Findings,
Fix Studio, Analytics and mobile screens; this is not an automated visual test.

## What the testing found and fixed during this phase

- Regular-expression DoS in secret redaction (a 68 s test) -> bounded regex plus input bounding, regression tests added.
- Analytics read a closed database connection -> fixed.
- Findings table unreadable at 1360 px (three columns) -> two-area layout below 1560 px.
- Findings and Fix Studio overflowed horizontally on a 390 px phone -> grid tracks fixed.
- Rejected manual edits only showed a short toast -> the failed validation checks are now shown inline.
- Selected list items had poor contrast -> separate "selected" style.

## Incomplete or unverified (do not rely on these)

- **Windows:** `scripts\*.ps1` were written on Linux and never executed (no PowerShell available). Python code paths
  for Windows names/paths are unit-tested on Linux only.
- **Python 3.12** (the spec's version) was never run; development used 3.13.
- **GitHub Actions** workflow `.github/workflows/ci.yml` has never run.
- **Real Ollama / real model quality:** only a test stub was used.
- **Real Bandit:** not installed here; parser tested on fixtures.
- **GitHub download** from github.com: tested against a local stub server only.
- **Accessibility:** no axe or screen-reader audit; only a keyboard/skip-link check and by-design contrast.
- **Performance:** no benchmark on large repositories or 8 GB RAM hardware.
- **Not built:** PDF reports, patch/test execution (nothing is ever "verified"), other languages, scan cancellation,
  persisted chat history, three spec tables (`ai_conversations`, `ai_messages`, `verification_records`).
- No claim of production readiness is made.

## Next steps

0. Build the exe: `scripts\build-exe.ps1` on Windows (or the *Build Windows exe* workflow) and see whether its built-in smoke test passes; see [BUILD_EXE.md](BUILD_EXE.md).
1. Run `scripts\setup.ps1`, `start-backend.ps1`, `run-tests.ps1` on a real Windows 10/11 machine and fix what breaks.
2. Install Ollama and a model; exercise Explain/Fix/Tests for real; install Bandit and re-run the skipped test.
3. Try a real GitHub import of a small public repository.
4. Push to GitHub **only when you decide to** (nothing has been pushed; no git repository was initialised) and watch the first CI run.
