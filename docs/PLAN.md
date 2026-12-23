# Plan

How to turn RepoGuardian AI into a strong public portfolio project. Finding numbers (H1, M2, ...) refer to
[REVIEW.md](REVIEW.md). Each phase ends with something that can be checked. Do not publish before phase 3 is done.

Rules that apply to every phase: only free tools, ask before big downloads, no push without an explicit request.

## Phase 1: Fix what is broken

Goal: a fresh clone works on Windows with no manual steps, and the main security claim is true.

- [x] H1: find Ruff in the running Python's own environment (`Scripts` folder or `python -m ruff`), not only on `PATH`.
      Make the tests use the same lookup, so Ruff tests can no longer be skipped silently.
- [x] H2: scan every Python file that was imported. Ruff: `--no-respect-gitignore` and an exclude list the project
      controls. Bandit: explicit `-x` and an explicit empty config so `.bandit` files are ignored.
- [x] H2: compare each tool's file list with the imported list, and show "N files not analysed" in the UI and report.
- [x] H3: make the nesting check iterative, and isolate errors per file.
- [x] H4: make the tests' `write_repo` helper write exact bytes; add `.gitattributes`.
- [x] M1: split diffs on `\n` only, and keep a file's original line endings and BOM.
- [x] M2: count ZIP entries from the end-of-archive record before `zipfile` loads them all.
- [x] M3: raise the default AI timeout, offer the installed models in Settings, show progress while a model loads.
- [x] M4: make the GitHub download limit depend on progress (stalled for N seconds), not 60 seconds in total.
- [x] M7, L1 to L4: quoting in `run-tests.ps1`, JSON depth error, `.PY` files, Windows names, warning for cloud models.

Status and test results: see "Status after phase 1" in [REVIEW.md](REVIEW.md).

Done when: `setup.ps1` followed by `run-tests.ps1` passes on Windows with only the symlink tests skipped.

## Phase 2: Tests that prove the claims

- [x] One regression test for every High and Medium finding. Phase 1 added tests for the code findings (H1 to H3, M1, M2,
      M4, L1 to L4, parts of M3); M7 is only covered by running the script with `-E2E`.
      They were also run against the old code, where they fail.
- [x] A "hostile repository" test set: hidden folders, `.gitignore`, `.bandit`, suppression comments, deep nesting,
      files that write a marker if they are ever executed.
- [x] Apply exported patches with real `git apply` (LF, CRLF, form feed, U+2028, BOM, no final newline). Done in phase 1.
- [x] Browser checks for the new "not analysed" warning, AI progress and model suggestions.
- [x] Fix the browser check that expects Bandit to be missing; let it accept an installed Chrome.
- [x] Measure coverage with `pytest-cov` and publish the real number.
- [x] Measure AI quality: about 20 findings with known correct explanations, results published whatever they are.
      Done with the installed `llama3`, see [evaluation/README.md](../evaluation/README.md). The default model
      `qwen2.5-coder:1.5b` (roughly a 1 GB download) has not been evaluated.

Results: "Status after phase 2" in [REVIEW.md](REVIEW.md).

## Phase 3: Clean up for publication

- [x] Rewrite README, TESTING, PHASE_STATUS, SETUP_WINDOWS, SECURITY and LIMITATIONS from what was really observed.
      Merge PHASE_STATUS into TESTING.
- [x] Remove "not run on Windows" notes from code and scripts as each one is confirmed.
- [x] M5: correct the PDF documentation and export it again.
- [x] M6: write a short, honest statement on how AI tools were used.
- [ ] M6: check each university's rules on AI tools (Hammad).
- [x] L6: use Hammad Hassan in `LICENSE` and the installer.
- [x] L5: pin tested versions in a lock file and run `pip-audit`.
- [ ] Have a person check the grades in [evaluation/README.md](../evaluation/README.md); they were given by an AI assistant.

## Phase 4: GitHub Actions CI

- [x] `ci.yml`: Ruff and pytest on Windows and Ubuntu, Python 3.12 to 3.14, with Bandit installed.
- [x] Fail the build if a Ruff or Bandit test is skipped.
- [x] Symlink tests run on Ubuntu, because Windows needs extra rights for them.
- [x] Browser checks with Playwright on Ubuntu, screenshots kept as artifacts. This downloads nothing to the laptop.
- [x] `pip-audit` and Bandit on RepoGuardian's own code; Dependabot.
- [x] Optional: a manual workflow that builds the Windows exe. Do not mention an exe in the README until it has run.
- [ ] Add the CI badge only after the first green run.

The files are written and their commands were tried on Windows, but **no workflow has ever run**. That needs a push.

## Phase 5: Professional README

- [x] One-sentence summary, a real screenshot, the problem, what it does, how to run it in three commands.
- [x] New screenshots from the running app on Windows with a real public repository, Ruff and Bandit both working,
      dates visible, and at least one real AI explanation. Use a neutral data folder, because Settings shows its path.
- [x] A short demo GIF, an architecture diagram in Mermaid, and a results table with links to the evidence.
- [x] A "Security design" section with the attacks tested and the results. This is the strongest part of the project.
- [x] A "Limitations" section, kept short and honest.

## Phase 6: GitHub Pages showcase, like AccessAgent's

- [x] A static `site/` folder: overview, example report, security design, screenshots, demo video.
- [x] An example report generated by the app from a small public repository, with its licence and source named.
- [x] `pages.yml` to publish it. Say clearly that the showcase is static and the tool runs locally.
- [x] Same visual style as AccessAgent, with links between the two projects.
- [x] Check it with AccessAgent and publish that result. The two projects then support each other.

All of this is prepared locally. Publishing it needs the repository and a push.

## Later, only if there is time

- Run approved fixes and test drafts in a sandbox, so a fix can honestly be called verified.
- Cancel a running scan. Compare two scans (new, fixed, unchanged findings).
- SARIF export, so findings can be opened in GitHub or VS Code.

## Suggested order

Phases 1 and 2 matter most: they fix the project's main claim. Phases 3 and 4 make it safe to publish.
Phases 5 and 6 make it easy for an admissions reader to understand in two minutes.
