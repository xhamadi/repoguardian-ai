-- Review workflow: AI explanations, fix proposals, test suggestions.
--
-- verification_status / execution_status are forward-compatible: this build has
-- no sandbox, so NOTHING sets them to anything but 'not_verified' / 'not_executed'.
-- They exist so a later sandboxed-execution phase can record real outcomes
-- without another table rebuild.

CREATE TABLE finding_explanations (
    finding_id    TEXT PRIMARY KEY REFERENCES findings(id) ON DELETE CASCADE,
    model         TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    response_json TEXT NOT NULL
);

CREATE TABLE fix_proposals (
    id                  TEXT PRIMARY KEY,
    repository_id       TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    finding_id          TEXT REFERENCES findings(id) ON DELETE SET NULL,
    file_path           TEXT NOT NULL,
    base_sha256         TEXT NOT NULL,   -- hash of the original file the diff was made against
    proposed_content    TEXT NOT NULL,   -- one file, bounded; the imported source is never modified
    diff_text           TEXT NOT NULL,
    source              TEXT NOT NULL CHECK (source IN ('manual', 'ai')),
    model               TEXT,
    details_json        TEXT NOT NULL DEFAULT '{}',
    validation_json     TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'approved', 'rejected')),
    verification_status TEXT NOT NULL DEFAULT 'not_verified'
                        CHECK (verification_status IN ('not_verified', 'tests_passed', 'tests_failed')),
    created_at          TEXT NOT NULL,
    decided_at          TEXT
);
CREATE INDEX idx_fix_proposals_repo ON fix_proposals(repository_id, created_at);
CREATE INDEX idx_fix_proposals_finding ON fix_proposals(finding_id);

CREATE TABLE test_suggestions (
    id               TEXT PRIMARY KEY,
    repository_id    TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    finding_id       TEXT REFERENCES findings(id) ON DELETE SET NULL,
    file_path        TEXT NOT NULL,
    test_code        TEXT NOT NULL,
    details_json     TEXT NOT NULL DEFAULT '{}',
    model            TEXT,
    execution_status TEXT NOT NULL DEFAULT 'not_executed'
                     CHECK (execution_status IN ('not_executed', 'passed', 'failed')),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX idx_test_suggestions_repo ON test_suggestions(repository_id, created_at);
CREATE INDEX idx_test_suggestions_finding ON test_suggestions(finding_id);
