# Review before publication

Date: 2026-12-23. Reviewed: the first commit of this repository. Nothing was fixed during the review.

## Needs Hammad

Decisions and steps that only the author can take:

1. **Read the texts written in your name**: the README, the site, and the PDF, which says "I" in many places.
2. **Check the grades** in [evaluation/README.md](../evaluation/README.md). An AI assistant (Claude) gave them.
3. **Check each university's rules on AI tools** (M6).
4. **Check chapter 3 of the PDF** (SonarQube, Snyk, Semgrep, CodeQL). Its text comes from the first version; its facts were not checked again.
5. **Switch on private vulnerability reporting** on GitHub (Settings > Security), which [SECURITY.md](SECURITY.md) refers to.
6. **Merge the branch `link-repoguardian` in AccessAgent** and push it. This site is online now, so its link works.
7. Optional: run "Build Windows exe" under Actions. The exe has never been built.

## Status after phases 3 to 6 (2026-12-23, same machine)

| Finding | Now |
| --- | --- |
| M5 | The PDF was corrected and exported again. It now has an [HTML source](documentation/index.html) |
| M6 | README, site and PDF say how AI was used. No metadata was removed: the old pictures are unchanged in `docs/Screenshots` |
| M8 | Fixed: CI passes on Windows and Linux with Python 3.12, 3.13 and 3.14, see the next section |
| L5 | Versions pinned in `backend/requirements-lock.txt`; `pip-audit` found no known vulnerabilities |
| L6 | "Hammad Hassan" in `LICENSE` and the installer script |
| L7, L10 | Not changed, but listed in [LIMITATIONS.md](LIMITATIONS.md) |
| L8 | Outdated notes removed. The start scripts and `Start RepoGuardian.bat` were run from a fresh clone |
| L9 | Not changed. The published screenshots and reports contain no Windows user name |

New problem found while taking screenshots, fixed: the Overview page printed the word "null" when the AI was ready. A browser check now
looks for this on every screen (30 checks in total).

The four pages of the showcase in `site/` were checked with AccessAgent on a local server: 0 issues, 4 of 4 pages, axe-core rules and
keyboard check, without its AI part. Automatic checks find only some accessibility problems. The site was published on
2026-12-31: https://xhamadi.github.io/repoguardian-ai/

Final check on 2026-12-24, after all changes (Windows 11, Python 3.14.6, Chrome 159): Ruff clean, pytest 457 passed, 0 failed, 4 skipped
(symbolic links), 30 of 30 browser checks, no broken links between the files. The backend tests were run in several parts side by side,
because of the time they take. Not tested: Linux, Python 3.12 and 3.13, the exe, the workflows, and AI-written fixes and test drafts
in the app with a real model.

## CI on GitHub (2026-12-23)

The first CI run passed on Windows with Python 3.12 and failed on Linux in one test, with all three Python versions. Ruff on Linux can read a
deeply nested file that is too much for it on Windows, and reported about 900 findings in it. The test read only the first 450 findings of
a scan, so it missed the other files. The scan itself was correct; the test was fixed.

After that, [the run for commit `1155662`](https://github.com/xhamadi/repoguardian-ai/actions/runs/51419440602) passed in all nine jobs: backend tests on Windows and Linux with Python 3.12, 3.13 and
3.14, browser checks on Linux, Ruff and Bandit, and `pip-audit`. No test was skipped on Linux, so the symbolic link tests have now run too.
This replaces the "Not tested: Linux, Python 3.12 and 3.13" in the older sections of this document.

## Many findings in one file (found 2026-12-23, fixed 2026-12-31)

One file could hide the findings of others by causing very many of its own. Three separate problems, each reproduced first:

- More than 5,000 findings in one file pushed other files out of the list. Now the files take turns, and the scan names the files with
  missing findings.
- A file that made Ruff or Bandit print more than 32 MB cost that tool's results for the whole repository. Now only this file is left out
  and listed as not analysed. Tried with 90,000 Ruff findings and with 60,000 Bandit findings in one file, with the default limits.
- The scan read the whole file again for every finding, so a scan with 45,000 Bandit findings did not finish within 110 seconds. Each file
  is now read once.

Checked on Windows 11 with Python 3.14.6: pytest 467 passed, 0 failed, 4 skipped; Ruff and Bandit clean on our own code.
A flood that makes Bandit run longer than 120 seconds still costs all Bandit results. The scan then reports a timeout.

## Status after phase 1 (2026-12-23, same machine)

The rest of this document describes the state **before** the fixes. Fixed since then, each checked by running it:

| Finding | Now |
| --- | --- |
| H1 | Started with `start-backend.ps1`, the app finds Ruff 0.17.8 and Bandit 1.9.4 |
| H2 | None of 22 hiding places (folders, `.PY`, `.pyi`, odd names) hides code from Ruff or Bandit. The `.eggs/` example gives 3 findings instead of 0. Files a tool cannot read are listed |
| H3 | An `elif` chain of 3,000 branches no longer affects other files |
| H4 | `run-tests.ps1`: Ruff clean, pytest **431 passed, 0 failed, 4 skipped** (all four need symlink rights) |
| M1 | 8 kinds of files patched exactly by real `git apply` |
| M2 | 700,000 entries refused in 0.15 s with 39 MB, before 28 s and about 400 MB |
| M3 | Default limit 10 minutes, installed models offered in Settings, progress shown. With `llama3` and the default limit, a real explanation arrived through the UI in 241 s (about 157 s loading, 83 s answering). It was again correct but generic |
| M4 | Stops after 60 s without data or 30 minutes in total. Tested with a local slow server, not on a slow real connection |
| M7 | `run-tests.ps1 -E2E` starts its servers from a path with a space |
| L1, L2, L4 | Fixed, with tests |
| L3 | Cloud models are refused. Tested with a stub only, not with a real cloud model |

Found and fixed on the way: an archive with an undecodable entry name, and a download that was cut off early, are now
rejected cleanly.

Still open after phase 1: browser checks were **25 of 26**, because one check wrongly expected Bandit to be missing. M5, M6, M8 and
L5 to L10 are unchanged. Files inside `venv`, `node_modules` and similar folders are skipped at import by design, and only
their number is shown. Not tested: Linux, Python 3.12 and 3.13.

## Status after phase 2 (2026-12-23, same machine)

- `run-tests.ps1 -E2E`: Ruff clean, pytest **457 passed, 0 failed, 4 skipped**, browser checks **29 of 29** with the installed Chrome.
- Coverage of `backend/repoguardian`, lines and branches together: **92%**. Lowest: `launcher.py` (52%), the desktop
  start program, and `parsing.py` (51%), whose worker half runs in a child process that the measurement does not see.
- The regression tests were also run against older versions. Those for unusual line breaks, hidden folders, entry floods,
  device names, long `elif` chains, cloud models, CORS and nested JSON fail on the first commit. Nine tests for the Ruff crash and
  the slow start fail on the phase 1 commit. The download tests (M4) cannot run on the old code, which had no such setting.
- AI explanations by `llama3` on 20 findings: diagnosis correct in 11, partly correct in 4, wrong in 5; fix correct in 12, partly
  in 3, wrong in 5. It presented harmless findings as dangerous. Method, raw answers and limits:
  [evaluation/README.md](../evaluation/README.md).

New problems found by these tests, all fixed:

| Severity | Problem | Now |
| --- | --- | --- |
| High | Python's own parser can crash the whole process, which would have stopped the app. Seen with Python 3.14.6 for a hostile file and also, now and then, for a plain 2 MB file (2 of 28 runs in one comparison; 0 of 20 with Python 3.11, too few to blame the version) | Parsing runs in a separate process. A crash is retried, then costs only that file |
| High | One deeply nested file crashed Ruff, and all Ruff findings of the repository were lost (reported as "failed") | Only the crashing file is left out, and it is named |
| Medium | If Bandit started slowly while a model was loading, it stayed "unavailable" until a restart | Longer limit, and the answer is not remembered |

Not tested: Linux, Python 3.12 and 3.13, the packaged `.exe`, AI fix proposals and test suggestions with a real model.

Machine: Windows 11 Home (10.0.22631), 12 GB RAM, Python 3.14.6, Ruff 0.17.8, Bandit 1.9.4, Starlette 1.11.2,
Chrome 159, Ollama with `llama3:latest`. Labels used below: **observed** means it was run and seen;
**from code** means it was read but not run.

## Verdict

The base is solid. The app installs, starts, imports from the real GitHub, scans with real Bandit and shows results on
Windows. ZIP import, URL checks and the local API resisted every attack that was tried, with small exceptions below.

It is **not ready to publish**, for three reasons:

1. On Windows, started as documented, the main analyzer (Ruff) never runs.
2. The claim that a repository "cannot hide findings" is false.
3. The documentation describes an older state: CI files that do not exist, and things "never tested" that now are.

## Findings, most important first

### High

**H1. Ruff is never found when the app is started as documented (observed).**
`setup.ps1` installs Ruff into `.venv\Scripts`, but `ruff_analyzer.py` looks only on `PATH`, and no script activates the
environment. Every scan reports "ruff executable not found on PATH". Bandit does not have this problem because it falls
back to `python -m bandit`. The app does show the warning. The test suite hides the problem by skipping 9 Ruff tests.
With `.venv\Scripts` added to `PATH`, Ruff works and those tests pass.

**H2. An imported repository can hide code from the scanners (observed).**
README: the repository's own configuration "cannot hide findings". SECURITY.md: "a repository cannot change its own
analysis". Suppression comments, `ruff.toml` and `pyproject.toml` are indeed ignored. These are not:

| Trick | Ruff | Bandit |
| --- | --- | --- |
| Code in `.eggs/` or `.svn/` | hidden | hidden |
| Code in `dist/`, `_build/`, `.nox/`, `.vscode/`, `.direnv/` | hidden | found |
| Code in `CVS/` | found | hidden |
| `.gitignore` containing `*.py`, when the app folder is a git clone | hidden | found |
| File named `A.PY` | hidden | found |

Confirmed through the API: a ZIP with a `shell=True` call in `.eggs/payload.py` gave "completed", "2 files analysed",
0 findings and no warning. The cause is the tools' default exclude lists. The wrong "files analysed" number makes it worse.
Files called `.bandit` and `.ignore` also switch findings off, but the importer happens to drop them.

**H3. One crafted file switches off the built-in checks for the whole repository (observed).**
An `elif` chain of 1,200 branches raises `RecursionError` in `_max_depth`. The analyzer is reported as failed and all its
findings for all files are lost. Bandit also could not parse that file. The cause is recursion per `elif`, outside the
`try` block.

**H4. The test suite fails on Windows (observed).**
Shipped script: **377 passed, 3 failed, 13 skipped** of 393, in 114 s. The documentation says 392 passed, 1 skipped, about
7 s (Linux). The 3 failures are in `test_patching.py`: the test helper writes text files, Windows turns `\n` into `\r\n`,
and the hashes differ. This is a test bug, not an app bug. Skipped: 9 for H1, 4 because symlinks need extra rights on Windows.

### Medium

**M1. Some exported patches are corrupt (observed).** Files containing a form feed or U+2028 give a patch that `git apply`
refuses ("corrupt patch"), because `str.splitlines()` splits on more than newlines. Files starting with a UTF-8 BOM can
never get a proposal: validation says they do not parse. From code: the browser editor turns CRLF into LF, so a one-line
manual edit of a CRLF file would change every line; feeding such text to the patch code gave exactly that diff.

**M2. A ZIP with very many entries costs a lot of memory and time before it is refused (observed).** A 35 MB archive
with 700,000 entries was rejected correctly, but only after about 400 MB of memory and 28 s (measured with memory tracing
on, which slows it down). The limit is checked after `zipfile` has loaded every entry.

**M3. AI explain does not work with the default settings on this PC (observed).** See "AI" below. The default model is
not installed, and with `llama3` the default 120 s limit is too short.

**M4. GitHub imports have a fixed limit of 60 s in total (from code).** On a slow connection, larger repositories will
fail even while data is arriving. It cannot be changed in Settings. The small test repository took 2 to 3 s.

**M5. The PDF documentation is out of date.** It tells the reader to open the `Code` folder, which no longer exists, and
gives Linux-only test results. It says "The project did not include screenshots, so the figures in this chapter were taken
from the running application", which reads as if somebody else wrote it. Its screenshots show Bandit and the AI as
unavailable and have the scan times removed. The PDF does state that, but such screenshots look weak in a portfolio.

**M6. The screenshots carry provenance metadata from Claude.** All six PNG files contain a signed C2PA record from
Anthropic, saying that Claude provided the file and may have created or modified it. This is not a secret and not wrong,
but anyone can read it, while the PDF says "Individual Project" and does not mention AI tools. For an application, state
openly how AI was used and check each university's rules. Do not just strip the metadata.

**M7. `run-tests.ps1 -E2E` fails if the folder path contains a space (observed for the server start command).**
`Start-Process` does not quote its arguments, so Python looks for `D:\Projects\RepoGuardian`.

**M8. CI is described but does not exist.** PHASE_STATUS names `.github/workflows/ci.yml`, BUILD_EXE describes a "Build
Windows exe" workflow, and CHANGELOG lists workflows. There is no `.github` folder.

### Low

- **L1.** Deeply nested JSON (200,000 brackets) gives HTTP 500 instead of 422 (observed). No internals leak.
- **L2.** The ZIP importer accepts `con .py`, `CONIN$.py` and `COM¹.py` (observed). They were written without harm here.
- **L3.** The code says "source code never leaves the computer", but Ollama also offers cloud models that are reached
  through the same local address. The app would not notice if one were chosen (from code, not tested).
- **L4.** CORS trusts `http://localhost:5173` by default (observed), though the UI does not need it. Any program served on
  that port could use the API. Better off by default.
- **L5.** Dependencies are not pinned. This install already uses newer versions than the documented tested ones
  (Starlette 1.11 against 1.7, Ruff 0.17 against 0.16). No vulnerability audit was run.
- **L6.** `LICENSE` and the installer name "RepoGuardian AI contributors" rather than the author.
- **L7.** One symlink in an archive rejects the whole import. That is safe, but real projects that contain symlinks
  cannot be imported, and the README does not say so.
- **L8.** Old comments: `github_url.py` says the download is "not implemented"; many files say "never run on Windows".
- **L9.** `/api/v1/settings` returns the full data folder path, which contains the Windows user name. Only visible
  locally, but watch for it in screenshots.
- **L10.** Bandit reports every `assert` in test files: 57 of the 68 findings in the test repository. True, but noisy.

## What was run

| Check | Result |
| --- | --- |
| `scripts\setup.ps1` | Works. Its health report already shows Ruff as missing (H1) |
| `scripts\start-backend.ps1` | Works |
| `scripts\run-tests.ps1` | Ruff passes with 1 warning about a comment; pytest **377 passed, 3 failed, 13 skipped** |
| Ruff-dependent test files with Ruff on `PATH` | 25 of 25 passed |
| Browser checks (`e2e`), installed Chrome, Ruff on `PATH`, stub AI | **25 of 26**. The failing check wrongly expects Bandit to be missing |
| Launcher (`repoguardian.launcher`) | Works: reuses a running instance, starts on another port |
| Import `pallets/itsdangerous` from the real GitHub | Works: 45 files |
| Scan, started as documented | "Completed with warnings": Ruff unavailable, Bandit 68, built-in 0 |
| Scan, Ruff on `PATH` | "Completed": Ruff 0, Bandit 68, built-in 0 |
| Real Bandit 1.9.4 | Works. Its output matches the parser; its skipped test now passes |
| Reports | JSON and Markdown work; PDF returns 501 as documented |
| AI explain | Fails with the default settings; works with `llama3` and a 600 s limit |

### AI

All with one finding: Bandit B324, SHA-1 in `itsdangerous/signer.py`. No model was downloaded.

1. Default settings: failed with a clear message, because `qwen2.5-coder:1.5b` is not installed.
2. Model set to the installed `llama3:latest`, default limit of 120 s: failed with "Ollama did not answer within 120s".
   This included loading the model, with about 4 GB of RAM free.
3. Same model, limit raised to 600 s: **worked in 218 s**, partly helped by the model already being loaded in step 2.
   The answer matched the schema and carried the "unverified" label.

Quality of that one answer: correct but generic ("SHA1 is weak, use SHA256"). It missed the important context, that
SHA-1 is used here inside HMAC, where its known collision weakness matters much less, and that changing the default
would invalidate existing signatures. One answer is not an evaluation.

## Claims compared with reality

| Claim | Where | Verdict |
| --- | --- | --- |
| Repository configuration and comments "cannot hide findings" | README, UI, SECURITY, PDF | **False** (H2) |
| Scans with Ruff | README | **Not true on Windows as shipped** (H1) |
| 392 passed, 1 skipped | TESTING, PHASE_STATUS, PDF | Linux only. Different on Windows (H4) |
| 26 of 26 browser checks | TESTING, PDF | 25 of 26 with Bandit installed |
| GitHub Actions workflows written | PHASE_STATUS, CHANGELOG, BUILD_EXE | **False**: not in the repository (M8) |
| Approved fixes export a patch | README | True for normal files, corrupt for some (M1) |
| "Files analysed" count | UI, reports | **Misleading**: counts files the tools skipped (H2) |
| Imported code is never executed | README, SECURITY, PDF | Held: 11 booby-trapped files, none ran |
| Path traversal, links, special files, bombs rejected | README, SECURITY | Held in every case tried; see M2 and L2 |
| Listens on 127.0.0.1 only | README, SECURITY | Held: not reachable on the network address |
| Ollama address cannot be changed from the UI or API | README, SECURITY | Held; see L3 |
| Works fully without AI | README | Held |
| Severity is a heuristic, AI output is unverified, no PDF export | several | Accurate and well stated |
| Windows, Bandit, Ollama and GitHub untested | README and docs | **Outdated**: tested in this review |

The documentation is unusually honest about its limits. The problems are two untrue statements and old status notes.

### Still not tested

`Start RepoGuardian.bat` by double-click, first-run setup through it, and `start-frontend.ps1`; the exe and installer
builds; Python 3.12 and 3.13; Linux in this review; the default AI model; AI fix and test drafts with a real model; large
repositories; screen readers; symlink tests on Windows.

## Security review of the tool

| Area | What was tried | Result |
| --- | --- | --- |
| Zip slip | `../`, `..\`, absolute, drive letter, UNC, alternate streams, trailing dots, case duplicates | All rejected, nothing written outside |
| Links and special files | Symlink and FIFO entries | Rejected |
| Zip bombs | 100 MB single file, 300 files of 1 MB, forged size header | Rejected, no leftovers |
| Entry flood | 700,000 entries | Rejected late (M2) |
| SSRF through GitHub import | 11 hostile URLs: other hosts, credentials, ports, `file:`, look-alike letters | All rejected. Redirect checks: existing tests against a local server pass |
| Patch target path | `..`, absolute, drive, streams, junction to outside | Nothing outside the repository could be reached. The app never writes a patch to disk |
| Running imported code | `setup.py`, `conftest.py`, `sitecustomize.py`, fake `bandit.py`, `json.py` and others | None executed |
| DNS rebinding | Foreign `Host` headers | Rejected |
| Cross-site requests | POST without the client header, foreign origin, foreign preflight | Rejected |
| Static files | 8 traversal attempts | 404 |
| SQL | Bandit flags 7 places in `store.py` | Read each kind: values are parameters, names come from fixed lists |
| Script injection in the UI | Search for `innerHTML` and similar; browser check with hostile text | None used; text stays text |
| Prompt injection | Not tested with a real model | The model has no tools and nothing is applied automatically |

There is no login, by design: any program running on the same computer can use the API. This is documented.

This was a review by one AI assistant (Claude) with self-written probes. It is not a professional security audit.

## Secrets, personal data and files

- **No real secrets found** by pattern search and by reading the configuration. Strings such as `ghp_abcdef...` and
  `AKIAIOSFODNN7EXAMPLE` in the tests are fake examples. A secret scanner may still flag them.
- No `.env` file exists. `.env`, `.venv/` and `backend/data/` are ignored by git.
- No e-mail address, Windows user name or local path in the tracked text files.
- The PDF contains the author's name in its text and metadata, which looks intended.
- The PNG files contain the metadata described in M6.
- Commits use the GitHub noreply address. The global git identity was not changed.
