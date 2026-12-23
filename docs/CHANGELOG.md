# Changelog

## 0.1.0 (first build, unreleased)

- Hardened ZIP import and public-GitHub import (download path tested against a stub only).
- Scanning with Ruff, Bandit (optional) and three built-in AST heuristics; inline suppressions and repo config ignored.
- SQLite storage with migrations 001-003.
- Optional local AI (Ollama): explain, ask, propose fix, suggest tests, with schema-validated output.
- Fix proposals with structural validation, diff review, approve/reject and patch export.
- JSON and Markdown reports; analytics; settings; data export/clear/delete.
- Web UI with 10 screens, light/dark themes, responsive layout.
- PowerShell scripts (unverified on Windows), GitHub Actions workflows (not yet run), MIT license.
- Desktop launcher (`repoguardian.launcher`), `Start RepoGuardian.bat`, and tooling to build a Windows exe/installer (PyInstaller + Inno Setup; **the exe itself has not been built**).
- Tests: 392 backend tests (1 skipped, needs Bandit) and 26 browser checks.
