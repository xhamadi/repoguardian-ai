"""HTTP API tests via Starlette's TestClient (in-process; no network). AI uses the stub Ollama."""

from __future__ import annotations

import json
import os

import pytest
from starlette.testclient import TestClient

from repoguardian.api.main import create_app
from repoguardian.core.config import AISettings, ImportLimits, ScanLimits, Settings
from repoguardian.scanner.models import Finding
from repoguardian.services import RepoGuardianService
from repoguardian.storage.store import Store
from tests.helpers import make_zip
from tests.stub_ollama import StubOllama
from tests.test_github_import import Stub as DownloadStub
from tests.test_review import EXPLANATION, FIX, FIXED, ORIGINAL, TESTS
from tests.test_service import FakeAnalyzer

HEADERS = {"X-RepoGuardian-Client": "1"}
ANSWER = {"answer": "It runs a shell.", "confidence_limitations": "Only this snippet was visible."}


def make_finding(**kw):
    base = {"tool": "fake", "rule_id": "B605", "file_path": "app.py", "line": 5, "severity": "high",
            "severity_basis": "test", "message": "shell call"}  # fmt: skip
    return Finding(**{**base, **kw})


def build(tmp_path, ai=None, frontend=None, **limits):
    settings = Settings(
        data_dir=tmp_path / "data",
        ai=ai or AISettings(enabled=False),
        import_limits=ImportLimits(**limits),
        scan_limits=ScanLimits(),
        frontend_dir=frontend,
    )
    settings.ensure_dirs()
    store = Store(settings.db_path)
    store.migrate()
    service = RepoGuardianService(settings, store, [FakeAnalyzer([make_finding(), make_finding(rule_id="R2", line=1, severity="low")])])
    app = create_app(service=service)
    return TestClient(app, base_url="http://localhost", headers=HEADERS, raise_server_exceptions=False), service


@pytest.fixture
def api(tmp_path):
    client, service = build(tmp_path)
    return client


def upload(client, tmp_path, files=None, name="demo", filename="demo.zip"):
    archive = make_zip(tmp_path / filename, files or {"app.py": ORIGINAL, "other.py": "x = 1\n"})
    return client.post(
        "/api/v1/repositories", files={"file": (filename, archive.read_bytes(), "application/zip")}, data={"name": name}
    )


@pytest.fixture
def seeded(api, tmp_path):
    repo = upload(api, tmp_path).json()
    scan = api.post("/api/v1/scans", json={"repository_id": repo["id"]}).json()
    findings = api.get(f"/api/v1/scans/{scan['id']}/findings").json()["items"]
    return api, repo, scan, findings


def err(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text
    return response.json()["error"]


# -- transport security ---------------------------------------------------------------


def test_health_and_unknown_routes_use_the_error_shape(api):
    assert api.get("/api/v1/health").json() == {"status": "ok", "version": "0.1.0"}
    err(api.get("/api/v1/nope"), 404, "not_found")
    err(api.put("/api/v1/health"), 405, "method_not_allowed")


@pytest.mark.parametrize("method", ["post", "patch", "delete"])
def test_mutating_requests_without_the_client_header_are_refused(tmp_path, method):
    client, _ = build(tmp_path)
    bare = TestClient(client.app, base_url="http://localhost")  # no default headers
    response = getattr(bare, method)("/api/v1/scans")
    err(response, 403, "missing_client_header")
    assert bare.get("/api/v1/health").status_code == 200  # reads need no header


def test_cross_site_form_post_cannot_import_a_repository(tmp_path):
    client, service = build(tmp_path)
    bare = TestClient(client.app, base_url="http://localhost")
    archive = make_zip(tmp_path / "x.zip", {"a.py": "x = 1\n"}).read_bytes()
    forged = bare.post("/api/v1/repositories", files={"file": ("x.zip", archive)}, headers={"Origin": "https://evil.example"})
    err(forged, 403, "missing_client_header")
    assert service.list_repositories() == []


def test_unexpected_host_headers_are_rejected(api):
    rebinding = TestClient(api.app, base_url="http://evil.example")
    assert rebinding.get("/api/v1/health").status_code == 400


def test_cors_allows_no_other_origin_by_default(api):
    reply = api.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in reply.headers


def test_extremely_nested_json_is_a_client_error(api):
    body = "[" * 200_000 + "]" * 200_000
    err(api.post("/api/v1/scans", content=body, headers={"Content-Type": "application/json"}), 422, "invalid_json")


def test_cors_allows_only_the_configured_origin(tmp_path):
    _, service = build(tmp_path)
    service.settings.frontend_origin = "http://localhost:5173"
    api = TestClient(create_app(service=service), base_url="http://localhost", headers={"X-RepoGuardian-Client": "1"})
    ok = api.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    evil = api.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
    pre = api.options(
        "/api/v1/scans",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert pre.status_code == 400 and "access-control-allow-origin" not in pre.headers


def test_security_headers_are_present(api):
    h = api.get("/api/v1/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "default-src 'self'" in h["content-security-policy"] and "script-src" not in h["content-security-policy"]


def test_unexpected_errors_do_not_leak_internals(tmp_path):
    client, service = build(tmp_path)

    def boom():
        raise RuntimeError("secret path /etc/shadow")

    service.system_status = boom
    body = err(client.get("/api/v1/system/status"), 500, "internal_error")
    assert "shadow" not in json.dumps(body)


# -- request validation ------------------------------------------------------------------


def test_invalid_json_and_unknown_fields(api):
    err(api.post("/api/v1/scans", content=b"{not json", headers={"Content-Type": "application/json"}), 422, "invalid_json")
    err(api.post("/api/v1/scans", json=[1]), 422, "invalid_json")
    bad = err(api.post("/api/v1/scans", json={"repository_id": "x", "extra": 1}), 422, "validation_error")
    assert bad["details"]["errors"][0]["field"] == "extra"
    err(api.post("/api/v1/scans", json={}), 422, "validation_error")


def test_oversized_json_body_is_refused(api):
    err(api.post("/api/v1/scans", content=b"x" * (3 * 1024 * 1024), headers={"Content-Type": "application/json"}), 413, "request_too_large")


# -- repositories ----------------------------------------------------------------------------


def test_zip_upload_list_get_delete(api, tmp_path):
    created = upload(api, tmp_path, name="My Repo")
    assert created.status_code == 201
    repo = created.json()
    assert repo["name"] == "My Repo" and repo["source"] == "zip" and repo["file_count"] == 2
    assert "storage_path" in repo  # internal field; the UI never displays it
    assert [r["id"] for r in api.get("/api/v1/repositories").json()["items"]] == [repo["id"]]
    assert api.get(f"/api/v1/repositories/{repo['id']}").json()["id"] == repo["id"]
    assert api.delete(f"/api/v1/repositories/{repo['id']}").status_code == 204
    err(api.get(f"/api/v1/repositories/{repo['id']}"), 404, "repository_not_found")
    err(api.delete(f"/api/v1/repositories/{repo['id']}"), 404, "repository_not_found")


def test_upload_name_falls_back_to_the_file_name(api, tmp_path):
    archive = make_zip(tmp_path / "x.zip", {"a.py": "x = 1\n"}).read_bytes()
    r = api.post("/api/v1/repositories", files={"file": ("cool-project.zip", archive)})
    assert r.json()["name"] == "cool-project"


def test_hostile_archive_is_rejected_with_a_specific_code(api, tmp_path):
    r = upload(api, tmp_path, files={"ok.py": "x = 1\n", "../escape.py": "x = 1\n"})
    err(r, 422, "path_traversal")
    assert api.get("/api/v1/repositories").json()["items"] == []
    assert not list(tmp_path.rglob("escape.py"))


def test_upload_error_paths(api, tmp_path):
    err(api.post("/api/v1/repositories", data={"name": "x"}, files={"other": ("a.txt", b"x")}), 422, "missing_file")
    err(api.post("/api/v1/repositories", content=b"hello", headers={"Content-Type": "text/plain"}), 415, "unsupported_content_type")
    err(api.post("/api/v1/repositories", files={"file": ("n.zip", b"not a zip at all")}), 422, "not_a_zip")


def test_upload_size_limits(tmp_path):
    client, _ = build(tmp_path, max_archive_bytes=2000)
    big = os.urandom(5000)  # above the archive limit but within multipart overhead: rejected by the extractor
    err(client.post("/api/v1/repositories", files={"file": ("a.zip", big)}), 422, "archive_too_large")
    huge = os.urandom(1024 * 1024 + 50_000)  # beyond limit + overhead: rejected from Content-Length alone
    err(client.post("/api/v1/repositories", files={"file": ("a.zip", huge)}), 413, "request_too_large")


def test_chunked_upload_without_content_length_is_still_limited(tmp_path):
    client, _ = build(tmp_path, max_archive_bytes=2000)
    boundary = "xxBOUNDARYxx"
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.zip"\r\n\r\n'.encode()
    tail = f"\r\n--{boundary}--\r\n".encode()

    def body():
        yield head
        for _ in range(40):
            yield os.urandom(50_000)  # 2 MB total, streamed
        yield tail

    r = client.post("/api/v1/repositories", content=body(), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    err(r, 413, "request_too_large")


def test_github_import_through_the_api(tmp_path):
    client, service = build(tmp_path)
    with DownloadStub() as stub:
        service.download_options = stub.options("/ok.zip")
        r = client.post("/api/v1/repositories", json={"github_url": "https://github.com/octocat/Hello-World"})
    assert r.status_code == 201 and r.json()["source"] == "github" and r.json()["source_ref"] == "octocat/Hello-World"
    err(client.post("/api/v1/repositories", json={"github_url": "https://evil.com/a/b"}), 422, "invalid_github_url")
    err(client.post("/api/v1/repositories", json={"nope": 1}), 422, "validation_error")


# -- scans and findings -----------------------------------------------------------------------


def test_scan_flow_and_findings_query(seeded):
    api, repo, scan, findings = seeded
    assert scan["status"] == "completed" and scan["finding_count"] == 2 and scan["repository_id"] == repo["id"]
    assert api.get(f"/api/v1/scans/{scan['id']}").json()["id"] == scan["id"]
    assert [s["id"] for s in api.get(f"/api/v1/scans?repository_id={repo['id']}").json()["items"]] == [scan["id"]]
    assert api.get(f"/api/v1/repositories/{repo['id']}").json()["latest_scan_id"] == scan["id"]

    base = f"/api/v1/scans/{scan['id']}/findings"
    page = api.get(base).json()
    assert page["total"] == 2 and page["page"] == 1 and page["page_size"] == 50
    assert page["counts"]["by_severity"] == {"high": 1, "low": 1}
    assert [f["severity"] for f in page["items"]] == ["high", "low"]
    assert api.get(base + "?severity=low").json()["total"] == 1
    assert api.get(base + "?severity=high,low").json()["total"] == 2
    assert api.get(base + "?rule=R2").json()["items"][0]["line"] == 1
    assert api.get(base + "?q=shell").json()["total"] == 2  # message match on both fake findings
    assert api.get(base + "?page_size=1&page=2").json()["items"][0]["severity"] == "low"
    assert api.get(base + "?sort=line&direction=asc").json()["items"][0]["line"] == 1
    assert api.get(f"/api/v1/scans/{scan['id']}/files").json()["items"] == [{"file_path": "app.py", "count": 2}]


@pytest.mark.parametrize(
    "query",
    ["severity=catastrophic", "review_status=bogus", "page=0", "page=abc", "page_size=9999", "sort=message;DROP", "direction=sideways"],
)
def test_findings_query_validation(seeded, query):
    api, _, scan, _ = seeded
    err(api.get(f"/api/v1/scans/{scan['id']}/findings?{query}"), 422, "invalid_query")


def test_scan_errors(api):
    err(api.post("/api/v1/scans", json={"repository_id": "nope"}), 404, "repository_not_found")
    err(api.get("/api/v1/scans/nope"), 404, "scan_not_found")
    err(api.get("/api/v1/scans/nope/findings"), 404, "scan_not_found")


def test_finding_detail_source_file_and_review_status(seeded):
    api, _, _, findings = seeded
    fid = findings[0]["id"]
    detail = api.get(f"/api/v1/findings/{fid}").json()
    assert detail["rule_id"] == "B605" and detail["explanation"] is None and detail["proposals"] == []
    src = api.get(f"/api/v1/findings/{fid}/source?before=1&after=0").json()
    assert (src["first_line"], src["last_line"]) == (4, 5) and src["text"].endswith("os.system(cmd)\n")
    whole = api.get(f"/api/v1/findings/{fid}/file").json()
    assert whole["text"] == ORIGINAL and len(whole["sha256"]) == 64
    assert api.patch(f"/api/v1/findings/{fid}", json={"review_status": "false_positive"}).json()["review_status"] == "false_positive"
    err(api.patch(f"/api/v1/findings/{fid}", json={"review_status": "magic"}), 422, "validation_error")
    err(api.get("/api/v1/findings/nope"), 404, "finding_not_found")
    err(api.get(f"/api/v1/findings/{fid}/source?before=500"), 422, "invalid_query")


# -- AI ------------------------------------------------------------------------------------------


def test_ai_disabled_returns_503_and_the_rest_still_works(seeded):
    api, _, scan, findings = seeded
    fid = findings[0]["id"]
    assert api.get("/api/v1/ai/status").json()["state"] == "disabled"
    for path, body in (
        ("/api/v1/ai/explain", {"finding_id": fid}),
        ("/api/v1/ai/propose-fix", {"finding_id": fid}),
        ("/api/v1/ai/suggest-tests", {"finding_id": fid}),
        ("/api/v1/ai/ask", {"finding_id": fid, "question": "why?"}),
    ):
        err(api.post(path, json=body), 503, "ai_disabled")
    assert api.get(f"/api/v1/reports/{scan['id']}").status_code == 200


def test_ai_endpoints_with_a_stub_model(tmp_path):
    def reply(body):
        text = body["messages"][1]["content"]
        if "User question" in text:
            return json.dumps(ANSWER)
        if "pytest" in text:
            return json.dumps(TESTS)
        if "minimal fix" in text:
            return json.dumps(FIX)
        return json.dumps(EXPLANATION)

    with StubOllama(reply=reply) as stub:
        api, _ = build(tmp_path, ai=AISettings(base_url=stub.url))
        repo = upload(api, tmp_path).json()
        scan = api.post("/api/v1/scans", json={"repository_id": repo["id"]}).json()
        fid = api.get(f"/api/v1/scans/{scan['id']}/findings").json()["items"][0]["id"]

        assert api.get("/api/v1/ai/status").json()["state"] == "ready"
        assert api.get("/api/v1/system/status").json()["ai"]["state"] == "ready"
        explained = api.post("/api/v1/ai/explain", json={"finding_id": fid}).json()
        assert explained["explanation"]["potential_impact"] and "unverified" in explained["disclaimer"].lower()
        assert api.get(f"/api/v1/findings/{fid}").json()["explanation"]["explanation"] == EXPLANATION
        asked = api.post("/api/v1/ai/ask", json={"finding_id": fid, "question": "Is this exploitable?"}).json()
        assert asked["answer"] == ANSWER and asked["question"] == "Is this exploitable?"
        fix = api.post("/api/v1/ai/propose-fix", json={"finding_id": fid, "objective": "no shell"})
        assert fix.status_code == 201 and fix.json()["verification_status"] == "not_verified"
        tests = api.post("/api/v1/ai/suggest-tests", json={"finding_id": fid})
        assert tests.status_code == 201 and tests.json()["label"] == "Test generated — not executed."
        err(api.post("/api/v1/ai/ask", json={"finding_id": fid, "question": "x" * 501}), 422, "validation_error")


def test_model_output_problems_map_to_clear_statuses(tmp_path):
    with StubOllama(reply="just prose, no JSON") as stub:
        api, _ = build(tmp_path, ai=AISettings(base_url=stub.url))
        repo = upload(api, tmp_path).json()
        scan = api.post("/api/v1/scans", json={"repository_id": repo["id"]}).json()
        fid = api.get(f"/api/v1/scans/{scan['id']}/findings").json()["items"][0]["id"]
        err(api.post("/api/v1/ai/explain", json={"finding_id": fid}), 502, "ai_output_invalid")
    err(api.post("/api/v1/ai/explain", json={"finding_id": fid}), 503, "ai_unreachable")  # stub is gone now


# -- proposals ------------------------------------------------------------------------------------


def test_proposal_lifecycle_and_patch_download(seeded):
    api, _, _, findings = seeded
    fid = findings[0]["id"]
    created = api.post("/api/v1/proposals", json={"finding_id": fid, "proposed_content": FIXED})
    assert created.status_code == 201
    p = created.json()
    assert p["status"] == "proposed" and p["verification_status"] == "not_verified" and p["original_content"] == ORIGINAL
    assert "proposed_content" not in api.get("/api/v1/proposals").json()["items"][0]
    assert api.get(f"/api/v1/proposals/{p['id']}").json()["proposed_content"] == FIXED
    assert len(api.get(f"/api/v1/proposals?finding_id={fid}&status=proposed").json()["items"]) == 1

    err(api.get(f"/api/v1/proposals/{p['id']}/patch"), 409, "proposal_not_approved")
    approved = api.post(f"/api/v1/proposals/{p['id']}/approve").json()
    assert approved["status"] == "approved" and approved["verification_status"] == "not_verified"
    patch = api.get(f"/api/v1/proposals/{p['id']}/patch")
    assert patch.headers["content-disposition"].endswith('.patch"') and patch.text.startswith("--- a/app.py")
    err(api.post(f"/api/v1/proposals/{p['id']}/reject"), 409, "proposal_already_decided")


def test_invalid_proposals_are_refused_with_check_details(seeded):
    api, _, _, findings = seeded
    e = err(api.post("/api/v1/proposals", json={"finding_id": findings[0]["id"], "proposed_content": "def x(:\n"}), 422, "patch_invalid")
    assert any(c["name"] == "python_syntax" and not c["passed"] for c in e["details"]["checks"])
    err(api.post("/api/v1/proposals", json={"finding_id": "nope", "proposed_content": "x"}), 404, "finding_not_found")
    err(api.post("/api/v1/proposals/nope/approve"), 404, "proposal_not_found")
    assert api.get("/api/v1/proposals").json()["items"] == []


def test_source_files_are_never_modified_by_any_proposal_action(seeded):
    api, repo, _, findings = seeded
    from pathlib import Path

    path = Path(api.app.state.service.settings.data_dir) / repo["storage_path"] / "app.py"
    before = path.read_bytes()
    pid = api.post("/api/v1/proposals", json={"finding_id": findings[0]["id"], "proposed_content": FIXED}).json()["id"]
    api.post(f"/api/v1/proposals/{pid}/approve")
    api.get(f"/api/v1/proposals/{pid}/patch")
    assert path.read_bytes() == before


# -- test suggestions --------------------------------------------------------------------------


def test_test_suggestions_endpoints(tmp_path):
    with StubOllama(reply=json.dumps(TESTS)) as stub:
        api, _ = build(tmp_path, ai=AISettings(base_url=stub.url))
        repo = upload(api, tmp_path).json()
        scan = api.post("/api/v1/scans", json={"repository_id": repo["id"]}).json()
        fid = api.get(f"/api/v1/scans/{scan['id']}/findings").json()["items"][0]["id"]
        sid = api.post("/api/v1/ai/suggest-tests", json={"finding_id": fid}).json()["id"]
    assert len(api.get(f"/api/v1/test-suggestions?finding_id={fid}").json()["items"]) == 1
    edited = api.patch(f"/api/v1/test-suggestions/{sid}", json={"test_code": "def test_a():\n    assert True\n"}).json()
    assert edited["syntax_valid"] and edited["execution_status"] == "not_executed"
    assert api.get(f"/api/v1/test-suggestions/{sid}").json()["id"] == sid
    file = api.get(f"/api/v1/test-suggestions/{sid}/file")
    assert 'filename="test_app_suggested.py"' in file.headers["content-disposition"] and "def test_a" in file.text
    err(api.patch(f"/api/v1/test-suggestions/{sid}", json={"test_code": "   "}), 422, "invalid_test_code")
    err(api.get("/api/v1/test-suggestions/nope"), 404, "test_suggestion_not_found")


# -- analytics / reports / settings / data ---------------------------------------------------------


def test_analytics_endpoint(seeded):
    api, repo, _, _ = seeded
    data = api.get(f"/api/v1/analytics?repository_id={repo['id']}").json()
    assert data["totals"]["scans"] == 1 and {x["key"] for x in data["by_severity"]} == {"high", "low"}
    assert data["has_trend_data"] is False
    err(api.get("/api/v1/analytics?since=bogus"), 422, "invalid_date")
    err(api.get("/api/v1/analytics?repository_id=nope"), 404, "repository_not_found")


def test_reports(seeded):
    api, _, scan, _ = seeded
    j = api.get(f"/api/v1/reports/{scan['id']}")
    assert j.json()["scan"]["id"] == scan["id"] and "content-disposition" not in j.headers
    d = api.get(f"/api/v1/reports/{scan['id']}?format=json&download=1")
    assert d.headers["content-disposition"] == f'attachment; filename="repoguardian-report-{scan["id"][:8]}.json"'
    md = api.get(f"/api/v1/reports/{scan['id']}?format=markdown&download=1")
    assert md.headers["content-type"].startswith("text/markdown") and md.text.startswith("# RepoGuardian AI report")
    err(api.get(f"/api/v1/reports/{scan['id']}?format=pdf"), 501, "pdf_not_implemented")
    err(api.get(f"/api/v1/reports/{scan['id']}?format=docx"), 422, "invalid_query")
    err(api.get("/api/v1/reports/nope"), 404, "scan_not_found")


def test_settings_roundtrip_and_forbidden_changes(api):
    got = api.get("/api/v1/settings").json()
    assert got["settings"]["ai_model"] == "qwen2.5-coder:1.5b"
    assert got["read_only"]["supported_languages"] == ["python"] and ".py" in got["read_only"]["supported_extensions"]
    assert "ollama_url" in got["read_only"]
    changed = api.patch("/api/v1/settings", json={"ai_model": "qwen2.5-coder:3b", "ai_timeout_s": 45}).json()["settings"]
    assert changed["ai_model"] == "qwen2.5-coder:3b" and api.get("/api/v1/settings").json()["settings"]["ai_timeout_s"] == 45
    err(api.patch("/api/v1/settings", json={"ai_base_url": "http://evil.example"}), 422, "unknown_setting")
    err(api.patch("/api/v1/settings", json={"ai_timeout_s": -3}), 422, "invalid_setting")


def test_destructive_data_actions_require_explicit_confirmation(seeded):
    api, repo, scan, _ = seeded
    for body in ({}, {"confirm": False}, {"confirm": "yes"}):
        err(api.post("/api/v1/data/clear-scan-history", json=body), 422, "validation_error")
        err(api.post("/api/v1/data/delete-repositories", json=body), 422, "validation_error")
    assert api.get(f"/api/v1/scans/{scan['id']}").status_code == 200  # nothing was deleted

    export = api.get("/api/v1/data/export")
    assert export.headers["content-disposition"].endswith('repoguardian-export.json"')
    assert export.json()["repositories"][0]["id"] == repo["id"]

    assert api.post("/api/v1/data/clear-scan-history", json={"confirm": True}).json() == {"deleted_scans": 1}
    assert api.get("/api/v1/repositories").json()["items"][0]["id"] == repo["id"]  # repositories survive
    assert api.post("/api/v1/data/delete-repositories", json={"confirm": True}).json() == {"deleted_repositories": 1}
    assert api.get("/api/v1/repositories").json()["items"] == []


# -- static UI ----------------------------------------------------------------------------------------


def test_static_ui_is_served_and_cannot_escape_its_directory(tmp_path):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<h1>UI</h1>")
    (tmp_path / "secret.txt").write_text("top secret")
    client, _ = build(tmp_path, frontend=ui)
    page = client.get("/")
    assert page.status_code == 200 and "<h1>UI</h1>" in page.text and page.headers["cache-control"] == "no-cache"
    assert client.get("/../secret.txt").status_code in (400, 404) and "top secret" not in client.get("/%2e%2e/secret.txt").text
    err(client.get("/api/v1/nope"), 404, "not_found")  # API paths keep the JSON error shape
    assert client.get("/api/v1/health").status_code == 200  # and take priority over the static mount


def test_non_ascii_source_survives_upload_and_is_returned_intact(api, tmp_path):
    source = "x = 'héllo wörld ✓'\nimport os\nos.system('ls')\n"
    created = upload(api, tmp_path, files={"app.py": source}).json()
    scan = api.post("/api/v1/scans", json={"repository_id": created["id"]}).json()
    fid = api.get(f"/api/v1/scans/{scan['id']}/findings").json()["items"][0]["id"]
    assert api.get(f"/api/v1/findings/{fid}/file").json()["text"] == source
