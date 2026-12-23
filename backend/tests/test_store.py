from __future__ import annotations

import json
import sqlite3

import pytest

from repoguardian.scanner.models import Finding
from repoguardian.storage.store import MAX_PAGE_SIZE, Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "db" / "rg.sqlite3")
    s.migrate()
    return s


def repo_row(repo_id="r1", **overrides):
    row = {
        "id": repo_id, "name": "demo", "source": "zip", "source_ref": None,
        "imported_at": "2026-01-01T00:00:00+00:00", "file_count": 2, "total_bytes": 20,
        "primary_language": "Python", "skipped_json": json.dumps({"disallowed_extension": 1}),
        "storage_path": f"repos/{repo_id}/src",
    }  # fmt: skip
    return {**row, **overrides}


def finding(severity="low", rule="F401", file="a.py", line=1, tool="ruff", message="unused import"):
    return Finding(
        tool=tool, rule_id=rule, file_path=file, line=line, column=1, severity=severity,
        severity_basis="test", message=message, native={"k": "v"},
    )  # fmt: skip


def seed(store, findings, repo_id="r1", scan_id="s1"):
    store.create_repository(repo_row(repo_id), [("a.py", 10, "Python"), ("b.py", 10, "Python")])
    store.create_scan(scan_id, repo_id, "2026-01-01T00:00:01+00:00", {"analyzers": ["ruff"]})
    store.add_findings(scan_id, repo_id, findings)
    store.finish_scan(
        scan_id, status="completed", files_analyzed=2, finding_count=len(findings),
        duration_ms=5, analyzers=[{"tool": "ruff", "status": "ok"}], truncated=False,
    )  # fmt: skip


def raw(store, sql, params=()):
    conn = sqlite3.connect(store.db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.fetchall()
    finally:
        conn.close()


def test_migrate_is_idempotent(tmp_path):
    s = Store(tmp_path / "rg.sqlite3")
    assert s.migrate() == [1, 2, 3]
    assert s.migrate() == []
    assert raw(s, "SELECT version FROM schema_migrations ORDER BY version") == [(1,), (2,), (3,)]


def test_schema_has_expected_tables_and_indexes(store):
    tables = {r[0] for r in raw(store, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "repositories", "repository_files", "scans", "findings", "schema_migrations",
        "finding_explanations", "fix_proposals", "test_suggestions", "application_settings",
    } <= tables  # fmt: skip
    indexes = {r[0] for r in raw(store, "SELECT name FROM sqlite_master WHERE type='index'")}
    assert {"idx_findings_scan", "idx_findings_scan_severity", "idx_scans_repo_started"} <= indexes


def test_foreign_keys_are_enforced(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.create_scan("s1", "no-such-repo", "2026-01-01T00:00:00+00:00", {})


def test_check_constraints_reject_bad_values(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.create_repository(repo_row(source="ftp"), [])
    seed(store, [])
    with pytest.raises(sqlite3.IntegrityError):
        raw(
            store,
            "INSERT INTO findings (id, repository_id, scan_id, tool, rule_id, file_path, line, severity, "
            "severity_basis, message) VALUES ('x','r1','s1','t','r','f',1,'catastrophic','b','m')",
        )


def test_failed_repository_insert_is_rolled_back(store):
    # Second file row violates UNIQUE(repository_id, path): the repository row must not survive.
    with pytest.raises(sqlite3.IntegrityError):
        store.create_repository(repo_row(), [("a.py", 1, None), ("a.py", 2, None)])
    assert store.get_repository("r1") is None


def test_repository_roundtrip_and_latest_scan_summary(store):
    seed(store, [finding(), finding(severity="high", rule="E902")])
    repo = store.get_repository("r1")
    assert repo["skipped"] == {"disallowed_extension": 1}
    assert repo["latest_scan_id"] == "s1"
    assert repo["latest_finding_count"] == 2
    assert [r["id"] for r in store.list_repositories()] == ["r1"]
    assert store.get_repository("missing") is None


def test_scan_roundtrip(store):
    seed(store, [finding()])
    scan = store.get_scan("s1")
    assert scan["status"] == "completed" and scan["truncated"] is False
    assert scan["config"] == {"analyzers": ["ruff"]}
    assert scan["analyzers"] == [{"tool": "ruff", "status": "ok"}]
    assert [s["id"] for s in store.list_scans("r1")] == ["s1"]
    assert store.list_scans("other") == []


def test_delete_cascades_to_files_scans_and_findings(store):
    seed(store, [finding(), finding(line=2)])
    assert store.delete_repository("r1") is True
    for table in ("repository_files", "scans", "findings"):
        assert raw(store, f"SELECT COUNT(*) FROM {table}") == [(0,)]
    assert store.delete_repository("r1") is False


class TestListFindings:
    @pytest.fixture
    def seeded(self, store):
        seed(
            store,
            [
                finding("low", "F401", "pkg/a.py", 3, "ruff", "`os` imported but unused"),
                finding("high", "B602", "pkg/run.py", 10, "bandit", "shell=True identified"),
                finding("medium", "F821", "b.py", 7, "ruff", "Undefined name `x`"),
                finding("info", "RG001", "pkg/a.py", 1, "rg-ast", "Function is 120 lines long"),
                finding("low", "B006", "100%_done.py", 2, "ruff", "mutable default"),
            ],
        )
        return store

    def test_default_sort_is_most_severe_first(self, seeded):
        items, total = seeded.list_findings("s1")
        assert total == 5
        assert [i["severity"] for i in items] == ["high", "medium", "low", "low", "info"]

    def test_column_and_native_are_decoded(self, seeded):
        item = seeded.list_findings("s1")[0][0]
        assert item["column"] == 1 and item["native"] == {"k": "v"} and "column_no" not in item

    def test_filters(self, seeded):
        assert seeded.list_findings("s1", severities=["high", "medium"])[1] == 2
        assert seeded.list_findings("s1", tool="ruff")[1] == 3
        assert seeded.list_findings("s1", rule_id="F821")[1] == 1
        assert seeded.list_findings("s1", file_contains="pkg/")[1] == 3
        assert seeded.list_findings("s1", review_status="open")[1] == 5
        assert seeded.list_findings("s1", review_status="fixed")[1] == 0
        assert seeded.list_findings("s1", q="undefined")[1] == 1

    def test_like_wildcards_are_matched_literally(self, seeded):
        assert seeded.list_findings("s1", file_contains="%")[1] == 1  # only "100%_done.py"
        assert seeded.list_findings("s1", file_contains="_")[1] == 1
        assert seeded.list_findings("s1", q="100%")[1] == 1

    def test_sql_injection_attempts_are_inert(self, seeded):
        items, total = seeded.list_findings("s1", q="'; DROP TABLE findings; --")
        assert (items, total) == ([], 0)
        assert seeded.list_findings("s1", tool="ruff' OR '1'='1")[1] == 0
        assert seeded.list_findings("s1")[1] == 5

    def test_pagination(self, seeded):
        page1, total = seeded.list_findings("s1", page=1, page_size=2)
        page2, _ = seeded.list_findings("s1", page=2, page_size=2)
        page3, _ = seeded.list_findings("s1", page=3, page_size=2)
        assert total == 5 and (len(page1), len(page2), len(page3)) == (2, 2, 1)
        assert len({i["id"] for i in page1 + page2 + page3}) == 5

    def test_page_size_is_clamped(self, seeded):
        assert MAX_PAGE_SIZE == 200
        assert len(seeded.list_findings("s1", page_size=10_000)[0]) == 5

    def test_sort_options(self, seeded):
        by_line = [i["line"] for i in seeded.list_findings("s1", sort="line", direction="asc")[0]]
        assert by_line == sorted(by_line)
        by_file = [i["file_path"] for i in seeded.list_findings("s1", sort="file_path", direction="asc")[0]]
        assert by_file == sorted(by_file)

    @pytest.mark.parametrize(("sort", "direction"), [("message; DROP TABLE x", "asc"), ("severity", "sideways")])
    def test_invalid_sort_or_direction_is_rejected(self, seeded, sort, direction):
        with pytest.raises(ValueError):
            seeded.list_findings("s1", sort=sort, direction=direction)

    def test_counts(self, seeded):
        counts = seeded.finding_counts("s1")
        assert counts["by_severity"] == {"high": 1, "medium": 1, "low": 2, "info": 1}
        assert counts["by_tool"] == {"ruff": 3, "bandit": 1, "rg-ast": 1}
