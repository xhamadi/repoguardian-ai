# Setup on Windows 10/11

> Run and checked on Windows 11 with Python 3.14.6, from a fresh clone in a folder with a space in its name.
> The automated tests also pass on GitHub with Python 3.12 and 3.13. Windows 10 has not been tried.

## Requirements

- Windows 10 or 11. No graphics card, Docker, WSL or administrator rights are needed. 8 GB RAM should be enough without AI; it was tested with 12 GB.
- **Python 3.12 or newer** from python.org (the `py` launcher or PATH is fine).
- Internet access to PyPI during setup only. After that the app runs offline (except GitHub imports, if you use them).
- Optional: [Ollama](https://ollama.com) for local AI. Optional: Node.js 18+ for the browser E2E tests only.

## Install and run

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-backend.ps1       # leave this window open
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-frontend.ps1      # opens http://127.0.0.1:8000/
```

Or double-click `Start RepoGuardian.bat`: the first start runs the setup, later starts open the app directly.

`-ExecutionPolicy Bypass` affects only that PowerShell process. If you prefer, run `python` commands directly:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt -c backend\requirements-lock.txt
cd backend
..\.venv\Scripts\python -m repoguardian.cli migrate
..\.venv\Scripts\python -m repoguardian.cli serve --port 8000
```

There is one server: it serves both the API and the web UI, so `start-frontend.ps1` only opens your browser.

## Optional local AI

Install Ollama and at least one model, and keep Ollama running. **Settings** lists the models you already have; choose one
with a click. The **AI** chip in the top bar shows `ready`, `model missing`, `unavailable` or `off`; click it to re-check.

Tested with `llama3` (8B, a download of about 4.7 GB) on 12 GB RAM without a graphics card: about 73 seconds per answer, and several
minutes for the first one, while the model loads. The default model is the smaller `qwen2.5-coder:1.5b` (about 1 GB). It has not
been tested. Answers are often wrong, see [evaluation](../evaluation/README.md).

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
