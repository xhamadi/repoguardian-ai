# Testing

Everything on this page was run and observed. What was not run is listed at the end.

**Last run:** 2026-12-31 (the scripts in a fresh clone: 2026-12-23), Windows 11 Home (10.0.22631), 12 GB RAM, Python 3.14.6, Ruff 0.17.8, Bandit 1.9.4,
Starlette 1.11.2, Chrome 159. Exact package versions: [requirements-lock.txt](../backend/requirements-lock.txt).

| Check | Result |
| --- | --- |
| `ruff check` on the backend | Clean |
| Backend tests (`pytest`) | 467 passed, 0 failed, 4 skipped |
| Browser checks (`e2e/`) | 30 of 30 |
| Coverage of `backend/repoguardian`, lines and branches | 93% |
| `pip-audit` on the pinned versions | No known vulnerabilities |
| `setup.ps1`, `start-backend.ps1`, `start-frontend.ps1`, `Start RepoGuardian.bat` in a fresh clone, path with a space | Work |

The 4 skipped tests need the right to create symbolic links, which Windows does not give to normal users. They run on
Linux in CI.

## On GitHub: Linux, and Python 3.12 and 3.13

[CI run of 2026-12-23](https://github.com/xhamadi/repoguardian-ai/actions/runs/51419440602), commit `1155662`, all nine jobs passed:

| Job | Python 3.12 | Python 3.13 | Python 3.14 |
| --- | --- | --- | --- |
| Backend tests, Windows | Passed | Passed | Passed |
| Backend tests, Linux (Ubuntu) | Passed | Passed | Passed |

| Job, on Linux | Result |
| --- | --- |
| Browser checks, Chromium | Passed |
| Ruff, and Bandit on RepoGuardian's own code | Passed |
| `pip-audit` | Passed |

A skipped test fails the job on Linux, so the 4 symbolic link tests did run and pass there. On Windows only those 4 may be skipped.
The two runs before this one failed on Linux because of a mistake in one test, see [REVIEW.md](REVIEW.md).

## Run them yourself

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tests.ps1         # Ruff + pytest, about 4 minutes
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tests.ps1 -E2E    # also the browser checks
```

The browser checks need Node.js and the `playwright` package. They use Playwright's Chromium, or an installed Chrome or
Edge if Chromium is missing. Do not run a local AI model at the same time: on 12 GB RAM the tests then time out.

## What is real and what is simulated

| Part | In the automated tests | Also checked by hand with the real thing |
| --- | --- | --- |
| Ruff, Bandit | Real programs. A missing Ruff is a failure, not a skip | Yes |
| `git apply` on exported patches | Real `git` | |
| Browser | Real Chrome against the real server | |
| Ollama | A small stub server (`tests/stub_ollama.py`) | Yes: `llama3`, 20 explanations, see [evaluation](../evaluation/README.md) |
| GitHub download | A local HTTP server | Yes: `pallets/itsdangerous` imported from github.com |

A test against a stub shows that the code handles the expected format. It does not show that the real service behaves the same.

## Tests for the security claims

`tests/test_hostile_repo.py` builds repositories that attack the tool and sends them through import and scan with real
Ruff and Bandit:

- **Hiding code:** 22 hiding places such as `.eggs/`, `dist/`, `.gitignore`, `.bandit`, `noqa` comments and `A.PY`.
- **Running code:** files such as `setup.py`, `conftest.py` and a fake `bandit.py` that write a marker if they are ever executed.
- **Crashing the tools:** deeply nested code in seven shapes. Only the file concerned may be lost, and it must be named.

`tests/test_zip_import.py` covers path traversal, links, reserved names, duplicates and zip bombs.
`tests/test_github_url.py` and `test_github_import.py` cover hostile addresses, redirects and cut-off downloads.

The regression tests were also run against older versions of the code, where they fail as they should.
Exception: the download-time tests need a setting that the old code did not have.

## Problems the tests found

- Python's own parser can crash the whole process. Parsing now runs in a separate process.
- One deeply nested file made Ruff crash, and all its results were lost. Only that file is left out now.
- A regular expression for hiding secrets took 68 seconds on crafted input. Expression and input are now bounded.

The full list is in [REVIEW.md](REVIEW.md).

## Not tested

- macOS. On Linux only the automated tests were run: no daily use, no real AI model, no real GitHub import.
- Python 3.12 and 3.13 outside the automated tests.
- The Windows `.exe` and the installer. They have never been built.
- AI fix proposals and AI test drafts with a real model, and any model other than `llama3`.
- Firefox and Safari, screen readers, and very large repositories.
