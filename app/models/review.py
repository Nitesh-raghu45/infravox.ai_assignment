"""
Pydantic models — ReviewRequest, Finding, ReviewReport.
This is the API contract that all agents must produce output matching.
"""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field
from datetime import datetime, timezone


class ReviewRequest(BaseModel):
    diff: str = Field(..., description="Raw git diff text (output of `git diff`)")
    language: str = Field(
        ...,
        description="Primary programming language of the changed code",
        examples=["python", "javascript", "typescript"],
    )
    filename: Optional[str] = Field(None, description="Filename being reviewed")
    context: Optional[str] = Field(
        None,
        description="Optional extra context about the PR (e.g., 'payment service refactor')",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "diff": "--- a/main.py\n+++ b/main.py\n@@ -1,3 +1,6 @@\n+import os\n+key = os.environ['SECRET']\n",
                "language": "python",
                "filename": "main.py",
                "context": "Adding config loading",
            }
        }
    }


class Finding(BaseModel):
    line: int = Field(..., description="Line number in the diff where the issue occurs")
    category: Literal[
        "security", "performance", "correctness", "style", "testing"
    ] = Field(..., description="Finding category matching the responsible agent")
    severity: Literal["critical", "high", "medium", "low"] = Field(
        ..., description="Severity level of the finding"
    )
    title: str = Field(..., description="Short, descriptive title of the finding")
    description: str = Field(
        ..., description="Detailed explanation of the issue and why it matters"
    )
    suggestion: str = Field(
        ..., description="Specific, actionable suggestion to fix the issue"
    )
    code_snippet: Optional[str] = Field(
        None, description="Relevant code snippet from the diff"
    )
    fix_code: Optional[str] = Field(
        None, description="Concrete corrected code replacing the problematic snippet"
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Agent confidence score (0.0 – 1.0)",
    )


class ReviewStatistics(BaseModel):
    total_findings: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    agents_run: list[str]
    agent_timings: dict[str, float] = Field(
        default_factory=dict,
        description="Per-agent processing time in milliseconds",
    )
    token_usage: dict[str, int] = Field(
        default_factory=dict,
        description="prompt_tokens, completion_tokens, total_tokens",
    )
    cache_hit: bool = False


class ReviewReport(BaseModel):
    review_id: str
    filename: str
    language: str
    verdict: Literal["approve", "request_changes", "needs_discussion"] = Field(
        ..., description="Overall review verdict"
    )
    overall_severity: Literal["critical", "high", "medium", "low", "none"] = Field(
        ..., description="Highest severity finding in this review"
    )
    summary: str = Field(..., description="2–4 sentence summary of the PR")
    positive_points: list[str] = Field(
        default_factory=list,
        description="Things done well in this PR",
    )
    findings: list[Finding] = Field(
        default_factory=list,
        description="All findings sorted by severity (critical → low)",
    )
    missing_tests: list[str] = Field(
        default_factory=list,
        description="Test scenarios that are absent but should exist",
    )
    statistics: ReviewStatistics
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO-8601 timestamp of when this review was created",
    )
    markdown_report: Optional[str] = Field(
        None, description="Formatted markdown version of the review"
    )
