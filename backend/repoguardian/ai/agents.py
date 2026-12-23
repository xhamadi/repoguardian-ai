"""The three model-backed agents.

One model, three bounded workflows. Each: build a prompt from validated data,
make ONE request, validate the reply against a schema, return it. No loops, no
tools, no retries that could amplify a bad answer.

The fourth planned agent (review summary) is deliberately NOT model-backed: it
is assembled deterministically from stored scan data in reports.py, because a
summary that must not invent evidence is safest when it cannot.
"""

from __future__ import annotations

import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from repoguardian.ai.client import OllamaClient
from repoguardian.ai.prompts import ASK_TASK, EXPLAIN_TASK, FIX_TASK, TEST_TASK, build_prompt
from repoguardian.ai.schemas import Answer, Explanation, FixDraft, TestDraft
from repoguardian.core.config import AISettings
from repoguardian.core.errors import AIOutputInvalid

T = TypeVar("T", bound=BaseModel)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _strip_fence(text: str) -> str:
    match = _FENCE.match(text)
    return match.group(1) if match else text.strip()


class Agents:
    def __init__(self, client: OllamaClient, settings: AISettings):
        self._client = client
        self._settings = settings

    def _run(self, model_cls: type[T], task: str, finding: dict[str, Any], code: str, first: int, last: int, **kw) -> T:
        system, user = build_prompt(
            task, finding, code, first_line=first, last_line=last, max_chars=self._settings.max_context_chars, **kw
        )
        raw = self._client.chat_json(system, user, model_cls.model_json_schema())
        try:
            return model_cls.model_validate_json(_strip_fence(raw))
        except ValidationError:
            raise AIOutputInvalid(
                "ai_output_invalid",
                "The model's answer did not match the required structure, so it was discarded. "
                "Small local models do this sometimes; trying again may help.",
            ) from None

    def explain(self, finding: dict[str, Any], code: str, first: int, last: int) -> Explanation:
        return self._run(Explanation, EXPLAIN_TASK, finding, code, first, last)

    def ask(self, finding: dict[str, Any], code: str, first: int, last: int, question: str) -> Answer:
        return self._run(Answer, ASK_TASK, finding, code, first, last, objective=question, objective_label="User question")

    def plan_fix(
        self, finding: dict[str, Any], code: str, first: int, last: int, objective: str | None = None
    ) -> FixDraft:
        return self._run(FixDraft, FIX_TASK, finding, code, first, last, objective=objective)

    def design_tests(self, finding: dict[str, Any], code: str, first: int, last: int) -> TestDraft:
        return self._run(TestDraft, TEST_TASK, finding, code, first, last)
