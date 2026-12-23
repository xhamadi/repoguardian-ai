"""Settings persistence, data export, bulk delete and the finding-detail helpers."""

from __future__ import annotations

import pytest

from repoguardian.core.errors import InvalidRequest, NotFound, PatchInvalid
from repoguardian.storage.store import Store
from tests.test_review import FIXED, ORIGINAL, finding, setup
from tests.test_service import build_service

# -- settings -------------------------------------------------------------------


def test_defaults_then_update_and_persist_across_restart(tmp_path):
    svc, repo, _, _ = setup(tmp_path)
    assert svc.get_user_settings()["ai_model"] == "qwen2.5-coder:1.5b"
    updated = svc.update_user_settings(
        {"ai_enabled": True, "ai_model": "qwen2.5-coder:3b", "ai_timeout_s": 30, "default_repository_id": repo["id"]}
    )
    assert updated["ai_model"] == "qwen2.5-coder:3b" and updated["ai_timeout_s"] == 30
    assert svc.settings.ai.model == "qwen2.5-coder:3b" and svc.settings.ai.timeout_s == 30  # applied live

    restarted = build_service(tmp_path / "second", [])  # fresh process, empty DB: defaults
    assert restarted.get_user_settings()["ai_model"] == "qwen2.5-coder:1.5b"
    again = type(svc)(svc.settings.model_copy(update={"ai": type(svc.settings.ai)(enabled=False)}), Store(svc.store.db_path), [])
    again.load_user_settings()
    assert again.get_user_settings()["ai_model"] == "qwen2.5-coder:3b"  # persisted values override the startup defaults
    assert again.get_user_settings()["default_repository_id"] == repo["id"]


def test_changing_ai_settings_discards_the_cached_client(tmp_path):
    svc = build_service(tmp_path, [])
    svc.review._ai_client = object()
    svc.update_user_settings({"scan_tool_timeout_s": 60})
    assert svc.review._ai_client is not None  # unrelated change keeps it
    svc.update_user_settings({"ai_num_ctx": 2048})
    assert svc.review._ai_client is None
    assert svc.settings.scan_limits.tool_timeout_s == 60


@pytest.mark.parametrize(
    "patch",
    [
        {"ai_timeout_s": -1},
        {"ai_timeout_s": 99999},
        {"ai_model": "llama; rm -rf /"},
        {"ai_num_ctx": 10},
        {"scan_tool_timeout_s": 1},
        {"ai_enabled": "maybe"},
        {"ai_base_url": "http://evil.example"},  # source code must never be redirectable via the API
        {"data_dir": "/etc"},
        {"nonsense": 1},
    ],
)
def test_invalid_or_forbidden_settings_are_rejected_and_nothing_changes(tmp_path, patch):
    svc = build_service(tmp_path, [])
    before = svc.get_user_settings()
    with pytest.raises(InvalidRequest):
        svc.update_user_settings(patch)
    assert svc.get_user_settings() == before and svc.store.load_settings() == {}


def test_default_repository_must_exist_and_is_forgotten_when_deleted(tmp_path):
    svc, repo, _, _ = setup(tmp_path)
    with pytest.raises(NotFound):
        svc.update_user_settings({"default_repository_id": "nope"})
    svc.update_user_settings({"default_repository_id": repo["id"]})
    svc.delete_repository(repo["id"])
    assert svc.get_user_settings()["default_repository_id"] is None


def test_corrupt_stored_settings_are_ignored_not_fatal(tmp_path):
    svc = build_service(tmp_path, [])
    svc.store.save_settings({"ai_timeout_s": -5, "ai_model": "ok"})
    svc.load_user_settings()
    assert svc.get_user_settings()["ai_timeout_s"] == 120.0


# -- export / delete ----------------------------------------------------------------


def test_export_contains_decoded_data_and_no_internal_paths(tmp_path):
    svc, repo, scan, items = setup(tmp_path)
    svc.review.create_manual_proposal(items[0]["id"], FIXED)
    data = svc.export_data()
    assert data["format_version"] == 1 and data["settings"]["ai_model"]
    assert [r["id"] for r in data["repositories"]] == [repo["id"]]
    assert "storage_path" not in data["repositories"][0]
    assert data["repositories"][0]["skipped"] == {}  # *_json columns are decoded
    assert data["scans"][0]["config"]["ignore_inline_suppressions"] is True
    assert data["findings"][0]["native"] == {} and len(data["fix_proposals"]) == 1
    assert "source files are not included" in data["note"].lower()
    assert str(tmp_path) not in repr(data)  # no host paths leak into the export


def test_delete_all_repositories_removes_rows_and_files(tmp_path):
    svc, repo, _, _ = setup(tmp_path)
    assert svc.delete_all_repositories() == 1
    assert svc.list_repositories() == [] and not (svc.settings.repos_dir / repo["id"]).exists()
    assert svc.delete_all_repositories() == 0


# -- finding detail helpers -----------------------------------------------------------


def test_finding_detail_aggregates_everything_recorded(tmp_path):
    svc, _, scan, items = setup(tmp_path)
    fid = items[0]["id"]
    bare = svc.review.finding_detail(fid)
    assert bare["explanation"] is None and bare["proposals"] == [] and bare["test_suggestions"] == []
    assert "review status" in bare["next_action"]
    svc.review.create_manual_proposal(fid, FIXED)
    assert len(svc.review.finding_detail(fid)["proposals"]) == 1
    with pytest.raises(NotFound):
        svc.review.finding_detail("missing")


def test_source_context_and_file_text(tmp_path):
    svc, _, _, items = setup(tmp_path)
    fid = items[0]["id"]
    ctx = svc.review.source_context(fid, before=2, after=1)
    assert (ctx["first_line"], ctx["last_line"], ctx["line"]) == (3, 5, 5)
    assert ctx["text"].splitlines()[-1] == "    return os.system(cmd)"
    assert svc.review.source_context(fid, before=10_000, after=10_000)["first_line"] == 1  # clamped, not an error
    whole = svc.review.file_text(fid)
    assert whole["text"] == ORIGINAL and len(whole["sha256"]) == 64


def test_source_context_for_a_line_that_does_not_exist(tmp_path):
    svc, _, _, items = setup(tmp_path, findings=[finding(line=99)])
    with pytest.raises(NotFound) as exc:
        svc.review.source_context(items[0]["id"])
    assert exc.value.code == "source_unavailable"


def test_file_text_refuses_unreadable_files(tmp_path):
    svc, _, _, items = setup(tmp_path, files={"app.py": ORIGINAL}, findings=[finding(file="missing.py")])
    with pytest.raises(PatchInvalid):
        svc.review.file_text(items[0]["id"])


def test_scan_files_lists_files_with_counts(tmp_path):
    svc, _, scan, _ = setup(
        tmp_path, findings=[finding(), finding(rule="R2", line=4), finding(file="other.py", line=1, rule="R3")]
    )
    assert svc.scan_files(scan["id"]) == [{"file_path": "app.py", "count": 2}, {"file_path": "other.py", "count": 1}]
    with pytest.raises(NotFound):
        svc.scan_files("missing")
