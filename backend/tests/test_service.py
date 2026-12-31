"""End-to-end tests of the application service (import -> scan -> findings -> delete).

Uses the real Ruff binary. Bandit is forced "unavailable" so
results do not depend on whether it happens to be installed.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import Counter

import pytest

from repoguardian.core.config import AISettings, ScanLimits, Settings
from repoguardian.core.errors import ArchiveRejected, NotFound, ScanBusy
from repoguardian.scanner.ast_analyzer import AstAnalyzer
from repoguardian.scanner.bandit_analyzer import BanditAnalyzer
from repoguardian.scanner.base import Analyzer, AnalyzerOutput
from repoguardian.scanner.limits import share_limit
from repoguardian.scanner.models import AnalyzerResult, Finding, ToolInfo
from repoguardian.scanner.ruff_analyzer import RuffAnalyzer
from repoguardian.services import RepoGuardianService
from repoguardian.storage.store import Store
from tests.helpers import FIXTURE_REPO, make_zip


def build_service(tmp_path, analyzers, ai=None, ai_client=None, **scan_limits):
    # AI defaults to disabled so tests never touch a real Ollama that may be running on this machine.
    settings = Settings(
        data_dir=tmp_path / "data",
        scan_limits=ScanLimits(**scan_limits),
        ai=ai or AISettings(enabled=False),
    )
    settings.ensure_dirs()
    store = Store(settings.db_path)
    store.migrate()
    return RepoGuardianService(settings, store, analyzers, ai_client)


@pytest.fixture
def service(tmp_path):
    return build_service(tmp_path, [RuffAnalyzer(), BanditAnalyzer(command=None), AstAnalyzer()])


@pytest.fixture
def repo(service, tmp_path):
    archive = make_zip(tmp_path / "demo-project.zip", dict(FIXTURE_REPO))
    return service.import_zip(archive)


class FakeAnalyzer(Analyzer):
    name = "fake"

    def __init__(self, findings=(), crash=False):
        self._findings = list(findings)
        self._crash = crash

    def probe(self):
        return ToolInfo(name=self.name, available=True, version="0")

    def run(self, ctx):
        if self._crash:
            raise RuntimeError("boom: secret internal detail")
        return AnalyzerOutput(
            findings=self._findings,
            result=AnalyzerResult(tool=self.name, status="ok", finding_count=len(self._findings)),
        )


def fake_finding(i):
    return Finding(
        tool="fake", rule_id=f"X{i}", file_path="nope.py", line=1, severity="low",
        severity_basis="test", message=f"finding {i}",
    )  # fmt: skip


# -- import ---------------------------------------------------------------


def test_import_records_repository_and_stores_files(service, repo):
    assert repo["name"] == "demo-project"
    assert repo["source"] == "zip" and repo["primary_language"] == "Python"
    assert repo["file_count"] == len(FIXTURE_REPO)
    assert (service.settings.data_dir / repo["storage_path"] / "app.py").is_file()
    assert repo["latest_scan_id"] is None


def test_import_name_is_cleaned(service, tmp_path):
    archive = make_zip(tmp_path / "x.zip", {"a.py": "x = 1\n"})
    repo = service.import_zip(archive, name="  evil\x00\x1b[31mname\n  ")
    assert repo["name"] == "evil[31mname"
    assert service.import_zip(archive, name="\x00\x01")["name"] == "x"  # falls back to the file stem


def test_rejected_import_leaves_no_trace(service, tmp_path):
    archive = make_zip(tmp_path / "evil.zip", {"ok.py": "x = 1\n", "../escape.py": "x = 1\n"})
    with pytest.raises(ArchiveRejected) as exc:
        service.import_zip(archive)
    assert exc.value.code == "path_traversal"
    assert service.list_repositories() == []
    assert list(service.settings.repos_dir.iterdir()) == []
    assert not list(tmp_path.rglob("escape.py"))


# -- scan -----------------------------------------------------------------


def test_scan_end_to_end(service, repo):
    scan = service.run_scan(repo["id"])

    assert scan["status"] == "completed_with_warnings"  # bandit forced unavailable
    statuses = {a["tool"]: a["status"] for a in scan["analyzers"]}
    assert statuses == {"ruff": "ok", "bandit": "unavailable", "rg-ast": "ok"}
    assert scan["files_analyzed"] == 2  # app.py and broken.py
    assert scan["config"]["ignore_inline_suppressions"] is True
    assert scan["duration_ms"] >= 0 and scan["finished_at"]

    result = service.list_findings(scan["id"])
    assert result["total"] == scan["finding_count"] >= 5
    assert result["counts"]["by_tool"]["ruff"] >= 5
    # Most severe first: the syntax errors in broken.py.
    assert result["items"][0]["severity"] == "high" and result["items"][0]["file_path"] == "broken.py"

    f821 = next(i for i in result["items"] if i["rule_id"] == "F821")
    assert "undefined_name" in f821["snippet"]
    assert f821["snippet_start_line"] == 4
    assert f821["review_status"] == "open"

    updated = service.get_repository(repo["id"])
    assert updated["latest_scan_id"] == scan["id"]
    assert updated["latest_finding_count"] == scan["finding_count"]


def test_scan_filters_through_service(service, repo):
    scan = service.run_scan(repo["id"])
    high = service.list_findings(scan["id"], severities=["high"])
    assert high["total"] > 0 and all(i["severity"] == "high" for i in high["items"])
    only_app = service.list_findings(scan["id"], file_contains="app.py")
    assert {i["file_path"] for i in only_app["items"]} == {"app.py"}


def test_scan_with_no_working_analyzer_is_marked_failed(tmp_path):
    svc = build_service(tmp_path, [BanditAnalyzer(command=None)])
    repo = svc.import_zip(make_zip(tmp_path / "r.zip", {"a.py": "x = 1\n"}))
    scan = svc.run_scan(repo["id"])
    assert scan["status"] == "failed"
    assert scan["finding_count"] == 0
    assert scan["analyzers"][0]["status"] == "unavailable"


def test_analyzer_crash_is_contained_and_does_not_leak_details(tmp_path):
    svc = build_service(tmp_path, [FakeAnalyzer(crash=True), FakeAnalyzer([fake_finding(1)])])
    repo = svc.import_zip(make_zip(tmp_path / "r.zip", {"a.py": "x = 1\n"}))
    scan = svc.run_scan(repo["id"])
    assert scan["status"] == "completed_with_warnings"
    crashed, healthy = scan["analyzers"]
    assert crashed["status"] == "failed" and "boom" not in (crashed["detail"] or "")
    assert healthy["status"] == "ok" and scan["finding_count"] == 1


def test_finding_cap_marks_scan_truncated(tmp_path):
    svc = build_service(tmp_path, [FakeAnalyzer([fake_finding(i) for i in range(5)])], max_findings=2)
    repo = svc.import_zip(make_zip(tmp_path / "r.zip", {"a.py": "x = 1\n"}))
    scan = svc.run_scan(repo["id"])
    assert scan["truncated"] is True and scan["finding_count"] == 2
    assert svc.list_findings(scan["id"])["total"] == 2


def test_finding_cap_is_shared_between_the_files():
    def make(path, count, severity="low"):
        return [fake_finding(i).model_copy(update={"file_path": path, "severity": severity}) for i in range(count)]

    findings = [*make("noisy.py", 50, "high"), *make("a.py", 3), *make("b.py", 1, "info"), *make("c.py", 20, "medium")]
    kept, dropped = share_limit(findings, 20)
    count = Counter(f.file_path for f in kept)
    assert len(kept) == 20 and len(kept) + len(dropped) == len(findings)
    assert count["a.py"] == 3 and count["b.py"] == 1 and count["noisy.py"] == count["c.py"] == 8
    assert share_limit(findings, 74) == (findings, [])
    # More files than places: the most severe findings win, and nothing is lost without being counted.
    kept, dropped = share_limit([*make("low.py", 1), *make("high.py", 1, "high"), *make("mid.py", 1, "medium")], 2)
    assert [f.file_path for f in kept] == ["high.py", "mid.py"] and [f.file_path for f in dropped] == ["low.py"]


def test_only_one_scan_runs_at_a_time(tmp_path):
    started, release = threading.Event(), threading.Event()

    class Blocking(FakeAnalyzer):
        def run(self, ctx):
            started.set()
            assert release.wait(timeout=20)
            return super().run(ctx)

    svc = build_service(tmp_path, [Blocking()])
    repo = svc.import_zip(make_zip(tmp_path / "r.zip", {"a.py": "x = 1\n"}))
    results = {}
    worker = threading.Thread(target=lambda: results.setdefault("scan", svc.run_scan(repo["id"])))
    worker.start()
    try:
        assert started.wait(timeout=20)
        with pytest.raises(ScanBusy) as exc:
            svc.run_scan(repo["id"])
        assert exc.value.code == "scan_in_progress"
    finally:
        release.set()
        worker.join(timeout=20)
    assert results["scan"]["status"] == "completed"
    assert svc.run_scan(repo["id"])["status"] == "completed"  # the slot was released


def test_unknown_ids_raise_not_found(service):
    with pytest.raises(NotFound):
        service.run_scan("nope")
    with pytest.raises(NotFound):
        service.get_scan("nope")
    with pytest.raises(NotFound):
        service.list_findings("nope")
    with pytest.raises(NotFound):
        service.delete_repository("nope")


def test_scan_refuses_storage_path_outside_repos_dir(service, repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.py").write_text("x = 1\n")
    conn = sqlite3.connect(service.settings.db_path)
    conn.execute("UPDATE repositories SET storage_path = ? WHERE id = ?", ("../../outside", repo["id"]))
    conn.commit()
    conn.close()
    with pytest.raises(NotFound) as exc:
        service.run_scan(repo["id"])
    assert exc.value.code == "repository_files_missing"


# -- delete / housekeeping --------------------------------------------------


def test_delete_removes_files_and_rows(service, repo):
    scan = service.run_scan(repo["id"])
    repo_dir = service.settings.repos_dir / repo["id"]
    assert repo_dir.is_dir()

    service.delete_repository(repo["id"])

    assert not repo_dir.exists()
    assert service.list_repositories() == []
    with pytest.raises(NotFound):
        service.get_scan(scan["id"])  # scans and findings cascaded away


def test_cleanup_stale_removes_leftovers_only(service, repo):
    (service.settings.tmp_dir / "upload-abc.zip").write_bytes(b"PK")
    stale = service.settings.repos_dir / "abc" / ".src.1234abcd.partial"
    stale.mkdir(parents=True)
    service.cleanup_stale()
    assert list(service.settings.tmp_dir.iterdir()) == []
    assert not stale.exists()
    assert (service.settings.repos_dir / repo["id"] / "src" / "app.py").is_file()  # real repos untouched


def test_system_status_reports_tools_honestly(service):
    status = service.system_status()
    tools = {t["name"]: t for t in status["analyzers"]}
    assert tools["bandit"]["available"] is False and tools["bandit"]["detail"]
    assert tools["rg-ast"]["available"] is True
    assert status["ai"] == {"enabled": False, "state": "disabled", "detail": "AI features are turned off."}
    assert status["supported_languages"] == ["python"]
