# Limitations

## What the results mean

- **Only Python is analysed.** Other files are imported but not checked.
- **Findings are hints.** Some are false positives and real problems are missed. Bandit, for example, reports every `assert`
  in test files.
- **Ruff severities are estimates** made by RepoGuardian from the rule category. Bandit's severities are Bandit's own.
- **Nothing is ever verified by running it.** The checks on a proposed fix look at structure and syntax only. They cannot tell
  a correct fix from a harmful one that is valid Python.
- **AI answers are often wrong.** In a small check with `llama3`, 11 of 20 diagnoses and 12 of 20 fixes were correct, and
  harmless findings were called dangerous. See [evaluation](../evaluation/README.md).

## What it cannot do

- **An archive that contains a symbolic link is refused as a whole.** This is safe, but real projects with links cannot be imported.
- Files in `venv`, `node_modules`, `.git` and similar folders, and files over 5 MB, are skipped at import. Only their number is shown.
- Ruff reads UTF-8 only. A Python file in another encoding is listed as "not analysed" by Ruff.
- Archives over 50 MB, 200 MB unpacked, or 10,000 files are refused.
- GitHub import works for public repositories only and does not use tokens.
- **At most 5,000 findings are kept per scan.** The files take turns, so a file with thousands of findings cannot push out those of other
  files. With more than 5,000 affected files, the most severe findings win. The scan result and the report say how many findings are missing
  and name the files that lost the most. A file that makes Ruff or Bandit print more than 32 MB is listed as "not analysed" by that tool.
- One scan at a time, and a running scan cannot be cancelled. Each tool stops after 120 seconds.
- An AI answer takes one to several minutes on a laptop without a graphics card.
- Secrets are removed from AI prompts on a best-effort basis; some will be missed.
- There is no login. It is meant for one person on their own computer.
- No PDF export of reports, no saved AI conversations, no languages other than Python.
- **There is no `.exe` or installer.** Only the scripts to build one exist, and they have never been run.

What was and was not tested: [TESTING.md](TESTING.md).

## Differences from the original plan

| Planned | Built | Why |
| --- | --- | --- |
| React, TypeScript, Vite, Tailwind | Plain HTML, CSS and ES modules | The first version was built without network access. Kept because no build step and no npm packages are easier to audit |
| FastAPI | Starlette | Same. The [API description](API.md) is therefore written by hand |
| SQLAlchemy and Alembic | `sqlite3` with numbered migrations | Same |
| Saved AI conversations, verification records | Not built | Conversations stay in the page, and nothing is ever executed |
