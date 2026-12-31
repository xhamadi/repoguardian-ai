"""Application service: the single place that coordinates import, storage and scanning.

Framework-agnostic on purpose, so it is fully testable without a web server.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import time
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from repoguardian import __version__
from repoguardian.ai.client import OllamaClient
from repoguardian.core.config import Settings, UserSettings
from repoguardian.core.errors import Conflict, InvalidRequest, NotFound, ScanBusy
from repoguardian.core.util import new_id, utcnow_iso
from repoguardian.importers.github_download import download_archive
from repoguardian.importers.github_url import parse_github_url
from repoguardian.importers.zip_import import import_zip
from repoguardian.review import ReviewService
from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext
from repoguardian.scanner.files import is_python_file, iter_python_files
from repoguardian.scanner.limits import note_dropped, share_limit
from repoguardian.scanner.models import AnalyzerResult, Finding
from repoguardian.scanner.normalize import SEVERITY_RANK, read_source_lines, snippet_around
from repoguardian.scanner.registry import default_analyzers
from repoguardian.storage.store import Store

log = logging.getLogger(__name__)
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _clean_name(name: str | None, fallback: str) -> str:
    cleaned = _CONTROL_CHARS.sub("", name or "").strip()[:200]
    return cleaned or fallback


class RepoGuardianService:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        analyzers: Sequence[Analyzer] | None = None,
        ai_client: OllamaClient | None = None,
    ):
        self.settings = settings
        self.store = store
        self.analyzers = list(analyzers) if analyzers is not None else default_analyzers()
        self._scan_slots = threading.BoundedSemaphore(settings.scan_limits.max_concurrent_scans)
        self._default_repository_id: str | None = None
        # Test hook: lets tests point the GitHub downloader at a local stub. Production leaves it empty.
        self.download_options: dict[str, Any] = {}
        self.review = ReviewService(
            settings, store, lambda repo_id: self._repo_root(self.get_repository(repo_id)), ai_client
        )

    # -- housekeeping -------------------------------------------------------

    def cleanup_stale(self) -> None:
        """Remove leftovers from interrupted uploads/imports. Call at startup."""
        shutil.rmtree(self.settings.tmp_dir, ignore_errors=True)
        self.settings.tmp_dir.mkdir(parents=True, exist_ok=True)
        for partial in self.settings.repos_dir.glob("*/.*.partial"):
            shutil.rmtree(partial, ignore_errors=True)

    def _repo_root(self, repo: dict[str, Any]) -> Path:
        """Resolve a repository's source directory, refusing anything outside repos_dir."""
        repos_dir = self.settings.repos_dir.resolve()
        root = (self.settings.data_dir / repo["storage_path"]).resolve()
        if repos_dir not in root.parents or not root.is_dir():
            raise NotFound("repository_files_missing", "The repository's files are no longer on disk.")
        return root

    # -- repositories -------------------------------------------------------

    def import_zip(
        self,
        archive_path: Path,
        name: str | None = None,
        *,
        source: str = "zip",
        source_ref: str | None = None,
        strip_single_root: bool = False,
    ) -> dict[str, Any]:
        repo_id = new_id()
        dest = self.settings.repos_dir / repo_id / "src"
        try:
            summary = import_zip(
                archive_path, dest, self.settings.import_limits, strip_single_root=strip_single_root
            )
        except BaseException:
            shutil.rmtree(dest.parent, ignore_errors=True)  # leave no empty repos/<id>/ behind
            raise
        fallback = Path(archive_path).stem
        try:
            self.store.create_repository(
                {
                    "id": repo_id,
                    "name": _clean_name(name, fallback if fallback else "repository"),
                    "source": source,
                    "source_ref": source_ref,
                    "imported_at": utcnow_iso(),
                    "file_count": len(summary.files),
                    "total_bytes": summary.total_bytes,
                    "primary_language": summary.primary_language,
                    "skipped_json": json.dumps(summary.skipped),
                    "storage_path": f"repos/{repo_id}/src",
                },
                [(f.path, f.size_bytes, f.language) for f in summary.files],
            )
        except BaseException:
            shutil.rmtree(dest.parent, ignore_errors=True)
            raise
        return self.get_repository(repo_id)

    def get_repository(self, repo_id: str) -> dict[str, Any]:
        repo = self.store.get_repository(repo_id)
        if repo is None:
            raise NotFound("repository_not_found", "Repository not found.")
        return repo

    def list_repositories(self) -> list[dict[str, Any]]:
        return self.store.list_repositories()

    def delete_repository(self, repo_id: str) -> None:
        self.get_repository(repo_id)
        self.store.delete_repository(repo_id)  # cascades to files, scans, findings
        target = (self.settings.repos_dir / repo_id).resolve()
        if self.settings.repos_dir.resolve() in target.parents:
            shutil.rmtree(target, ignore_errors=True)

    def delete_all_repositories(self) -> int:
        ids = [r["id"] for r in self.store.list_repositories()]
        for repo_id in ids:
            self.delete_repository(repo_id)
        return len(ids)

    def import_github(self, url: str) -> dict[str, Any]:
        """Download a public GitHub repo as a ZIP (never via git) and import it like an upload."""
        ref = parse_github_url(url)
        self.settings.tmp_dir.mkdir(parents=True, exist_ok=True)
        archive = self.settings.tmp_dir / f"{new_id()}.zip"
        try:
            download_archive(
                ref, archive, max_bytes=self.settings.import_limits.max_archive_bytes, **self.download_options
            )
            return self.import_zip(
                archive,
                name=ref.repo,
                source="github",
                source_ref=ref.display_name + (f"@{ref.ref}" if ref.ref else ""),
                strip_single_root=True,
            )
        finally:
            archive.unlink(missing_ok=True)

    def scan_files(self, scan_id: str) -> list[dict[str, Any]]:
        self.get_scan(scan_id)
        return self.store.finding_files(scan_id)

    # -- user settings ------------------------------------------------------

    def get_user_settings(self) -> dict[str, Any]:
        ai, scan = self.settings.ai, self.settings.scan_limits
        default_id = self._default_repository_id
        if default_id and self.store.get_repository(default_id) is None:
            default_id = None  # the default repository was deleted
        return {
            "ai_enabled": ai.enabled,
            "ai_model": ai.model,
            "ai_timeout_s": ai.timeout_s,
            "ai_num_ctx": ai.num_ctx,
            "ai_max_context_chars": ai.max_context_chars,
            "scan_tool_timeout_s": scan.tool_timeout_s,
            "default_repository_id": default_id,
        }

    def _apply_user_settings(self, new: UserSettings) -> None:
        ai_changed = (
            new.ai_enabled, new.ai_model, new.ai_timeout_s, new.ai_num_ctx, new.ai_max_context_chars
        ) != (
            self.settings.ai.enabled, self.settings.ai.model, self.settings.ai.timeout_s,
            self.settings.ai.num_ctx, self.settings.ai.max_context_chars,
        )  # fmt: skip
        self.settings.ai = self.settings.ai.model_copy(
            update={
                "enabled": new.ai_enabled,
                "model": new.ai_model,
                "timeout_s": new.ai_timeout_s,
                "num_ctx": new.ai_num_ctx,
                "max_context_chars": new.ai_max_context_chars,
            }
        )
        self.settings.scan_limits = self.settings.scan_limits.model_copy(
            update={"tool_timeout_s": new.scan_tool_timeout_s}
        )
        self._default_repository_id = new.default_repository_id
        if ai_changed:
            self.review.reset_ai_client()  # the client captured the old settings

    def update_user_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        unknown = set(patch) - set(UserSettings.model_fields)
        if unknown:
            raise InvalidRequest("unknown_setting", f"Unknown setting(s): {', '.join(sorted(unknown))}.")
        try:
            new = UserSettings(**{**self.get_user_settings(), **patch})
        except ValidationError as exc:
            first = exc.errors()[0]
            raise InvalidRequest(
                "invalid_setting", f"Invalid value for '{'.'.join(map(str, first['loc']))}': {first['msg']}."
            ) from None
        if new.default_repository_id:
            self.get_repository(new.default_repository_id)
        self._apply_user_settings(new)
        self.store.save_settings(new.model_dump())
        return self.get_user_settings()

    def load_user_settings(self) -> None:
        """Apply persisted settings at startup. Invalid stored values are ignored, not fatal."""
        stored = self.store.load_settings()
        try:
            self._apply_user_settings(
                UserSettings(**{k: v for k, v in stored.items() if k in UserSettings.model_fields})
            )
        except ValidationError:
            log.warning("ignoring invalid stored settings")

    # -- data export --------------------------------------------------------

    def export_data(self) -> dict[str, Any]:
        data = self.store.export_all()
        for repo in data["repositories"]:
            repo.pop("storage_path", None)  # internal layout, not user data
        return {
            "format_version": 1,
            "exported_at": utcnow_iso(),
            "app_version": __version__,
            "note": "Local RepoGuardian AI data. Imported source files are not included, only metadata, "
            "findings, snippets, proposals and suggestions.",
            "settings": self.get_user_settings(),
            **data,
        }

    # -- scans --------------------------------------------------------------

    def run_scan(self, repo_id: str) -> dict[str, Any]:
        repo = self.get_repository(repo_id)
        root = self._repo_root(repo)
        if not self._scan_slots.acquire(blocking=False):
            raise ScanBusy("scan_in_progress", "Another scan is already running. Try again when it finishes.")
        scan_id = new_id()
        started = time.monotonic()
        try:
            limits = self.settings.scan_limits
            # Files recorded at import but gone from disk (for example, quarantined by an antivirus) stay in
            # the list, so the analyzers report them as missed.
            recorded = {p for p in self.store.file_paths(repo_id) if is_python_file(p)}
            python_files = sorted(recorded.union(iter_python_files(root)))
            self.store.create_scan(
                scan_id,
                repo_id,
                utcnow_iso(),
                {
                    "analyzers": [a.name for a in self.analyzers],
                    "ignore_inline_suppressions": limits.ignore_inline_suppressions,
                    "tool_timeout_s": limits.tool_timeout_s,
                    "max_findings": limits.max_findings,
                },
            )
            try:
                findings, results = self._run_analyzers(
                    ScanContext(root=root, limits=limits, python_files=python_files)
                )
                findings, dropped = share_limit(findings, limits.max_findings)
                truncated = bool(dropped)
                for result in results:
                    note_dropped(result, [f for f in dropped if f.tool == result.tool], limits.max_findings)
                findings = self._finalize_findings(root, findings)
                self.store.add_findings(scan_id, repo_id, findings)
                ok = [r for r in results if r.status == "ok"]
                complete = len(ok) == len(results) and not truncated and not any(r.files_missed for r in results)
                status = "failed" if not ok else "completed" if complete else "completed_with_warnings"
                self.store.finish_scan(
                    scan_id,
                    status=status,
                    files_analyzed=len(python_files),
                    finding_count=len(findings),
                    duration_ms=int((time.monotonic() - started) * 1000),
                    analyzers=[r.model_dump() for r in results],
                    truncated=truncated,
                )
            except Exception:
                log.exception("scan %s failed", scan_id)
                self.store.finish_scan(
                    scan_id,
                    status="failed",
                    files_analyzed=len(python_files),
                    finding_count=0,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    analyzers=[],
                    truncated=False,
                    error="Scan failed unexpectedly. See the server log.",
                )
        finally:
            self._scan_slots.release()
        return self.get_scan(scan_id)

    def _run_analyzers(self, ctx: ScanContext) -> tuple[list[Finding], list[AnalyzerResult]]:
        findings: list[Finding] = []
        results: list[AnalyzerResult] = []
        for analyzer in self.analyzers:
            began = time.monotonic()
            try:
                out = analyzer.run(ctx)
            except Exception:
                log.exception("analyzer %s crashed", analyzer.name)
                out = AnalyzerOutput.without_findings(
                    analyzer.name, "failed", "analyzer crashed unexpectedly (see server log)",
                    duration_ms=int((time.monotonic() - began) * 1000),
                )
            findings.extend(out.findings)
            results.append(out.result)
        return findings, results

    @staticmethod
    def _finalize_findings(root: Path, findings: list[Finding]) -> list[Finding]:
        """Attach bounded source snippets and order most severe first."""
        enriched = []
        lines: list[str] = []
        current = None
        for f in sorted(findings, key=lambda f: f.file_path):  # read each file once, and hold only one in memory
            if f.file_path != current:
                current, lines = f.file_path, read_source_lines(root, f.file_path)
            snippet, start = snippet_around(lines, f.line)
            enriched.append(f.model_copy(update={"snippet": snippet, "snippet_start_line": start}))
        enriched.sort(key=lambda f: (-SEVERITY_RANK[f.severity], f.file_path, f.line, f.rule_id))
        return enriched

    def get_scan(self, scan_id: str) -> dict[str, Any]:
        scan = self.store.get_scan(scan_id)
        if scan is None:
            raise NotFound("scan_not_found", "Scan not found.")
        return scan

    def list_scans(self, repository_id: str | None = None) -> list[dict[str, Any]]:
        return self.store.list_scans(repository_id)

    def list_findings(self, scan_id: str, **filters: Any) -> dict[str, Any]:
        self.get_scan(scan_id)
        items, total = self.store.list_findings(scan_id, **filters)
        return {
            "items": items,
            "total": total,
            "page": max(1, filters.get("page", 1)),
            "counts": self.store.finding_counts(scan_id),
        }

    # -- analytics / reports / data -------------------------------------------

    @staticmethod
    def _parse_day(value: str, name: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise InvalidRequest("invalid_date", f"'{name}' must be a date like 2026-01-31.") from None

    def analytics(
        self, repository_id: str | None = None, since: str | None = None, until: str | None = None
    ) -> dict[str, Any]:
        """Dates are UTC days; ``until`` is inclusive."""
        if repository_id:
            self.get_repository(repository_id)
        start = self._parse_day(since, "since") if since else None
        end = self._parse_day(until, "until") if until else None
        if start and end and start > end:
            raise InvalidRequest("invalid_date_range", "'since' must not be after 'until'.")
        return self.store.analytics(
            repository_id=repository_id,
            since=start.isoformat() if start else None,
            until_exclusive=(end + timedelta(days=1)).isoformat() if end else None,
        )

    def build_report(self, scan_id: str) -> dict[str, Any]:
        scan = self.get_scan(scan_id)
        if scan["status"] == "running":
            raise Conflict("scan_running", "The scan has not finished yet.")
        return self.review.build_report(scan_id, self.get_repository(scan["repository_id"]), scan)

    def clear_scan_history(self) -> int:
        """Delete all scans and findings. Repositories, proposals and test suggestions are kept."""
        return self.store.clear_scan_history()

    # -- status -------------------------------------------------------------

    def system_status(self) -> dict[str, Any]:
        return {
            "analyzers": [a.probe().model_dump() for a in self.analyzers],
            "ai": self.review.ai_status(),
            "supported_languages": ["python"],
        }
