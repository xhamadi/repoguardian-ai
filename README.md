# RepoGuardian AI

> Reviews a Python repository you do not trust, on your own computer: it scans the code without ever running it, lets you
> decide on every finding, and can ask a local AI model for explanations.

[![CI](https://github.com/xhamadi/repoguardian-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/xhamadi/repoguardian-ai/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Showcase:** [xhamadi.github.io/repoguardian-ai](https://xhamadi.github.io/repoguardian-ai/): a demo video, an example report,
screenshots and the security design. The showcase is a static site; the tool itself runs [on your own computer](#run-it-locally).

![Demo: a GitHub repository is imported and scanned, a finding is explained by a local model, a fix is reviewed and approved](docs/demo.gif)

*A real review of the public repository [Bottle](https://github.com/bottlepy/bottle) (MIT). The wait for the model is shown faster than it was.*

## The problem

You found a useful Python project, or somebody sent you one. Before you use it, you want to know what is in it. Three things
make that harder than it should be:

- **The repository can work against you.** Many tools obey settings inside the project they check. A folder name, a `.gitignore`
  entry or a `# nosec` comment is enough to hide code from them.
- **Scanner output is a flat list.** Real bugs, style remarks and false alarms look the same.
- **AI assistants usually run in the cloud.** For private or client code, sending it away is often not allowed.

## What RepoGuardian does

1. **Imports** a ZIP file or a public GitHub repository into its own storage. Hostile archives are refused.
2. **Scans** the Python code with [Ruff](https://docs.astral.sh/ruff/), [Bandit](https://bandit.readthedocs.io/) and three
   built-in structure checks. The repository's own settings cannot hide an imported file, and files a tool could not read are listed.
3. **Shows** the findings with their code. You filter, search and decide: confirmed, false positive, accepted risk or fixed.
4. **Explains** a finding with a local [Ollama](https://ollama.com) model, if you want. Every answer is marked as unverified.
5. **Proposes fixes** as a diff, written by you or by the model. You approve or reject; an approved fix is exported as a patch.
   Your files are never changed.
6. **Reports** as Markdown or JSON, and shows statistics over your scans.

It works fully without AI. It only analyses Python.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/findings-dark.png">
  <img src="docs/images/findings.png" alt="Findings Explorer: filters, a list of findings and the code of the selected finding">
</picture>

*Findings are hints from the tools, not confirmed vulnerabilities in Bottle.*

## How it works

```mermaid
flowchart LR
    Z([ZIP file]) --> I
    G([Public GitHub<br/>repository]) --> I
    I[Import<br/>checks every entry,<br/>never runs code] --> S
    subgraph S [Scan, separate processes]
        direction TB
        R[Ruff]
        B[Bandit]
        A[Structure checks]
    end
    S --> D[(SQLite<br/>findings)]
    D --> U[Review in the browser<br/>127.0.0.1 only]
    U --> H{Your decision}
    H --> P([Patch or report])
    U -. redacted excerpt .-> O{{Ollama<br/>local model}}
    O -. checked JSON,<br/>marked unverified .-> U
```

Python with Starlette, Pydantic and SQLite. The interface is plain HTML, CSS and JavaScript without a build step or npm packages.
More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

Measured on 2026-12-23 on a Windows 11 laptop with Python 3.14.6.

| What | Result | Evidence |
| --- | --- | --- |
| Backend tests | 467 passed, 4 skipped (symbolic links need extra rights on Windows) | [TESTING](docs/TESTING.md) |
| Same tests on GitHub, Windows and Linux, Python 3.12, 3.13 and 3.14 | All passed, none skipped on Linux | [CI run](https://github.com/xhamadi/repoguardian-ai/actions/runs/51419440602) |
| Browser checks in Chrome | 30 of 30 | [TESTING](docs/TESTING.md) |
| Coverage, lines and branches | 93% | [TESTING](docs/TESTING.md) |
| Places tried to hide code from the scanners | 22, none worked after the fixes | [REVIEW](docs/REVIEW.md) |
| AI diagnoses, `llama3` on 20 findings | 11 correct, 4 partly correct, 5 wrong | [evaluation](evaluation/README.md) |
| AI fixes, same findings | 12 correct, 3 partly correct, 5 wrong | [evaluation](evaluation/README.md) |

**What the AI numbers mean:** the model explains well-known problems correctly, but it called every false alarm dangerous.
Its answer is no evidence that a finding is real. This is why nothing it writes takes effect without your decision.
The check is small, and an AI assistant wrote and graded the cases.

A complete example, including where the AI was wrong: [example report](https://xhamadi.github.io/repoguardian-ai/example.html).

## Security design

Every imported repository is treated as an attack. Before publication, the tool was attacked on purpose:

| Attack | What happens |
| --- | --- |
| Code that wants to run (`setup.py`, `conftest.py`, a fake `bandit.py`) | Never executed. Tests use files that would leave a marker |
| Hiding code (`.eggs/`, `.gitignore`, `.bandit`, `noqa`, `A.PY`) | Still scanned. **This failed at first** and was fixed |
| Zip bombs, `../` paths, links, 700,000 entries | Refused before anything lands outside the import folder |
| Files that crash the parser or Ruff | Cost only that one file, which is then named in the result |
| Script code in file names and messages | Shown as text. The page has a strict Content Security Policy |
| Other websites or computers calling the local server | Listens on `127.0.0.1` only, checks the host, refuses foreign requests |
| Sending code to an outside AI | The Ollama address must be on this computer, and Ollama cloud models are refused |

The review found 4 serious and 8 medium problems in the first version. They are all written down, with what was fixed:
[docs/REVIEW.md](docs/REVIEW.md). Threat model and remaining risks: [docs/SECURITY.md](docs/SECURITY.md).

## Run it locally

Needs Windows and Python 3.12 or newer. In PowerShell:

```powershell
git clone https://github.com/xhamadi/repoguardian-ai ; cd repoguardian-ai
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-backend.ps1
```

Then open <http://127.0.0.1:8000/>. Or double-click `Start RepoGuardian.bat`, which does all of this.
`-ExecutionPolicy Bypass` applies to that one command only.

For AI explanations, install Ollama and choose one of your models in Settings. Help: [docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md).

On Linux (the automated tests pass there, daily use was not tried) or macOS (not tested):

```bash
python -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt -c backend/requirements-lock.txt
cd backend && ../.venv/bin/python -m repoguardian.cli serve
```

## Limitations

- Findings are hints, not proof. Some are false alarms, and real problems are missed.
- A fix is never tested by running it. The checks cover structure and syntax only.
- An archive that contains a symbolic link is refused as a whole, so some real projects cannot be imported.
- `venv`, `node_modules` and similar folders are not imported; only their number is shown.
- An AI answer takes one to several minutes on a laptop without a graphics card.
- There is no login. It is meant for one person on their own computer.

The full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## How AI tools were used

I designed and directed the project, and I reviewed and tested it. An AI coding assistant (Claude) wrote much of the code and
the screenshots.

Claude also did the security review in [docs/REVIEW.md](docs/REVIEW.md), wrote much of the documentation, and wrote and graded the
cases in the [AI evaluation](evaluation/README.md). Commits made with Claude name it as co-author.

## Related project

[**AccessAgent**](https://github.com/xhamadi/accessagent) finds accessibility problems on websites and checks its own fixes in a
real browser. Both projects follow the same idea: AI may suggest, but its answers have to be checked.

## Documents

| Document | Contents |
| --- | --- |
| [TESTING](docs/TESTING.md) | What was tested, how, and what was not |
| [REVIEW](docs/REVIEW.md) | The review before publication and the status of every finding |
| [SECURITY](docs/SECURITY.md) | Protections, remaining risks, reporting a vulnerability |
| [ARCHITECTURE](docs/ARCHITECTURE.md), [API](docs/API.md), [FEATURES](docs/FEATURES.md) | How it is built and what each screen does |
| [SETUP_WINDOWS](docs/SETUP_WINDOWS.md), [BUILD_EXE](docs/BUILD_EXE.md) | Installing; building an exe (never tried yet) |
| [LIMITATIONS](docs/LIMITATIONS.md), [PLAN](docs/PLAN.md), [CHANGELOG](docs/CHANGELOG.md) | Known gaps, next steps, history |
| [Project documentation (PDF)](docs/RepoGuardian_AI_Documentation.pdf) | The longer written report |

## License

[MIT](LICENSE), Hammad Hassan
