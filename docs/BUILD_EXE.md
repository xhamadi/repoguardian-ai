# Building and installing the Windows exe

> **Status: not built or run.** The exe, the installer and these scripts could not be produced in the environment this
> project was developed in (Linux, no PyInstaller, no Inno Setup, no Windows). What exists is the tooling to build them,
> plus the launcher they package, which was tested on Linux only. Treat the first build on your laptop as the real test.
> `build-exe.ps1` ends with a smoke test of the exe it just built, so a broken bundle fails loudly instead of silently.

## What you get

| Output | What it is |
| --- | --- |
| `dist\RepoGuardian\RepoGuardian.exe` | Portable build. Copy the whole `RepoGuardian` folder anywhere and double-click the exe. Needs no Python. |
| `dist\RepoGuardian-AI-Setup-0.1.0.exe` | Normal Windows installer (Start menu entry, optional desktop shortcut, uninstaller). Installs for the current user only, no administrator rights. Needs Inno Setup 6 at build time. |

Double-clicking the exe opens a console window (the server) and your browser at `http://127.0.0.1:8000/`. **Close the console window to stop RepoGuardian.**
If it is already running, launching again just opens the browser. If port 8000 is taken it uses the next free one.

## Three ways to get it running

### A. Build it on your laptop (needs Python 3.12+ once)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-exe.ps1
```

Add `-SkipInstaller` to build only the portable folder. For the installer, first run `winget install JRSoftware.InnoSetup`.

### B. Build it on GitHub (no Python on your laptop)

Push this repository to **your own** GitHub account (nothing was pushed for you), open the **Actions** tab, choose
**Build Windows exe**, press **Run workflow**, then download the `RepoGuardian-windows` artifact (installer + portable zip).
The workflow has never run, so expect to fix a thing or two.

### C. No exe: double-click `Start RepoGuardian.bat`

Needs Python 3.12+ installed. The first launch creates `.venv` and installs dependencies (internet needed), later launches start immediately.

## What is and is not inside the exe

- Bundled: the app, the web UI, database migrations, **Ruff**.
- **Not bundled: Bandit.** Scans will report Bandit as unavailable (they still run Ruff and the built-in checks).
- **Not bundled: Ollama / any AI model.** AI stays optional: install Ollama separately and `ollama pull qwen2.5-coder:1.5b`.
- Your data lives in `%LOCALAPPDATA%\RepoGuardianAI\data` (override with `REPOGUARDIAN_DATA_DIR`). Uninstalling removes the
  program but **keeps that folder**; delete it yourself (or use Settings > Delete all repositories first) to wipe your data.

## Expect these warnings

- **Windows SmartScreen** ("Windows protected your PC") will appear because the exe is **not code-signed**. Choose *More info*
  then *Run anyway* only if you built it yourself or trust where it came from. Signing needs a paid certificate.
- **Antivirus false positives** are common for PyInstaller programs. If your antivirus quarantines it, building it yourself
  (option A) and adding an exclusion for the `dist` folder is the usual fix.
- The exe is large (roughly 50-100 MB; this is an estimate, not a measurement) because it carries its own Python.

## If the build or the exe fails

1. Run `dist\RepoGuardian\RepoGuardian.exe` from a PowerShell window so the error stays visible.
2. A `ModuleNotFoundError` means PyInstaller missed a dynamically imported module: add `--hidden-import <name>` in `scripts\build-exe.ps1` and rebuild.
3. "bundled Ruff was not found" means `ruff.exe` was not in `.venv\Scripts`; re-run `scripts\setup.ps1`.
