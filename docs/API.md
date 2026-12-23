# HTTP API (v1)

Base path `/api/v1`. JSON in and out unless noted. The server listens on `127.0.0.1` only.
Writes (`POST`, `PATCH`, `PUT`, `DELETE`) must send the header `X-RepoGuardian-Client: 1`, otherwise `403 missing_client_header`.
Errors always look like `{"error": {"code": "...", "message": "...", "details": {...}?}}`.

| Status | Typical codes |
| --- | --- |
| 403 | `missing_client_header` |
| 404 | `not_found`, `repository_not_found`, `scan_not_found`, `finding_not_found`, `proposal_not_found`, `explanation_not_found`, `test_suggestion_not_found`, `source_unavailable` |
| 409 | `scan_in_progress`, `proposal_already_decided`, `proposal_not_approved` |
| 413 | `request_too_large` |
| 415 | `unsupported_content_type` |
| 422 | `invalid_query`, `invalid_json`, `validation_error`, `invalid_github_url`, `patch_invalid`, archive rejections (`path_traversal`, `absolute_path`, `symlink`, `special_file`, `encrypted_entry`, `expanded_too_large`, `too_many_entries`, `too_deep`, `corrupt_archive`, `no_supported_files`, ...) |
| 501 | `pdf_not_implemented` |
| 502 | `download_failed`, `ai_bad_response` and invalid model output |
| 503 | `ai_unreachable`, `ai_disabled`, `ai_timeout`, `ai_bad_config` |

## System

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | `{status, version}` |
| GET | `/system/status` | analyzers (availability, version), AI status, supported languages (`["python"]`) |

## Repositories

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/repositories` | `{items}` with latest scan summary |
| POST | `/repositories` | `multipart/form-data` (`file` = ZIP, optional `name`) **or** JSON `{"github_url": "..."}` -> 201 |
| GET | `/repositories/{id}` | |
| DELETE | `/repositories/{id}` | 204; removes stored copy and all derived data |

## Scans and findings

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/scans?repository_id=` | scan list |
| POST | `/scans` | `{"repository_id"}` -> 201 scan with per-analyzer results. Synchronous; 409 `scan_in_progress` if another scan is running |
| GET | `/scans/{id}` | |
| GET | `/scans/{id}/files` | `{items: [{file_path, count}]}` |
| GET | `/scans/{id}/findings` | query: `severity` (comma list), `tool`, `rule`, `file` (substring), `review_status`, `q`, `sort` (`severity`,`rule_id`,`file_path`,`line`,`tool`,`review_status`), `direction`, `page`, `page_size` (<=200). Returns `{items, total, page, page_size, counts}` |
| GET | `/findings/{id}` | finding + `explanation`, `proposals`, `test_suggestions`, `next_action` |
| PATCH | `/findings/{id}` | `{"review_status": "open|confirmed|false_positive|accepted_risk|fixed"}` |
| GET | `/findings/{id}/source` | code excerpt around the line |
| GET | `/findings/{id}/file` | whole file text + `sha256` (for manual edits) |

## AI (all optional; 503 when the model is unavailable)

| Method | Path | Body |
| --- | --- | --- |
| GET | `/ai/status` | `{enabled, state: ready|model_missing|cloud_model|unavailable, model, installed_models, model_loaded, detail}` |
| POST | `/ai/explain` | `{finding_id}` -> structured explanation (saved) |
| POST | `/ai/ask` | `{finding_id, question<=500 chars}` -> one answer (not saved) |
| POST | `/ai/propose-fix` | `{finding_id, objective?}` -> 201 proposal |
| POST | `/ai/suggest-tests` | `{finding_id}` -> 201 test draft |

## Proposals and test drafts

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/proposals?repository_id=&finding_id=&status=` | |
| POST | `/proposals` | `{finding_id, proposed_content}` (manual, full file). Failing validation -> `422 patch_invalid` with `details.checks`; nothing is stored |
| GET | `/proposals/{id}` | diff, `validation.checks`, `original_content`, `verification_status` (always `not_verified`) |
| POST | `/proposals/{id}/approve` , `/reject` | re-validated against the current file; stale proposals cannot be approved |
| GET | `/proposals/{id}/patch` | `text/x-diff` download; only approved proposals |
| GET | `/test-suggestions?repository_id=&finding_id=` | |
| GET / PATCH | `/test-suggestions/{id}` | PATCH `{test_code}`; response has `syntax_valid` and the label "Test generated — not executed." |
| GET | `/test-suggestions/{id}/file` | `.py` download |

## Analytics, reports, settings, data

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/analytics?repository_id=&since=&until=` | dates are UTC `YYYY-MM-DD`, `until` inclusive; `has_trend_data` true only with >= 2 scans |
| GET | `/reports/{scan_id}?format=json|markdown&download=1` | `format=pdf` -> 501 |
| GET / PATCH | `/settings` | user-changeable settings + read-only limits. The Ollama URL is not settable here |
| GET | `/data/export` | everything as JSON |
| POST | `/data/clear-scan-history` | body `{"confirm": true}` |
| POST | `/data/delete-repositories` | body `{"confirm": true}` |

There is no auto-generated OpenAPI/Swagger page in this build (it uses Starlette, not FastAPI).
