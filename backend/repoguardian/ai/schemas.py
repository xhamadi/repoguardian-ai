"""Structured outputs the model must produce. Anything that does not validate is discarded."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DISCLAIMER = "AI-generated and unverified. It may be wrong. Review it yourself before relying on it."


class Explanation(BaseModel):
    explanation: str = Field(min_length=1, max_length=4000)
    potential_impact: str = Field(min_length=1, max_length=2000)
    suggested_remediation: str = Field(min_length=1, max_length=2000)
    confidence_limitations: str = Field(min_length=1, max_length=1500)


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=4000)
    confidence_limitations: str = Field(min_length=1, max_length=1500)


class FixDraft(BaseModel):
    # Replacement for exactly the lines shown to the model; the backend splices it in.
    replacement_code: str = Field(max_length=20_000)
    explanation: str = Field(min_length=1, max_length=3000)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    risks: list[str] = Field(default_factory=list, max_length=10)
    suggested_validation: list[str] = Field(default_factory=list, max_length=10)


TestCategory = Literal["normal", "boundary", "invalid_input", "exception", "security"]


class TestDraft(BaseModel):
    __test__ = False  # not a pytest class, despite the name

    test_code: str = Field(min_length=1, max_length=20_000)
    categories: list[TestCategory] = Field(default_factory=list, max_length=5)
    edge_cases: list[str] = Field(default_factory=list, max_length=15)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
