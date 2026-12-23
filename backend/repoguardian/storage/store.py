"""SQLite persistence using the standard library.

DEVIATION FROM SPEC: the spec names SQLAlchemy + Alembic. Neither was
installed in the build environment, so this layer uses `sqlite3` with plain
numbered SQL migrations. All database access is confined to `Store`, so
moving to SQLAlchemy later is a local change. See docs/ARCHITECTURE.md.

Every query is parameterised. Sort columns come from a whitelist.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from repoguardian.core.util import new_id, utcnow_iso
from repoguardian.scanner.models import Finding

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_SORTABLE = {
    "severity": "CASE severity WHEN 'high' THEN 3 WHEN 'medium' THEN 2 WHEN 'low' THEN 1 ELSE 0 END",
    "rule_id": "rule_id",
    "file_path": "file_path",
    "line": "line",
    "tool": "tool",
    "review_status": "review_status",
}
MAX_PAGE_SIZE = 200
REVIEW_STATUSES = ("open", "confirmed", "false_positive", "accepted_risk", "fixed")

# Most recent scan per repository. rowid breaks ties between scans started in the same instant.
_LATEST_SCAN = (
    "(SELECT s.{col} FROM scans s WHERE s.repository_id = r.id "
    "ORDER BY s.started_at DESC, s.rowid DESC LIMIT 1) AS {alias}"
)
_REPO_SELECT_SQL = (
    "SELECT r.*, "
    + ", ".join(
        _LATEST_SCAN.format(col=col, alias=alias)
        for col, alias in (
            ("id", "latest_scan_id"),
            ("started_at", "latest_scan_at"),
            ("finding_count", "latest_finding_count"),
        )
    )
    + " FROM repositories r"
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Store:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    # -- connection helpers -------------------------------------------------

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    # -- migrations ---------------------------------------------------------

    def migrate(self) -> list[int]:
        """Apply pending migrations in order. Idempotent. Returns versions applied now."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        applied_now: list[int] = []
        with self._conn() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            done = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
            for path in sorted(_MIGRATIONS_DIR.glob("*.sql")):
                version = int(path.name.split("_", 1)[0])
                if version in done:
                    continue
                sql = path.read_text(encoding="utf-8")
                script = (
                    f"BEGIN;\n{sql}\n"
                    f"INSERT INTO schema_migrations(version, name, applied_at) "
                    f"VALUES ({version}, '{path.name}', '{utcnow_iso()}');\nCOMMIT;"
                )
                try:
                    conn.executescript(script)
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
                applied_now.append(version)
        return applied_now

    # -- repositories -------------------------------------------------------

    def create_repository(self, repo: dict[str, Any], files: Sequence[tuple[str, int, str | None]]) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO repositories (id, name, source, source_ref, imported_at, file_count, "
                "total_bytes, primary_language, skipped_json, storage_path) "
                "VALUES (:id, :name, :source, :source_ref, :imported_at, :file_count, :total_bytes, "
                ":primary_language, :skipped_json, :storage_path)",
                repo,
            )
            conn.executemany(
                "INSERT INTO repository_files (repository_id, path, size_bytes, language) VALUES (?, ?, ?, ?)",
                [(repo["id"], p, s, lang) for p, s, lang in files],
            )

    @staticmethod
    def _repo_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["skipped"] = json.loads(data.pop("skipped_json"))
        return data

    _REPO_SELECT = _REPO_SELECT_SQL

    def list_repositories(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(f"{self._REPO_SELECT} ORDER BY r.imported_at DESC").fetchall()
        return [self._repo_dict(r) for r in rows]

    def get_repository(self, repo_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(f"{self._REPO_SELECT} WHERE r.id = ?", (repo_id,)).fetchone()
        return self._repo_dict(row) if row else None

    def file_paths(self, repo_id: str) -> list[str]:
        with self._conn() as conn:
            rows = conn.execute("SELECT path FROM repository_files WHERE repository_id = ?", (repo_id,)).fetchall()
        return [r["path"] for r in rows]

    def delete_repository(self, repo_id: str) -> bool:
        with self._tx() as conn:
            return conn.execute("DELETE FROM repositories WHERE id = ?", (repo_id,)).rowcount > 0

    # -- scans --------------------------------------------------------------

    def create_scan(self, scan_id: str, repo_id: str, started_at: str, config: dict[str, Any]) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO scans (id, repository_id, started_at, status, config_json) "
                "VALUES (?, ?, ?, 'running', ?)",
                (scan_id, repo_id, started_at, json.dumps(config)),
            )

    def finish_scan(
        self,
        scan_id: str,
        *,
        status: str,
        files_analyzed: int,
        finding_count: int,
        duration_ms: int,
        analyzers: list[dict[str, Any]],
        truncated: bool,
        error: str | None = None,
    ) -> None:
        with self._tx() as conn:
            conn.execute(
                "UPDATE scans SET status = ?, finished_at = ?, files_analyzed = ?, finding_count = ?, "
                "duration_ms = ?, analyzers_json = ?, truncated = ?, error = ? WHERE id = ?",
                (status, utcnow_iso(), files_analyzed, finding_count, duration_ms,
                 json.dumps(analyzers), int(truncated), error, scan_id),
            )

    @staticmethod
    def _scan_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["config"] = json.loads(data.pop("config_json"))
        data["analyzers"] = json.loads(data.pop("analyzers_json"))
        data["truncated"] = bool(data["truncated"])
        return data

    def get_scan(self, scan_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        return self._scan_dict(row) if row else None

    def list_scans(self, repository_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        sql = "SELECT * FROM scans"
        params: list[Any] = []
        if repository_id:
            sql += " WHERE repository_id = ?"
            params.append(repository_id)
        sql += " ORDER BY started_at DESC, rowid DESC LIMIT ?"
        params.append(max(1, min(limit, 500)))
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._scan_dict(r) for r in rows]

    # -- findings -----------------------------------------------------------

    def add_findings(self, scan_id: str, repo_id: str, findings: Sequence[Finding]) -> None:
        rows = [
            (
                new_id(), repo_id, scan_id, f.tool, f.rule_id, f.file_path, f.line, f.column,
                f.severity, f.severity_basis, f.confidence, f.message, f.snippet,
                f.snippet_start_line, f.remediation_ref, json.dumps(f.native, default=str),
            )
            for f in findings
        ]
        with self._tx() as conn:
            conn.executemany(
                "INSERT INTO findings (id, repository_id, scan_id, tool, rule_id, file_path, line, "
                "column_no, severity, severity_basis, confidence, message, snippet, snippet_start_line, "
                "remediation_ref, native_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

    @staticmethod
    def _finding_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["column"] = data.pop("column_no")
        data["native"] = json.loads(data.pop("native_json"))
        return data

    def list_findings(
        self,
        scan_id: str,
        *,
        severities: Sequence[str] | None = None,
        tool: str | None = None,
        rule_id: str | None = None,
        file_contains: str | None = None,
        review_status: str | None = None,
        q: str | None = None,
        sort: str = "severity",
        direction: str = "desc",
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        if sort not in _SORTABLE:
            raise ValueError(f"cannot sort by {sort!r}; allowed: {', '.join(sorted(_SORTABLE))}")
        if direction not in ("asc", "desc"):
            raise ValueError("direction must be 'asc' or 'desc'")
        page = max(1, page)
        page_size = max(1, min(page_size, MAX_PAGE_SIZE))

        where = ["scan_id = ?"]
        params: list[Any] = [scan_id]
        if severities:
            where.append(f"severity IN ({','.join('?' * len(severities))})")
            params.extend(severities)
        if tool:
            where.append("tool = ?")
            params.append(tool)
        if rule_id:
            where.append("rule_id = ?")
            params.append(rule_id)
        if review_status:
            where.append("review_status = ?")
            params.append(review_status)
        if file_contains:
            where.append("file_path LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(file_contains)}%")
        if q:
            like = f"%{_escape_like(q)}%"
            where.append("(message LIKE ? ESCAPE '\\' OR rule_id LIKE ? ESCAPE '\\' OR file_path LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        clause = " AND ".join(where)
        order = f"{_SORTABLE[sort]} {direction.upper()}, file_path ASC, line ASC, id ASC"

        with self._conn() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM findings WHERE {clause}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM findings WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?",
                [*params, page_size, (page - 1) * page_size],
            ).fetchall()
        return [self._finding_dict(r) for r in rows], total

    def finding_counts(self, scan_id: str) -> dict[str, dict[str, int]]:
        """Counts by severity and by tool for one scan."""
        with self._conn() as conn:
            by_severity = {
                r["severity"]: r["n"]
                for r in conn.execute(
                    "SELECT severity, COUNT(*) AS n FROM findings WHERE scan_id = ? GROUP BY severity", (scan_id,)
                )
            }
            by_tool = {
                r["tool"]: r["n"]
                for r in conn.execute(
                    "SELECT tool, COUNT(*) AS n FROM findings WHERE scan_id = ? GROUP BY tool", (scan_id,)
                )
            }
        return {"by_severity": by_severity, "by_tool": by_tool}

    def get_finding(self, finding_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM findings WHERE id = ?", (finding_id,)).fetchone()
        return self._finding_dict(row) if row else None

    def set_review_status(self, finding_id: str, status: str) -> bool:
        if status not in REVIEW_STATUSES:
            raise ValueError(f"review_status must be one of: {', '.join(REVIEW_STATUSES)}")
        with self._tx() as conn:
            return conn.execute("UPDATE findings SET review_status = ? WHERE id = ?", (status, finding_id)).rowcount > 0

    def all_findings(self, scan_id: str, limit: int = 5000) -> list[dict[str, Any]]:
        """Every finding of a scan, most severe first (used by reports)."""
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM findings WHERE scan_id = ? ORDER BY {_SORTABLE['severity']} DESC, file_path, line, id LIMIT ?",
                (scan_id, limit),
            ).fetchall()
        return [self._finding_dict(r) for r in rows]

    def finding_files(self, scan_id: str, limit: int = 2000) -> list[dict[str, Any]]:
        """Distinct files with findings in a scan, with counts (feeds the Findings Explorer file tree)."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT file_path, COUNT(*) AS count FROM findings WHERE scan_id = ? GROUP BY file_path "
                "ORDER BY file_path LIMIT ?",
                (scan_id, limit),
            ).fetchall()
        return [{"file_path": r["file_path"], "count": r["count"]} for r in rows]

    # -- settings / export ------------------------------------------------------

    def save_settings(self, values: dict[str, Any]) -> None:
        now = utcnow_iso()
        with self._tx() as conn:
            conn.executemany(
                "INSERT INTO application_settings (key, value_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
                [(k, json.dumps(v), now) for k, v in values.items()],
            )

    def load_settings(self) -> dict[str, Any]:
        with self._conn() as conn:
            rows = conn.execute("SELECT key, value_json FROM application_settings").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}

    _EXPORT_TABLES = (
        "repositories", "repository_files", "scans", "findings", "finding_explanations", "fix_proposals",
        "test_suggestions",
    )  # fmt: skip

    def export_all(self) -> dict[str, list[dict[str, Any]]]:
        """Every user-data table, with ``*_json`` columns decoded. Table names are constants, not input."""
        out: dict[str, list[dict[str, Any]]] = {}
        with self._conn() as conn:
            for table in self._EXPORT_TABLES:
                rows = []
                for row in conn.execute(f"SELECT * FROM {table}"):
                    item = dict(row)
                    for key in [k for k in item if k.endswith("_json")]:
                        item[key[: -len("_json")]] = json.loads(item.pop(key))
                    rows.append(item)
                out[table] = rows
        return out

    def clear_scan_history(self) -> int:
        """Delete every scan (and its findings). Repositories and proposals are kept."""
        with self._tx() as conn:
            return conn.execute("DELETE FROM scans").rowcount

    # -- AI explanations ------------------------------------------------------

    def save_explanation(self, finding_id: str, model: str, response: dict[str, Any], created_at: str) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO finding_explanations (finding_id, model, created_at, response_json) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(finding_id) DO UPDATE SET model = excluded.model, created_at = excluded.created_at, "
                "response_json = excluded.response_json",
                (finding_id, model, created_at, json.dumps(response)),
            )

    @staticmethod
    def _explanation_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["response"] = json.loads(data.pop("response_json"))
        return data

    def get_explanation(self, finding_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM finding_explanations WHERE finding_id = ?", (finding_id,)).fetchone()
        return self._explanation_dict(row) if row else None

    def explanations_for_scan(self, scan_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT e.* FROM finding_explanations e JOIN findings f ON f.id = e.finding_id WHERE f.scan_id = ?",
                (scan_id,),
            ).fetchall()
        return [self._explanation_dict(r) for r in rows]

    # -- fix proposals --------------------------------------------------------

    @staticmethod
    def _proposal_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["details"] = json.loads(data.pop("details_json"))
        data["validation"] = json.loads(data.pop("validation_json"))
        return data

    def create_proposal(self, p: dict[str, Any]) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO fix_proposals (id, repository_id, finding_id, file_path, base_sha256, proposed_content, "
                "diff_text, source, model, details_json, validation_json, created_at) "
                "VALUES (:id, :repository_id, :finding_id, :file_path, :base_sha256, :proposed_content, :diff_text, "
                ":source, :model, :details_json, :validation_json, :created_at)",
                p,
            )

    def get_proposal(self, proposal_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM fix_proposals WHERE id = ?", (proposal_id,)).fetchone()
        return self._proposal_dict(row) if row else None

    def list_proposals(
        self,
        *,
        repository_id: str | None = None,
        finding_id: str | None = None,
        status: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        where, params = ["1 = 1"], []
        for column, value in (("repository_id", repository_id), ("finding_id", finding_id), ("status", status)):
            if value:
                where.append(f"{column} = ?")
                params.append(value)
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM fix_proposals WHERE {' AND '.join(where)} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                [*params, max(1, min(limit, 500))],
            ).fetchall()
        return [self._proposal_dict(r) for r in rows]

    def proposals_for_scan(self, scan_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT p.* FROM fix_proposals p JOIN findings f ON f.id = p.finding_id WHERE f.scan_id = ? "
                "ORDER BY p.created_at, p.rowid",
                (scan_id,),
            ).fetchall()
        return [self._proposal_dict(r) for r in rows]

    def decide_proposal(self, proposal_id: str, status: str, decided_at: str) -> bool:
        """Move a proposal out of 'proposed'. Returns False if it was already decided or is missing."""
        if status not in ("approved", "rejected"):
            raise ValueError("status must be 'approved' or 'rejected'")
        with self._tx() as conn:
            return (
                conn.execute(
                    "UPDATE fix_proposals SET status = ?, decided_at = ? WHERE id = ? AND status = 'proposed'",
                    (status, decided_at, proposal_id),
                ).rowcount
                > 0
            )

    # -- test suggestions -----------------------------------------------------

    @staticmethod
    def _test_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["details"] = json.loads(data.pop("details_json"))
        return data

    def create_test_suggestion(self, t: dict[str, Any]) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO test_suggestions (id, repository_id, finding_id, file_path, test_code, details_json, "
                "model, created_at, updated_at) VALUES (:id, :repository_id, :finding_id, :file_path, :test_code, "
                ":details_json, :model, :created_at, :updated_at)",
                t,
            )

    def get_test_suggestion(self, suggestion_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM test_suggestions WHERE id = ?", (suggestion_id,)).fetchone()
        return self._test_dict(row) if row else None

    def list_test_suggestions(
        self, *, repository_id: str | None = None, finding_id: str | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        where, params = ["1 = 1"], []
        for column, value in (("repository_id", repository_id), ("finding_id", finding_id)):
            if value:
                where.append(f"{column} = ?")
                params.append(value)
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM test_suggestions WHERE {' AND '.join(where)} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                [*params, max(1, min(limit, 500))],
            ).fetchall()
        return [self._test_dict(r) for r in rows]

    def update_test_code(self, suggestion_id: str, test_code: str, updated_at: str) -> bool:
        with self._tx() as conn:
            return (
                conn.execute(
                    "UPDATE test_suggestions SET test_code = ?, updated_at = ? WHERE id = ?",
                    (test_code, updated_at, suggestion_id),
                ).rowcount
                > 0
            )

    # -- analytics ------------------------------------------------------------

    def analytics(
        self, *, repository_id: str | None = None, since: str | None = None, until_exclusive: str | None = None
    ) -> dict[str, Any]:
        """Aggregates over real stored data only. ``since``/``until_exclusive`` are ISO strings.

        Distribution charts use the *latest finished scan of each repository in range*, so a
        repository scanned ten times is not counted ten times. History lists every scan.
        """
        scan_where, scan_params = ["status != 'running'"], []
        if repository_id:
            scan_where.append("repository_id = ?")
            scan_params.append(repository_id)
        if since:
            scan_where.append("started_at >= ?")
            scan_params.append(since)
        if until_exclusive:
            scan_where.append("started_at < ?")
            scan_params.append(until_exclusive)
        with self._conn() as conn:
            history = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, repository_id, started_at, status, files_analyzed, finding_count, duration_ms "
                    f"FROM scans WHERE {' AND '.join(scan_where)} ORDER BY started_at ASC, rowid ASC",
                    scan_params,
                )
            ]
            latest: dict[str, str] = {}
            for scan in history:  # ascending, so the last one per repository wins
                latest[scan["repository_id"]] = scan["id"]
            latest_ids = list(latest.values())

            def grouped(column: str, limit: int | None = None) -> list[dict[str, Any]]:
                if not latest_ids:
                    return []
                marks = ",".join("?" * len(latest_ids))
                tail = f" LIMIT {int(limit)}" if limit else ""
                rows = conn.execute(
                    f"SELECT {column} AS key, COUNT(*) AS count FROM findings WHERE scan_id IN ({marks}) "
                    f"GROUP BY {column} ORDER BY count DESC, key ASC{tail}",
                    latest_ids,
                ).fetchall()
                return [{"key": r["key"], "count": r["count"]} for r in rows]

            # Every grouping must be computed here, while the connection is still open.
            by_severity = grouped("severity")
            by_tool = grouped("tool")
            by_rule = grouped("rule_id", 20)
            by_file = grouped("file_path", 20)
            by_review_status = grouped("review_status")
            repo_clause, repo_params = ("WHERE id = ?", [repository_id]) if repository_id else ("", [])
            repositories = conn.execute(f"SELECT COUNT(*) FROM repositories {repo_clause}", repo_params).fetchone()[0]

            prop_where, prop_params = ["1 = 1"], []
            if repository_id:
                prop_where.append("repository_id = ?")
                prop_params.append(repository_id)
            if since:
                prop_where.append("created_at >= ?")
                prop_params.append(since)
            if until_exclusive:
                prop_where.append("created_at < ?")
                prop_params.append(until_exclusive)
            proposals = " AND ".join(prop_where)
            proposal_status = conn.execute(
                f"SELECT status AS key, COUNT(*) AS count FROM fix_proposals WHERE {proposals} GROUP BY status", prop_params
            ).fetchall()
            verification = conn.execute(
                f"SELECT verification_status AS key, COUNT(*) AS count FROM fix_proposals WHERE {proposals} "
                "GROUP BY verification_status",
                prop_params,
            ).fetchall()

        return {
            "totals": {
                "repositories": repositories,
                "scans": len(history),
                "findings_in_latest_scans": sum(x["count"] for x in by_severity),
                "high_severity_in_latest_scans": next((x["count"] for x in by_severity if x["key"] == "high"), 0),
            },
            "by_severity": by_severity,
            "by_tool": by_tool,
            "by_rule": by_rule,
            "by_file": by_file,
            "by_review_status": by_review_status,
            "scan_history": history,
            "proposal_outcomes": [{"key": r["key"], "count": r["count"]} for r in proposal_status],
            "verification_outcomes": [{"key": r["key"], "count": r["count"]} for r in verification],
            # Trend charts need at least two points; the UI should show an empty state otherwise.
            "has_trend_data": len(history) >= 2,
        }
