# RepoGuardian AI

A **local-first** tool that helps you review a Python repository: import it, scan it with static analyzers, inspect the
findings, optionally ask a **local** AI model to explain them, propose fixes as reviewable diffs, draft tests, and export
a report. Everything runs on your computer. No cloud service, paid API, Docker or WSL is needed.

```
Import repository -> Scan -> Inspect findings -> Explain with AI (optional) -> Propose fix -> Review diff
                  -> Suggest tests -> Export report
```

> **Honest status:** this is an early build (v0.1.0). It works end to end on Linux in the tests listed in
> [docs/PHASE_STATUS.md](docs/PHASE_STATUS.md). The Windows scripts, the Bandit integration, the real Ollama
> integration and GitHub downloads have **not** been run against the real thing yet. See
> [docs/LIMITATIONS.md](docs/LIMITATIONS.md) before trusting it. It is not claimed to be production-ready.

## What it does

- **Imports** a ZIP file or a public GitHub repository (downloaded as a ZIP archive; `git` is never used). Archives are
  validated defensively and unpacked into app storage. Your original files are never touched.
- **Scans** Python code with [Ruff](https://docs.astral.sh/ruff/) (errors, pyflakes, bugbear), [Bandit](https://bandit.readthedocs.io/)
  (security, when installed) and three built-in AST heuristics (long function, too many parameters, deep nesting).
  Imported code is **never executed**. The repository's own lint configuration,
  `noqa`/`nosec` comments and folder names cannot hide an imported file; files a tool could not read are listed in the scan
  result. Folders such as `venv` and `node_modules` are not imported at all, and the import summary counts what was skipped.
- **Reviews** findings in a browser UI: filter, search, sort, view the code, and record a review status.
- **Explains** findings with an **optional** local model through [Ollama](https://ollama.com) (default `qwen2.5-coder:1.5b`).
  AI output is validated against a schema, labelled unverified, and the app works fully without it.
- **Proposes fixes** (by AI or by hand) as a full-file replacement shown as a diff, with structural validation. Approving a
  proposal records your decision and enables patch export. It does **not** apply the change and does **not** verify it.
- **Drafts tests** with AI, labelled **"Test generated — not executed."** RepoGuardian never runs them.
- **Exports** reports as JSON or Markdown. PDF is not implemented.
- **Analytics** over the scans stored locally (distributions, trend once you have two scans).

Only **Python** is analysed. Other file types are imported but not analysed.

## Quick start (Windows 10/11)

```powershell
git clone <your-fork-url> RepoGuardian ; cd RepoGuardian
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1     # one-time: venv + dependencies + database
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-backend.ps1
# open http://127.0.0.1:8000/
```

(`-ExecutionPolicy Bypass` applies to that one process only; nothing system-wide is changed.)
Details and troubleshooting: [docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md).
On Linux/macOS: `pip install -r backend/requirements-dev.txt && cd backend && python -m repoguardian.cli serve`.

**Prefer a double-click app?** See [docs/BUILD_EXE.md](docs/BUILD_EXE.md): `scripts\build-exe.ps1` builds `RepoGuardian.exe` and a
one-file installer. **They have not been built yet** (no Windows build machine was available), so there is no `.exe` in this
repository. `Start RepoGuardian.bat` runs the app without building anything (needs Python 3.12+).

Optional AI: install Ollama, then `ollama pull qwen2.5-coder:1.5b`. The model runs on CPU; expect it to be slow on 8 GB RAM.

## Safety model in one paragraph

The server binds to `127.0.0.1` only. Uploaded archives are checked for path traversal, links, special files, zip bombs and
size limits. Analyzers run as separate processes with a scrubbed environment, no shell, a timeout and an output cap. The
Ollama address is fixed by an environment variable and must be on this computer, so source code cannot be redirected to
another host from the UI. See [docs/SECURITY.md](docs/SECURITY.md).

## Documentation

| Doc | Contents |
| --- | --- |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Components, data flow, storage |
| [API](docs/API.md) | Every HTTP endpoint (hand-written; there is no OpenAPI page) |
| [SETUP_WINDOWS](docs/SETUP_WINDOWS.md) | Install, run, troubleshoot |
| [BUILD_EXE](docs/BUILD_EXE.md) | Build the Windows exe and installer (not yet built) |
| [FEATURES](docs/FEATURES.md) | What each screen does and what is not built |
| [SECURITY](docs/SECURITY.md) | Threat model, controls, residual risks |
| [TESTING](docs/TESTING.md) | What was tested, how, and what was not |
| [LIMITATIONS](docs/LIMITATIONS.md) | Deviations from the original spec and known gaps |
| [CHANGELOG](docs/CHANGELOG.md) | Version history |
| [PHASE_STATUS](docs/PHASE_STATUS.md) | Phase-by-phase report with real test results |

## License

MIT, see [LICENSE](LICENSE).
