"""
Deterministic severity scoring — no LLM involved.
Maps severity labels to numeric scores and computes overall severity.
"""
from typing import Literal

SEVERITY_WEIGHTS: dict[str, int] = {
    "critical": 10,
    "high": 7,
    "medium": 4,
    "low": 1,
}

SEVERITY_ORDER = ["critical", "high", "medium", "low", "none"]


def compute_overall_severity(
    severities: list[str],
) -> Literal["critical", "high", "medium", "low", "none"]:
    """
    Deterministically compute overall severity from a list of finding severities.
    Uses the maximum severity present — simple, transparent, reproducible.
    """
    if not severities:
        return "none"
    for level in SEVERITY_ORDER:
        if level in severities:
            return level  # type: ignore[return-value]
    return "none"


def compute_verdict(
    overall_severity: str, finding_count: int
) -> Literal["approve", "request_changes", "needs_discussion"]:
    """Deterministic verdict based on severity and finding count."""
    if overall_severity in ("critical", "high"):
        return "request_changes"
    if overall_severity == "medium" and finding_count >= 3:
        return "request_changes"
    if overall_severity in ("medium", "low") and finding_count > 0:
        return "needs_discussion"
    return "approve"


def score_findings(findings: list[dict]) -> float:
    """Return a weighted average severity score (0–10) across all findings."""
    if not findings:
        return 0.0
    total = sum(SEVERITY_WEIGHTS.get(f.get("severity", "low"), 1) for f in findings)
    return round(total / len(findings), 2)
