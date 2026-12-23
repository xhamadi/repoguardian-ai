# CLAUDE.md

RepoGuardian AI is a local-first review tool for Python repositories: import (ZIP or public GitHub), scan (Ruff,
Bandit, built-in AST checks), review findings, optional explanations from a local Ollama model, fix proposals as
diffs, reports. It is a public portfolio project for Master's applications.

## Rules for every session

1. **Be honest about what is tested and what is not.** Separate "I ran it and saw X" from "it should work".
   Say which OS, Python version and tool versions a result comes from.
2. **Never claim something works without running it.** If a check fails or was skipped, say so and show the output.
   Do not keep old test numbers in the docs without running the tests again.
3. **Never read or print `.env`.** `.env.example` is fine. Never commit secrets, `.venv/` or `backend/data/`.
4. **Only free tools.** No paid APIs, paid services or paid tiers.
5. **The internet connection is very slow.** Ask before any big download (browsers, AI models, large packages) and
   give the approximate size. Never run `ollama pull` without asking.
6. **Ask before installing system software.** Python packages belong in the project's `.venv`, not system-wide.
7. **Never push, publish or create a remote unless asked to in that session.**

## Commands (Windows, PowerShell, from the repository root)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1           # creates .venv, installs packages
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tests.ps1       # Ruff + pytest
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-backend.ps1   # http://127.0.0.1:8000/
```

## Layout

- `backend/repoguardian/`: application code (`importers`, `scanner`, `ai`, `storage`, `api`); tests in `backend/tests/`
- `frontend/`: plain HTML, CSS and ES modules, no build step
- `e2e/`: Playwright browser checks (needs Node.js and Playwright, not installed by setup)
- `docs/REVIEW.md`: known problems, ranked. `docs/PLAN.md`: what to do next. Read both before changing code.

## Project rules

- Imported repositories are hostile input. Never execute, import or install anything from them.
- Repository text goes into the page only as text, never through `innerHTML`.
- The server binds to `127.0.0.1` only, and the Ollama address must stay loopback-only.
- A security claim in the README or docs needs a test that proves it.
- Git identity is set for this repository only: Hammad Hassan, GitHub noreply address. Do not change it.
