# Features

Status key: **Working** = exercised by automated tests in this repository. **Unverified** = written but not run against the
real external system. **Not built** = absent.

## Screens

| Screen | What it does | Status |
| --- | --- | --- |
| Overview | Stat cards, severity bars, recent scans, analyzer availability, workflow links. Onboarding state when empty. | Working |
| Repositories | ZIP drag-and-drop/choose with upload progress, GitHub URL import, list, select, scan, delete (confirm). | ZIP Working. GitHub: URL validation Working; real download Unverified |
| New Scan | Pick a repository, start a scan, indeterminate progress with elapsed time, per-analyzer result table, scan history. A running scan cannot be cancelled. | Working |
| Findings Explorer | Severity/tool/status/file filters with counts, search, sortable columns, pagination, detail panel with highlighted code, review status, copy, export JSON. | Working |
| AI Review | Chat about one finding with suggestion chips, "stop waiting", structured explanation, rule-based review summary. History is in-page only. | Working against a **stub** model; real Ollama Unverified |
| Fix Studio | Proposal list, validation checklist, unified or side-by-side diff, manual edit, approve/reject, patch download/copy (approved only). | Working |
| Test Assistant | AI test drafts, editable, syntax check, copy, download `.py`. Always "Test generated — not executed." | Working against a stub model |
| Analytics | Totals, severity/tool/rule/file/status distributions, proposal outcomes, trend (needs 2+ scans), date and repository filters. | Working |
| Reports | Preview, JSON and Markdown download/copy. PDF button is disabled. | Working (PDF Not built) |
| Settings | Theme, scanner info, AI settings and status, read-only limits, data export, clear history, delete all (typed confirmation). | Working |

Shell: collapsible sidebar (drawer on small screens), breadcrumb, repository selector, global findings search, scan and AI
status chips, dark/light theme (also follows the OS on first visit), skip link, reduced-motion support.

## Analyzers

| Analyzer | Rules | Notes |
| --- | --- | --- |
| Ruff | `E9`, `F`, `B` | Run with `--isolated --ignore-noqa` and an explicit file list, so repo config, `.gitignore`, folder names and `noqa` cannot hide findings. Ruff reports every finding as "error", so **severity here is a RepoGuardian heuristic by rule category** and is labelled as such. |
| Bandit | its defaults | Run with `--ignore-nosec` and RepoGuardian's own config. Tested with Bandit 1.9.4. Reported as `unavailable` if not installed. |
| Built-in AST | RG001 long function, RG002 too many parameters, RG003 deep nesting | Maintainability heuristics, labelled as such. |

## Deliberately not built

- Languages other than Python. No other language is advertised.
- PDF reports.
- Running tests or patched code (no sandbox), so **nothing is ever marked verified**.
- Applying a patch to your repository (you export a patch and apply it yourself).
- Persisted AI chat history, `ai_conversations`/`ai_messages`/`verification_records` tables.
- Cancelling a scan in progress.
- A computed "quality score".
- Login or multi-user support (single local user, loopback only).
