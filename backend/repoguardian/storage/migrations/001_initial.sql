-- Phase 1 schema: repositories, scans, findings.
-- Tables for later phases (ai_conversations, ai_messages, fix_proposals,
-- test_suggestions, verification_records, application_settings) are added by
-- later migrations when those features exist.

CREATE TABLE repositories (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    source           TEXT NOT NULL CHECK (source IN ('zip', 'github')),
    source_ref       TEXT,
    imported_at      TEXT NOT NULL,
    file_count       INTEGER NOT NULL CHECK (file_count >= 0),
    total_bytes      INTEGER NOT NULL CHECK (total_bytes >= 0),
    primary_language TEXT,
    skipped_json     TEXT NOT NULL DEFAULT '{}',
    storage_path     TEXT NOT NULL  -- relative to the data directory
);

CREATE TABLE repository_files (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    path          TEXT NOT NULL,
    size_bytes    INTEGER NOT NULL CHECK (size_bytes >= 0),
    language      TEXT,
    UNIQUE (repository_id, path)
);
CREATE INDEX idx_repository_files_repo ON repository_files(repository_id);

CREATE TABLE scans (
    id             TEXT PRIMARY KEY,
    repository_id  TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL CHECK (status IN ('running', 'completed', 'completed_with_warnings', 'failed')),
    files_analyzed INTEGER NOT NULL DEFAULT 0 CHECK (files_analyzed >= 0),
    finding_count  INTEGER NOT NULL DEFAULT 0 CHECK (finding_count >= 0),
    duration_ms    INTEGER,
    truncated      INTEGER NOT NULL DEFAULT 0 CHECK (truncated IN (0, 1)),
    config_json    TEXT NOT NULL,
    analyzers_json TEXT NOT NULL DEFAULT '[]',
    error          TEXT
);
CREATE INDEX idx_scans_repo_started ON scans(repository_id, started_at);

CREATE TABLE findings (
    id                 TEXT PRIMARY KEY,
    repository_id      TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    scan_id            TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    tool               TEXT NOT NULL,
    rule_id            TEXT NOT NULL,
    file_path          TEXT NOT NULL,
    line               INTEGER NOT NULL CHECK (line >= 0),
    column_no          INTEGER,
    severity           TEXT NOT NULL CHECK (severity IN ('info', 'low', 'medium', 'high')),
    severity_basis     TEXT NOT NULL,
    confidence         TEXT,
    message            TEXT NOT NULL,
    snippet            TEXT,
    snippet_start_line INTEGER,
    remediation_ref    TEXT,
    review_status      TEXT NOT NULL DEFAULT 'open'
                       CHECK (review_status IN ('open', 'confirmed', 'false_positive', 'accepted_risk', 'fixed')),
    native_json        TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_findings_scan ON findings(scan_id);
CREATE INDEX idx_findings_scan_severity ON findings(scan_id, severity);
CREATE INDEX idx_findings_scan_tool ON findings(scan_id, tool);
CREATE INDEX idx_findings_scan_file ON findings(scan_id, file_path);
