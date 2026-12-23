"""Review workflow: AI actions, fix proposals, test suggestions, reports.

Guarantees enforced here:
  * The imported source is never modified. Proposals live in the database.
  * Every proposal passes backend validation before it is stored.
  * Nothing is ever labelled verified; no execution happens in this build.
  * AI is optional. Every AI entry point fails with a clear 503 when it is
    disabled or unreachable, and nothing else depends on it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from repoguardian import __version__
from repoguardian.ai.agents import Agents
from repoguardian.ai.client import OllamaClient
from repoguardian.ai.schemas import DISCLAIMER
from repoguardian.core.config import Settings
from repoguardian.core.errors import AIUnavailable, Conflict, InvalidRequest, NotFound, PatchInvalid
from repoguardian.core.util import new_id, utcnow_iso
from repoguardian.parsing import check_syntax
from repoguardian.patching import (
    read_excerpt,
    read_source_text,
    restore_file_format,
    sha256_hex,
    splice_lines,
    validate_proposed_change,
)
from repoguardian.reports import assemble_report, render_markdown
from repoguardian.storage.store import Store

MAX_TEST_CODE_CHARS = 100_000
TEST_LABEL = "Test generated — not executed."
NEXT_ACTION = (
    "Open the code at the reported location and decide whether this is a true positive, then record your "
    "decision as the finding's review status. Use the reference link, if any, for the tool's own guidance."
)


class ReviewService:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        root_for_repo: Callable[[str], Path],
        ai_client: OllamaClient | None = None,
    ):
        self.settings = settings
        self.store = store
        self._root_for_repo = root_for_repo
        self._ai_client = ai_client

    # -- plumbing -------------------------------------------------------------

    def _finding(self, finding_id: str) -> dict[str, Any]:
        finding = self.store.get_finding(finding_id)
        if finding is None:
            raise NotFound("finding_not_found", "Finding not found.")
        return finding

    def reset_ai_client(self) -> None:
        self._ai_client = None

    def finding_detail(self, finding_id: str) -> dict[str, Any]:
        """A finding plus everything recorded against it."""
        finding = self._finding(finding_id)
        try:
            explanation: dict[str, Any] | None = self.get_explanation(finding_id)
        except NotFound:
            explanation = None
        return {
            **finding,
            "explanation": explanation,
            "proposals": self.list_proposals(finding_id=finding_id),
            "test_suggestions": self.list_test_suggestions(finding_id=finding_id),
            "next_action": NEXT_ACTION,
        }

    def source_context(self, finding_id: str, before: int = 15, after: int = 15) -> dict[str, Any]:
        finding = self._finding(finding_id)
        root = self._root_for_repo(finding["repository_id"])
        found = read_excerpt(
            root, finding["file_path"], finding["line"], max(0, min(before, 100)), max(0, min(after, 100)), 200_000
        )
        if found is None:
            raise NotFound("source_unavailable", "The finding's source file or line could not be read.")
        text, first, last = found
        return {"file_path": finding["file_path"], "line": finding["line"], "first_line": first, "last_line": last, "text": text}

    def file_text(self, finding_id: str) -> dict[str, Any]:
        """The whole file a finding is in (bounded, UTF-8), for starting a manual fix."""
        finding = self._finding(finding_id)
        text, raw = read_source_text(self._root_for_repo(finding["repository_id"]), finding["file_path"])
        return {"file_path": finding["file_path"], "sha256": sha256_hex(raw), "text": text}

    def _agents(self) -> Agents:
        if not self.settings.ai.enabled:
            raise AIUnavailable("ai_disabled", "AI features are turned off. Scanning and reports still work.")
        if self._ai_client is None:
            self._ai_client = OllamaClient(self.settings.ai)  # validates the URL is loopback
        return Agents(self._ai_client, self.settings.ai)

    def _excerpt(self, finding: dict[str, Any], before: int, after: int) -> tuple[Path, str, int, int]:
        root = self._root_for_repo(finding["repository_id"])
        found = read_excerpt(
            root, finding["file_path"], finding["line"], before, after, self.settings.ai.max_context_chars
        )
        if found is None:
            raise NotFound("source_unavailable", "The finding's source file could not be read.")
        return root, *found

    # -- AI status / actions --------------------------------------------------

    def ai_status(self) -> dict[str, Any]:
        if not self.settings.ai.enabled:
            return {"enabled": False, "state": "disabled", "detail": "AI features are turned off."}
        try:
            if self._ai_client is None:
                self._ai_client = OllamaClient(self.settings.ai)
        except AIUnavailable as exc:
            return {"enabled": True, "state": "misconfigured", "detail": exc.message, "reachable": False}
        return self._ai_client.status()

    def explain(self, finding_id: str) -> dict[str, Any]:
        finding = self._finding(finding_id)
        agents = self._agents()
        _, code, first, last = self._excerpt(finding, 15, 15)
        result = agents.explain(finding, code, first, last)
        created = utcnow_iso()
        self.store.save_explanation(finding_id, self.settings.ai.model, result.model_dump(), created)
        return self._explanation_view(finding_id, self.settings.ai.model, created, result)

    @staticmethod
    def _explanation_view(finding_id: str, model: str, created_at: str, result: BaseModel | dict) -> dict[str, Any]:
        body = result.model_dump() if isinstance(result, BaseModel) else result
        return {"finding_id": finding_id, "model": model, "created_at": created_at, "explanation": body, "disclaimer": DISCLAIMER}

    def get_explanation(self, finding_id: str) -> dict[str, Any]:
        self._finding(finding_id)
        row = self.store.get_explanation(finding_id)
        if row is None:
            raise NotFound("explanation_not_found", "No AI explanation has been generated for this finding.")
        return self._explanation_view(finding_id, row["model"], row["created_at"], row["response"])

    def ask_with_ai(self, finding_id: str, question: str) -> dict[str, Any]:
        """One bounded question about one finding. Not persisted: the UI keeps the conversation in memory."""
        question = question.strip()
        if not question or len(question) > 500:
            raise InvalidRequest("invalid_question", "The question must be between 1 and 500 characters.")
        finding = self._finding(finding_id)
        agents = self._agents()
        _, code, first, last = self._excerpt(finding, 15, 15)
        answer = agents.ask(finding, code, first, last, question)
        return {
            "finding_id": finding_id,
            "question": question,
            "model": self.settings.ai.model,
            "answer": answer.model_dump(),
            "disclaimer": DISCLAIMER,
        }

    def propose_fix_with_ai(self, finding_id: str, objective: str | None = None) -> dict[str, Any]:
        finding = self._finding(finding_id)
        agents = self._agents()
        root, code, first, last = self._excerpt(finding, 10, 10)
        draft = agents.plan_fix(finding, code, first, last, objective)
        original, _ = read_source_text(root, finding["file_path"])
        try:
            proposed = splice_lines(original, first, last, draft.replacement_code)
        except ValueError:
            raise PatchInvalid("splice_failed", "The proposed replacement could not be applied to the file.") from None
        details = {
            "explanation": draft.explanation,
            "assumptions": draft.assumptions,
            "risks": draft.risks,
            "suggested_validation": draft.suggested_validation,
            "replaced_lines": [first, last],
            "objective": objective,
            "disclaimer": DISCLAIMER,
        }
        return self._store_proposal(finding, proposed, source="ai", model=self.settings.ai.model, details=details)

    def suggest_tests_with_ai(self, finding_id: str) -> dict[str, Any]:
        finding = self._finding(finding_id)
        agents = self._agents()
        _, code, first, last = self._excerpt(finding, 25, 25)
        draft = agents.design_tests(finding, code, first, last)
        now = utcnow_iso()
        suggestion_id = new_id()
        self.store.create_test_suggestion(
            {
                "id": suggestion_id,
                "repository_id": finding["repository_id"],
                "finding_id": finding_id,
                "file_path": finding["file_path"],
                "test_code": draft.test_code,
                "details_json": json.dumps(
                    {"categories": draft.categories, "edge_cases": draft.edge_cases, "assumptions": draft.assumptions,
                     "source_lines": [first, last], "disclaimer": DISCLAIMER}
                ),
                "model": self.settings.ai.model,
                "created_at": now,
                "updated_at": now,
            }
        )
        return self.get_test_suggestion(suggestion_id)

    # -- proposals ------------------------------------------------------------

    def create_manual_proposal(self, finding_id: str, proposed_content: str) -> dict[str, Any]:
        """A person supplies the full replacement for the finding's file. No AI involved."""
        finding = self._finding(finding_id)
        try:
            original, _ = read_source_text(self._root_for_repo(finding["repository_id"]), finding["file_path"])
            proposed_content = restore_file_format(original, proposed_content)
        except PatchInvalid:
            pass  # unreadable target: validation below reports it
        return self._store_proposal(finding, proposed_content, source="manual", model=None, details={})

    def _store_proposal(
        self, finding: dict[str, Any], proposed: str, *, source: str, model: str | None, details: dict[str, Any]
    ) -> dict[str, Any]:
        root = self._root_for_repo(finding["repository_id"])
        validation = validate_proposed_change(root, finding["file_path"], proposed)
        if not validation.ok:
            raise PatchInvalid(
                "patch_invalid",
                "The proposed change failed validation and was not saved: " + validation.failure_summary(),
                details=validation.as_dict(),
            )
        proposal_id = new_id()
        self.store.create_proposal(
            {
                "id": proposal_id,
                "repository_id": finding["repository_id"],
                "finding_id": finding["id"],
                "file_path": finding["file_path"],
                "base_sha256": validation.base_sha256,
                "proposed_content": proposed,
                "diff_text": validation.diff,
                "source": source,
                "model": model,
                "details_json": json.dumps(details),
                "validation_json": json.dumps(validation.as_dict()),
                "created_at": utcnow_iso(),
            }
        )
        return self.get_proposal(proposal_id)

    def get_proposal(self, proposal_id: str) -> dict[str, Any]:
        """Proposal plus the live original, so a UI can show both panes."""
        proposal = self.store.get_proposal(proposal_id)
        if proposal is None:
            raise NotFound("proposal_not_found", "Proposal not found.")
        try:
            original, _ = read_source_text(self._root_for_repo(proposal["repository_id"]), proposal["file_path"])
        except (PatchInvalid, NotFound):
            original = None
        proposal["original_content"] = original
        proposal["label"] = "Not verified. Validation checks structure and syntax only."
        return proposal

    def list_proposals(self, **filters: Any) -> list[dict[str, Any]]:
        items = self.store.list_proposals(**filters)
        for item in items:  # list view omits the large bodies
            item.pop("proposed_content", None)
        return items

    def decide_proposal(self, proposal_id: str, decision: str) -> dict[str, Any]:
        proposal = self.get_proposal(proposal_id)
        if proposal["status"] != "proposed":
            raise Conflict("proposal_already_decided", f"This proposal was already {proposal['status']}.")
        if decision == "approved":
            # Re-check against the file as it is NOW, so a stale proposal cannot be approved.
            check = validate_proposed_change(
                self._root_for_repo(proposal["repository_id"]),
                proposal["file_path"],
                proposal["proposed_content"],
                expected_original_sha256=proposal["base_sha256"],
            )
            if not check.ok:
                raise PatchInvalid(
                    "proposal_stale", "The proposal no longer validates: " + check.failure_summary(), details=check.as_dict()
                )
        if not self.store.decide_proposal(proposal_id, decision, utcnow_iso()):
            raise Conflict("proposal_already_decided", "This proposal was already decided.")
        return self.get_proposal(proposal_id)

    def export_patch(self, proposal_id: str) -> str:
        proposal = self.get_proposal(proposal_id)
        if proposal["status"] != "approved":
            raise Conflict("proposal_not_approved", "Only approved proposals can be exported as a patch.")
        return proposal["diff_text"]

    # -- findings -------------------------------------------------------------

    def set_review_status(self, finding_id: str, status: str) -> dict[str, Any]:
        try:
            changed = self.store.set_review_status(finding_id, status)
        except ValueError as exc:
            raise InvalidRequest("invalid_review_status", str(exc)) from None
        if not changed:
            raise NotFound("finding_not_found", "Finding not found.")
        return self._finding(finding_id)

    # -- test suggestions -----------------------------------------------------

    @staticmethod
    def _test_views(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        checked = check_syntax([row["test_code"] for row in rows], max_file_bytes=MAX_TEST_CODE_CHARS * 4)
        return [{**row, "syntax_valid": res["ok"], "label": TEST_LABEL} for row, res in zip(rows, checked, strict=True)]

    def get_test_suggestion(self, suggestion_id: str) -> dict[str, Any]:
        row = self.store.get_test_suggestion(suggestion_id)
        if row is None:
            raise NotFound("test_suggestion_not_found", "Test suggestion not found.")
        return self._test_views([row])[0]

    def list_test_suggestions(self, **filters: Any) -> list[dict[str, Any]]:
        return self._test_views(self.store.list_test_suggestions(**filters))

    def update_test_suggestion(self, suggestion_id: str, test_code: str) -> dict[str, Any]:
        if not test_code.strip() or len(test_code) > MAX_TEST_CODE_CHARS or "\x00" in test_code:
            raise InvalidRequest(
                "invalid_test_code", f"Test code must be non-empty text of at most {MAX_TEST_CODE_CHARS} characters."
            )
        if not self.store.update_test_code(suggestion_id, test_code, utcnow_iso()):
            raise NotFound("test_suggestion_not_found", "Test suggestion not found.")
        return self.get_test_suggestion(suggestion_id)

    def export_test_file(self, suggestion_id: str) -> tuple[str, str]:
        row = self.get_test_suggestion(suggestion_id)
        stem = re.sub(r"[^A-Za-z0-9_]", "_", Path(row["file_path"]).stem)[:50] or "module"
        return f"test_{stem}_suggested.py", row["test_code"]

    # -- reports --------------------------------------------------------------

    def build_report(self, scan_id: str, repository: dict[str, Any], scan: dict[str, Any]) -> dict[str, Any]:
        return assemble_report(
            repo=repository,
            scan=scan,
            findings=self.store.all_findings(scan_id, scan["config"].get("max_findings", 5000)),
            proposals=self.store.proposals_for_scan(scan_id),
            explanations=self.store.explanations_for_scan(scan_id),
            app_version=__version__,
            generated_at=utcnow_iso(),
        )

    @staticmethod
    def render_markdown(report: dict[str, Any]) -> str:
        return render_markdown(report)
