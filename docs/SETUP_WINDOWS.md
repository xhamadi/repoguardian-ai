# Setup on Windows 10/11

> The PowerShell scripts were written on Linux and have **not been run on Windows**. The Python code itself is
> cross-platform and its test suite passes on Linux; Windows path handling is covered by unit tests that run on any OS
> (e.g. backslash and drive-letter ZIP entries), but nothing has been exercised on a real Windows machine.

## Requirements

- Windows 10 or 11, 8 GB RAM, CPU only. No Docker, WSL or administrator rights are needed.
- **Python 3.12 or newer** from python.org (the `py` launcher or PATH is fine).
- Internet access to PyPI during setup only. After that the app runs offline (except GitHub imports, if you use them).
- Optional: [Ollama](https://ollama.com) for local AI. Optional: Node.js 18+ for the browser E2E tests only.

## Install and run

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-backend.ps1       # leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-frontend.ps1      # opens http://127.0.0.1:8000/
```

`-ExecutionPolicy Bypass` affects only that PowerShell process. If you prefer, run `python` commands directly:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd backend
..\.venv\Scripts\python -m repoguardian.cli migrate
..\.venv\Scripts\python -m repoguardian.cli serve --port 8000
```

There is one server: it serves both the API and the web UI, so `start-frontend.ps1` only opens your browser.

## Optional local AI

```powershell
ollama pull qwen2.5-coder:1.5b
```

Keep Ollama running. The **AI** chip in the top bar shows `ready`, `model missing`, `unavailable` or `off`; click it to
re-check. On CPU with 8 GB RAM a 1.5B model is usable but slow, and answers are often wrong, so treat them as hints.

## Configuration

Copy `.env.example` to `.env` (optional). Variables are loaded by `start-backend.ps1` into that process only.
See the file for `REPOGUARDIAN_DATA_DIR`, `REPOGUARDIAN_OLLAMA_URL` (must be a loopback address), `REPOGUARDIAN_OLLAMA_MODEL`.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| "running scripts is disabled" | use the `-ExecutionPolicy Bypass` form above (this process only) |
| "Python 3.12 or newer was not found" | install from python.org, reopen PowerShell |
| Page says "The backend is not running" | start `start-backend.ps1` and reload |
| Bandit shows "not installed" in a scan | `.venv\Scripts\python -m pip install bandit` (scans work without it; the result says so) |
| AI chip says "unavailable" | start Ollama; check `REPOGUARDIAN_OLLAMA_URL`; `ollama list` |
| Port in use | `start-backend.ps1 -Port 8010` and open that port |
| Antivirus quarantines an import | the ZIP's files are plain text; exclude the data directory if your AV flags test fixtures |

## Uninstall

Delete the project folder (it contains `.venv` and, by default, `backend\data` with imported copies and the database).
Nothing is installed system-wide.
