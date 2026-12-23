"""HTTP API (Starlette).

DEVIATION FROM SPEC: the spec names FastAPI. FastAPI was not installable in the build environment,
so this is plain Starlette (the framework FastAPI is built on) with pydantic request models. What you
lose is FastAPI's generated OpenAPI/Swagger page; the endpoints are documented in docs/API.md instead.

Security controls (all covered by tests/test_api.py):
  * Bound to 127.0.0.1 by the CLI; Host header must be localhost/127.0.0.1 (DNS-rebinding defence).
  * Every mutating request must carry ``X-RepoGuardian-Client: 1``. Browsers cannot add a custom
    header to a cross-site "simple" request (e.g. a form post from another website) without a CORS
    preflight, and CORS allows no other origin unless one is configured. This blocks cross-site forgery.
  * Request bodies are size-limited, including chunked bodies that declare no length.
  * One error shape for everything; unexpected errors never echo internals.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, BinaryIO, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from repoguardian import __version__
from repoguardian.core.config import Settings
from repoguardian.core.errors import (
    ArchiveRejected,
    FeatureNotImplemented,
    InvalidRequest,
    RepoGuardianError,
    UnsupportedMedia,
)
from repoguardian.core.util import new_id
from repoguardian.importers.zip_import import ALLOWED_EXTENSIONS
from repoguardian.reports import SEVERITIES
from repoguardian.services import RepoGuardianService
from repoguardian.storage.store import REVIEW_STATUSES, Store

log = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
CLIENT_HEADER = "x-repoguardian-client"
MUTATING = frozenset({"POST", "PATCH", "PUT", "DELETE"})
JSON_BODY_LIMIT = 2 * 1024 * 1024
UPLOAD_OVERHEAD = 1024 * 1024  # multipart framing on top of the archive size limit
CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


class RequestTooLarge(Exception):
    pass


# -- errors -----------------------------------------------------------------------


def error_response(status: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message}
    if details:
        body["details"] = details
    return JSONResponse({"error": body}, status_code=status)


async def _domain_error(request: Request, exc: RepoGuardianError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def _too_large(request: Request, exc: RequestTooLarge) -> JSONResponse:
    return error_response(413, "request_too_large", "The request body is larger than allowed.")


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    codes = {404: "not_found", 405: "method_not_allowed", 400: "bad_request"}
    return error_response(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail))


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return error_response(500, "internal_error", "Unexpected server error. Details are in the server log.")


# -- guard middleware ----------------------------------------------------------------


class GuardMiddleware:
    """Client-header check, body-size limits and response security headers."""

    def __init__(self, app, upload_limit: int):
        self.app = app
        self.upload_limit = upload_limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        is_api = path.startswith(API_PREFIX + "/")

        if is_api and method in MUTATING and headers.get(CLIENT_HEADER) != "1":
            reply = error_response(403, "missing_client_header", f"Mutating requests must send '{CLIENT_HEADER}: 1'.")
            return await reply(scope, receive, self._wrap_send(send, is_api))

        upload = (
            method == "POST"
            and path == f"{API_PREFIX}/repositories"
            and headers.get("content-type", "").startswith("multipart/form-data")
        )
        limit = self.upload_limit if upload else JSON_BODY_LIMIT
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            reply = error_response(413, "request_too_large", "The request body is larger than allowed.")
            return await reply(scope, receive, self._wrap_send(send, is_api))

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise RequestTooLarge
            return message

        await self.app(scope, limited_receive, self._wrap_send(send, is_api))

    @staticmethod
    def _wrap_send(send, is_api: bool):
        async def wrapped(message):
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                    (b"content-security-policy", CSP.encode()),
                ]
                if not is_api:
                    extra.append((b"cache-control", b"no-cache"))  # the UI is a local app; always serve fresh files
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        return wrapped


# -- request helpers ----------------------------------------------------------------------


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GithubImport(Body):
    github_url: str = Field(max_length=300)


class ScanRequest(Body):
    repository_id: str = Field(min_length=1, max_length=64)


class FindingRef(Body):
    finding_id: str = Field(min_length=1, max_length=64)


class AskRequest(FindingRef):
    question: str = Field(min_length=1, max_length=500)


class FixRequest(FindingRef):
    objective: str | None = Field(default=None, max_length=500)


class ProposalCreate(FindingRef):
    proposed_content: str = Field(max_length=1_100_000)


class ReviewStatusPatch(Body):
    review_status: Literal["open", "confirmed", "false_positive", "accepted_risk", "fixed"]


class TestCodePatch(Body):
    __test__ = False  # not a pytest class
    test_code: str = Field(max_length=100_000)


class Confirm(Body):
    confirm: Literal[True]


def svc(request: Request) -> RepoGuardianService:
    return request.app.state.service


async def run(fn, *args, **kwargs):
    """Run blocking service code off the event loop."""
    return await run_in_threadpool(fn, *args, **kwargs)


async def read_json(request: Request, model: type[BaseModel] | None = None) -> Any:
    try:
        raw = await request.json()
    except (ValueError, RecursionError):  # RecursionError: extremely deep nesting
        raise InvalidRequest("invalid_json", "The request body must be valid JSON.") from None
    if not isinstance(raw, dict):
        raise InvalidRequest("invalid_json", "The request body must be a JSON object.")
    if model is None:
        return raw
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        raise InvalidRequest("validation_error", "The request failed validation.", {"errors": errors}) from None


def query_int(request: Request, name: str, default: int, low: int, high: int) -> int:
    raw = request.query_params.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise InvalidRequest("invalid_query", f"'{name}' must be an integer.") from None
    if not low <= value <= high:
        raise InvalidRequest("invalid_query", f"'{name}' must be between {low} and {high}.")
    return value


def query_list(request: Request, name: str) -> list[str]:
    values: list[str] = []
    for raw in request.query_params.getlist(name):
        values.extend(v for v in raw.split(",") if v)
    return values


def attachment(filename: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{filename}"'}


def _save_upload(source: BinaryIO, target: Path, limit: int) -> None:
    written = 0
    try:
        with open(target, "xb") as out:
            while chunk := source.read(64 * 1024):
                written += len(chunk)
                if written > limit:
                    raise ArchiveRejected("archive_too_large", "Archive exceeds the maximum upload size.")
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


# -- routes ---------------------------------------------------------------------------------

_routes: list[Route] = []


def route(path: str, *methods: str):
    def register(fn):
        _routes.append(Route(API_PREFIX + path, fn, methods=list(methods)))
        return fn

    return register


@route("/health", "GET")
async def health(request: Request):
    return JSONResponse({"status": "ok", "version": __version__})


@route("/system/status", "GET")
async def system_status(request: Request):
    return JSONResponse(await run(svc(request).system_status))


# repositories


@route("/repositories", "GET")
async def list_repositories(request: Request):
    return JSONResponse({"items": await run(svc(request).list_repositories)})


@route("/repositories", "POST")
async def create_repository(request: Request):
    service = svc(request)
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        try:
            upload = form.get("file")
            if upload is None or isinstance(upload, str):
                raise InvalidRequest("missing_file", "Attach a ZIP file in the 'file' form field.")
            name = form.get("name")
            display = name if isinstance(name, str) and name.strip() else Path(upload.filename or "repository").stem
            service.settings.tmp_dir.mkdir(parents=True, exist_ok=True)
            temp = service.settings.tmp_dir / f"upload-{new_id()}.zip"
            await run(_save_upload, upload.file, temp, service.settings.import_limits.max_archive_bytes)
            try:
                repo = await run(service.import_zip, temp, display)
            finally:
                temp.unlink(missing_ok=True)
        finally:
            await form.close()
        return JSONResponse(repo, status_code=201)
    if content_type.startswith("application/json"):
        body = await read_json(request, GithubImport)
        return JSONResponse(await run(service.import_github, body.github_url), status_code=201)
    raise UnsupportedMedia("unsupported_content_type", "Send a multipart ZIP upload or JSON with a 'github_url'.")


@route("/repositories/{repo_id}", "GET")
async def get_repository(request: Request):
    return JSONResponse(await run(svc(request).get_repository, request.path_params["repo_id"]))


@route("/repositories/{repo_id}", "DELETE")
async def delete_repository(request: Request):
    await run(svc(request).delete_repository, request.path_params["repo_id"])
    return Response(status_code=204)


# scans and findings


@route("/scans", "GET")
async def list_scans(request: Request):
    repo_id = request.query_params.get("repository_id") or None
    return JSONResponse({"items": await run(svc(request).list_scans, repo_id)})


@route("/scans", "POST")
async def create_scan(request: Request):
    body = await read_json(request, ScanRequest)
    return JSONResponse(await run(svc(request).run_scan, body.repository_id), status_code=201)


@route("/scans/{scan_id}", "GET")
async def get_scan(request: Request):
    return JSONResponse(await run(svc(request).get_scan, request.path_params["scan_id"]))


@route("/scans/{scan_id}/files", "GET")
async def scan_files(request: Request):
    return JSONResponse({"items": await run(svc(request).scan_files, request.path_params["scan_id"])})


@route("/scans/{scan_id}/findings", "GET")
async def list_findings(request: Request):
    q = request.query_params
    severities = query_list(request, "severity")
    if bad := [s for s in severities if s not in SEVERITIES]:
        raise InvalidRequest("invalid_query", f"Unknown severity: {bad[0]!r}.")
    review_status = q.get("review_status") or None
    if review_status and review_status not in REVIEW_STATUSES:
        raise InvalidRequest("invalid_query", f"Unknown review_status: {review_status!r}.")
    page = query_int(request, "page", 1, 1, 1_000_000)
    page_size = query_int(request, "page_size", 50, 1, 200)
    try:
        result = await run(
            svc(request).list_findings,
            request.path_params["scan_id"],
            severities=severities or None,
            tool=q.get("tool") or None,
            rule_id=q.get("rule") or None,
            file_contains=q.get("file") or None,
            review_status=review_status,
            q=(q.get("q") or "")[:200] or None,
            sort=q.get("sort", "severity"),
            direction=q.get("direction", "desc"),
            page=page,
            page_size=page_size,
        )
    except ValueError as exc:
        raise InvalidRequest("invalid_query", str(exc)) from None
    result["page_size"] = page_size
    return JSONResponse(result)


@route("/findings/{finding_id}", "GET")
async def get_finding(request: Request):
    return JSONResponse(await run(svc(request).review.finding_detail, request.path_params["finding_id"]))


@route("/findings/{finding_id}", "PATCH")
async def patch_finding(request: Request):
    body = await read_json(request, ReviewStatusPatch)
    return JSONResponse(await run(svc(request).review.set_review_status, request.path_params["finding_id"], body.review_status))


@route("/findings/{finding_id}/source", "GET")
async def finding_source(request: Request):
    before = query_int(request, "before", 15, 0, 100)
    after = query_int(request, "after", 15, 0, 100)
    return JSONResponse(await run(svc(request).review.source_context, request.path_params["finding_id"], before, after))


@route("/findings/{finding_id}/file", "GET")
async def finding_file(request: Request):
    return JSONResponse(await run(svc(request).review.file_text, request.path_params["finding_id"]))


# AI


@route("/ai/status", "GET")
async def ai_status(request: Request):
    return JSONResponse(await run(svc(request).review.ai_status))


@route("/ai/explain", "POST")
async def ai_explain(request: Request):
    body = await read_json(request, FindingRef)
    return JSONResponse(await run(svc(request).review.explain, body.finding_id))


@route("/ai/ask", "POST")
async def ai_ask(request: Request):
    body = await read_json(request, AskRequest)
    return JSONResponse(await run(svc(request).review.ask_with_ai, body.finding_id, body.question))


@route("/ai/propose-fix", "POST")
async def ai_propose_fix(request: Request):
    body = await read_json(request, FixRequest)
    return JSONResponse(await run(svc(request).review.propose_fix_with_ai, body.finding_id, body.objective), status_code=201)


@route("/ai/suggest-tests", "POST")
async def ai_suggest_tests(request: Request):
    body = await read_json(request, FindingRef)
    return JSONResponse(await run(svc(request).review.suggest_tests_with_ai, body.finding_id), status_code=201)


# proposals


@route("/proposals", "GET")
async def list_proposals(request: Request):
    q = request.query_params
    items = await run(
        svc(request).review.list_proposals,
        repository_id=q.get("repository_id") or None,
        finding_id=q.get("finding_id") or None,
        status=q.get("status") or None,
    )
    return JSONResponse({"items": items})


@route("/proposals", "POST")
async def create_proposal(request: Request):
    body = await read_json(request, ProposalCreate)
    return JSONResponse(
        await run(svc(request).review.create_manual_proposal, body.finding_id, body.proposed_content), status_code=201
    )


@route("/proposals/{proposal_id}", "GET")
async def get_proposal(request: Request):
    return JSONResponse(await run(svc(request).review.get_proposal, request.path_params["proposal_id"]))


@route("/proposals/{proposal_id}/approve", "POST")
async def approve_proposal(request: Request):
    return JSONResponse(await run(svc(request).review.decide_proposal, request.path_params["proposal_id"], "approved"))


@route("/proposals/{proposal_id}/reject", "POST")
async def reject_proposal(request: Request):
    return JSONResponse(await run(svc(request).review.decide_proposal, request.path_params["proposal_id"], "rejected"))


@route("/proposals/{proposal_id}/patch", "GET")
async def proposal_patch(request: Request):
    proposal_id = request.path_params["proposal_id"]
    diff = await run(svc(request).review.export_patch, proposal_id)
    return PlainTextResponse(
        diff, media_type="text/x-diff; charset=utf-8", headers=attachment(f"proposal-{proposal_id[:8]}.patch")
    )


# test suggestions


@route("/test-suggestions", "GET")
async def list_test_suggestions(request: Request):
    q = request.query_params
    items = await run(
        svc(request).review.list_test_suggestions,
        repository_id=q.get("repository_id") or None,
        finding_id=q.get("finding_id") or None,
    )
    return JSONResponse({"items": items})


@route("/test-suggestions/{suggestion_id}", "GET")
async def get_test_suggestion(request: Request):
    return JSONResponse(await run(svc(request).review.get_test_suggestion, request.path_params["suggestion_id"]))


@route("/test-suggestions/{suggestion_id}", "PATCH")
async def patch_test_suggestion(request: Request):
    body = await read_json(request, TestCodePatch)
    updated = await run(svc(request).review.update_test_suggestion, request.path_params["suggestion_id"], body.test_code)
    return JSONResponse(updated)


@route("/test-suggestions/{suggestion_id}/file", "GET")
async def test_suggestion_file(request: Request):
    filename, content = await run(svc(request).review.export_test_file, request.path_params["suggestion_id"])
    return PlainTextResponse(content, media_type="text/x-python; charset=utf-8", headers=attachment(filename))


# analytics, reports, settings, data


@route("/analytics", "GET")
async def analytics(request: Request):
    q = request.query_params
    return JSONResponse(
        await run(svc(request).analytics, q.get("repository_id") or None, q.get("since") or None, q.get("until") or None)
    )


@route("/reports/{scan_id}", "GET")
async def report(request: Request):
    fmt = request.query_params.get("format", "json")
    if fmt == "pdf":
        raise FeatureNotImplemented("pdf_not_implemented", "PDF export is not implemented in this build. Use JSON or Markdown.")
    if fmt not in ("json", "markdown"):
        raise InvalidRequest("invalid_query", "format must be 'json' or 'markdown'.")
    scan_id = request.path_params["scan_id"]
    data = await run(svc(request).build_report, scan_id)
    download = request.query_params.get("download") == "1"
    headers = attachment(f"repoguardian-report-{scan_id[:8]}.{'json' if fmt == 'json' else 'md'}") if download else {}
    if fmt == "json":
        return JSONResponse(data, headers=headers)
    return PlainTextResponse(
        svc(request).review.render_markdown(data), media_type="text/markdown; charset=utf-8", headers=headers
    )


@route("/settings", "GET")
async def get_settings(request: Request):
    service = svc(request)
    return JSONResponse(
        {
            "settings": await run(service.get_user_settings),
            "read_only": {
                "import_limits": service.settings.import_limits.model_dump(),
                "scan_limits": service.settings.scan_limits.model_dump(),
                "supported_extensions": sorted(ALLOWED_EXTENSIONS),
                "supported_languages": ["python"],
                "ollama_url": service.settings.ai.base_url,
                "data_dir": str(service.settings.data_dir),
                "version": __version__,
            },
        }
    )


@route("/settings", "PATCH")
async def patch_settings(request: Request):
    patch = await read_json(request)
    return JSONResponse({"settings": await run(svc(request).update_user_settings, patch)})


@route("/data/export", "GET")
async def export_data(request: Request):
    data = await run(svc(request).export_data)
    return Response(
        json.dumps(data, indent=2), media_type="application/json", headers=attachment("repoguardian-export.json")
    )


@route("/data/clear-scan-history", "POST")
async def clear_scan_history(request: Request):
    await read_json(request, Confirm)
    return JSONResponse({"deleted_scans": await run(svc(request).clear_scan_history)})


@route("/data/delete-repositories", "POST")
async def delete_repositories(request: Request):
    await read_json(request, Confirm)
    return JSONResponse({"deleted_repositories": await run(svc(request).delete_all_repositories)})


# -- app factory -----------------------------------------------------------------------------


def create_app(settings: Settings | None = None, service: RepoGuardianService | None = None) -> Starlette:
    if service is None:
        settings = settings or Settings.from_env()
        settings.ensure_dirs()
        store = Store(settings.db_path)
        store.migrate()
        service = RepoGuardianService(settings, store)
        service.cleanup_stale()
        service.load_user_settings()
    settings = service.settings

    routes: list = list(_routes)
    if settings.frontend_dir and Path(settings.frontend_dir).is_dir():
        routes.append(Mount("/", app=StaticFiles(directory=str(settings.frontend_dir), html=True), name="ui"))

    app = Starlette(
        routes=routes,
        middleware=[
            Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"]),
            Middleware(
                CORSMiddleware,
                allow_origins=[settings.frontend_origin] if settings.frontend_origin else [],
                allow_methods=["GET", "POST", "PATCH", "DELETE"],
                allow_headers=["Content-Type", "X-RepoGuardian-Client"],
            ),
            Middleware(GuardMiddleware, upload_limit=settings.import_limits.max_archive_bytes + UPLOAD_OVERHEAD),
        ],
        exception_handlers={
            RepoGuardianError: _domain_error,
            RequestTooLarge: _too_large,
            StarletteHTTPException: _http_error,
            Exception: _unexpected,
        },
    )
    app.state.service = service
    return app
