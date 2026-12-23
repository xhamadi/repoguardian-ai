# Limitations and deviations

## Deviations from the original specification

| Spec | What was built | Why |
| --- | --- | --- |
| React + TypeScript + Vite + Tailwind + shadcn/ui + Recharts + Monaco | Dependency-free HTML/CSS and ES modules, hand-built SVG charts, `<textarea>` editors | No network to install npm packages; no build step is also simpler for a local tool. No syntax highlighting in editors. |
| FastAPI | Starlette | FastAPI was not installable offline. There is no auto-generated OpenAPI page ([API.md](API.md) is hand-written). |
| SQLAlchemy + Alembic | `sqlite3` + numbered SQL migrations | Not installable offline. |
| httpx | `urllib` | Same. |
| Python 3.12 | Developed and tested on 3.13.18 | Only version available. `requirements` allow >= 3.12 but 3.12 was never run. |
| Tables `ai_conversations`, `ai_messages`, `verification_records` | Not created | Chat is in-page only; nothing is verified by execution. |
| Separate frontend dev server | One server serves API and UI | Simpler; `start-frontend.ps1` just opens the browser. |
| PDF export | Not built (returns 501; button disabled) | Out of scope for this pass. |
| Verification of patches/tests | Not built | Would require executing untrusted code in a sandbox. Everything stays "not verified". |

## Known limitations

- **Only Python is analysed.** Other files are imported but ignored by the analyzers.
- Findings are static-analysis signals. Many are style issues or false positives; some real problems are missed.
- **Severity is a heuristic** by rule category (Ruff reports no severity). Bandit severities come from Bandit.
- Fix validation is structural only; it cannot tell a correct fix from a harmful valid-Python edit.
- AI explanations, fixes and tests come from a small CPU model and are frequently wrong. They are always labelled unverified.
- AI test drafts are never run. "Parses as Python" is a syntax check, not evidence they pass or test the right thing.
- A scan cannot be cancelled; it ends on its own at the tool timeout (default 120 s per tool).
- Files inside `venv`, `node_modules` and similar folders are skipped at import and never scanned; only their number is shown.
- Ruff reads UTF-8 only. A Python file in another encoding is reported as "not analysed" by Ruff.
- Ollama cloud models are refused, recognised by name or by Ollama's own listing. This was tested with a stub, not a real one.
- An AI answer can take minutes on a laptop without a GPU. The default limit is 10 minutes (Settings).
- One scan at a time. Large repositories are bounded by the import limits; very large ones are rejected, not streamed.
- Secret redaction in prompts is best-effort.
- GitHub import: public repositories only, no tokens, and it has never been run against github.com.
- No authentication, intended for a single local user on a trusted machine.
- Bandit, real Ollama, Windows and CI are unverified (see [TESTING.md](TESTING.md)).
- **No `.exe` or installer exists yet.** Only the tooling to build one ([BUILD_EXE.md](BUILD_EXE.md)); the exe would be unsigned (SmartScreen warning) and would not bundle Bandit or Ollama.
- The built-in review summary is deterministic rule-based text, not an AI "agent".
- Browser support was tested in Chromium only.
