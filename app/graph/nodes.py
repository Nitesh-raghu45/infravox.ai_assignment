"""
LangGraph nodes — each node is a graph step.
Nodes handle: parsing, context building, parallel agents, reflection, merge, and final report.
"""
from __future__ import annotations
import json
import time
from datetime import datetime, timezone

from app.parser.diff_parser import parse_diff
from app.parser.chunker import chunk_diff
from app.agents.base import _get_llm, _extract_json, _load_prompt
from app.agents.security import security_agent
from app.agents.performance import performance_agent
from app.agents.correctness import correctness_agent
from app.agents.style import style_agent
from app.agents.testing import testing_agent
from app.agents.reflection import reflection_agent
from app.agents.fix_generator import fix_generator_agent
from app.models.review import ReviewReport, Finding, ReviewStatistics
from app.utils.severity import compute_overall_severity, compute_verdict
from app.utils.logger import get_logger
from langchain_core.messages import HumanMessage

logger = get_logger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Phase 1: Parse diff
# ─────────────────────────────────────────────────────────────────────────────

async def parse_node(state: dict) -> dict:
    """Parse raw git diff into structured ParsedDiff and generate code context."""
    parsed = parse_diff(state["diff"], filename=state["filename"])
    chunks = chunk_diff(parsed)
    code_context = parsed.to_context_block()

    logger.info(
        f"[parse_node] Parsed {len(parsed.hunks)} hunk(s), "
        f"{len(parsed.all_added_lines)} added lines, "
        f"{len(chunks)} chunk(s)"
    )
    return {
        "parsed_diff": parsed,
        "diff_chunks": chunks,
        "code_context": code_context,
        "filename": parsed.filename or state["filename"],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Phase 2–6: Specialist agents (called in parallel from graph)
# ─────────────────────────────────────────────────────────────────────────────

async def run_security(state: dict) -> dict:
    return await security_agent(state)

async def run_performance(state: dict) -> dict:
    return await performance_agent(state)

async def run_correctness(state: dict) -> dict:
    return await correctness_agent(state)

async def run_style(state: dict) -> dict:
    return await style_agent(state)

async def run_testing(state: dict) -> dict:
    return await testing_agent(state)


# ─────────────────────────────────────────────────────────────────────────────
# Phase 7: Reflection (hallucination removal + dedup)
# ─────────────────────────────────────────────────────────────────────────────

async def run_reflection(state: dict) -> dict:
    return await reflection_agent(state)


# ─────────────────────────────────────────────────────────────────────────────
# Phase 8: Code fix generation
# ─────────────────────────────────────────────────────────────────────────────

async def run_fix_generator(state: dict) -> dict:
    return await fix_generator_agent(state)


# ─────────────────────────────────────────────────────────────────────────────
# Phase 9: Merge — build final ReviewReport
# ─────────────────────────────────────────────────────────────────────────────

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


async def merge_node(state: dict) -> dict:
    """
    Consolidate all findings into a final ReviewReport.
    Uses LLM for summary/positives/missing_tests, deterministic Python for verdict/severity.
    """
    start = time.monotonic()
    llm = _get_llm()

    # Use validated findings if available, else fall back to accumulated
    raw_findings = state.get("_validated_findings", state.get("findings", []))

    # Convert raw dicts to Finding objects (with validation)
    valid_findings: list[Finding] = []
    for f in raw_findings:
        try:
            finding = Finding(
                line=int(f.get("line", 0)),
                category=f.get("category", "correctness"),
                severity=f.get("severity", "low"),
                title=f.get("title", "Unnamed finding"),
                description=f.get("description", ""),
                suggestion=f.get("suggestion", ""),
                code_snippet=f.get("code_snippet"),
                fix_code=f.get("fix_code"),
                confidence=float(f.get("confidence", 0.8)),
            )
            valid_findings.append(finding)
        except Exception as e:
            logger.warning(f"[merge_node] Skipping invalid finding: {e} — {f}")

    # Sort findings: critical → high → medium → low
    valid_findings.sort(key=lambda f: SEVERITY_ORDER.get(f.severity, 99))

    # Deterministic severity + verdict
    severities = [f.severity for f in valid_findings]
    overall_severity = compute_overall_severity(severities)
    verdict = compute_verdict(overall_severity, len(valid_findings))

    # LLM call for summary, positive_points, missing_tests
    summary = "Code review completed."
    positive_points: list[str] = []
    missing_tests: list[str] = []

    try:
        template = _load_prompt("merge.txt")
        prompt = template.format(
            language=state["language"],
            filename=state["filename"],
            diff_context=state.get("code_context", state["diff"]),
            findings_json=json.dumps([f.model_dump() for f in valid_findings], indent=2),
        )
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        merge_result = _extract_json(response.content or "{}")

        if isinstance(merge_result, dict):
            summary = merge_result.get("summary", summary)
            positive_points = merge_result.get("positive_points", [])
            missing_tests = merge_result.get("missing_tests", [])

            # Track merge token usage
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                meta = response.usage_metadata
                state.setdefault("token_usage", {}).update({
                    "merge_prompt_tokens": getattr(meta, "input_tokens", 0),
                    "merge_completion_tokens": getattr(meta, "output_tokens", 0),
                })
    except Exception as e:
        logger.error(f"[merge_node] Summary generation failed: {e}", exc_info=True)

    elapsed_ms = (time.monotonic() - start) * 1000

    # Build statistics
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in valid_findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1

    agent_timings = state.get("agent_timings", {})
    agent_timings["merge_node"] = round(elapsed_ms, 2)

    token_usage = state.get("token_usage", {})
    total_tokens = sum(
        v for k, v in token_usage.items() if "total" in k
    )
    token_summary = {k: v for k, v in token_usage.items()}
    token_summary["grand_total"] = total_tokens

    stats = ReviewStatistics(
        total_findings=len(valid_findings),
        critical_count=severity_counts["critical"],
        high_count=severity_counts["high"],
        medium_count=severity_counts["medium"],
        low_count=severity_counts["low"],
        agents_run=list(agent_timings.keys()),
        agent_timings=agent_timings,
        token_usage=token_summary,
        cache_hit=state.get("_cache_hit", False),
    )

    report = ReviewReport(
        review_id=state["review_id"],
        filename=state["filename"],
        language=state["language"],
        verdict=verdict,
        overall_severity=overall_severity,
        summary=summary,
        positive_points=positive_points,
        findings=valid_findings,
        missing_tests=missing_tests,
        statistics=stats,
        created_at=datetime.now(timezone.utc).isoformat(),
        markdown_report=_build_markdown(
            state["filename"], verdict, overall_severity,
            summary, positive_points, valid_findings, missing_tests, stats
        ),
    )

    logger.info(
        f"[merge_node] Final report: {len(valid_findings)} findings, "
        f"verdict={verdict}, severity={overall_severity}"
    )

    return {"report": report, "agent_timings": {"merge_node": round(elapsed_ms, 2)}}


def _build_markdown(
    filename: str,
    verdict: str,
    overall_severity: str,
    summary: str,
    positive_points: list,
    findings: list,
    missing_tests: list,
    stats: ReviewStatistics,
) -> str:
    """Build a GitHub-style markdown review report."""
    verdict_emoji = {"approve": "✅", "request_changes": "❌", "needs_discussion": "💬"}.get(verdict, "🔍")
    severity_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "none": "⚪"}.get(overall_severity, "⚪")

    lines = [
        f"# 🤖 AI Code Review — `{filename}`",
        "",
        f"**Verdict:** {verdict_emoji} `{verdict.upper().replace('_', ' ')}`  ",
        f"**Overall Severity:** {severity_emoji} `{overall_severity.upper()}`  ",
        f"**Total Findings:** `{stats.total_findings}` "
        f"(🔴 {stats.critical_count} critical · 🟠 {stats.high_count} high · "
        f"🟡 {stats.medium_count} medium · 🟢 {stats.low_count} low)",
        "",
        "---",
        "",
        "## 📋 Summary",
        "",
        summary,
        "",
    ]

    if positive_points:
        lines += ["## ✅ Positive Points", ""]
        for p in positive_points:
            lines.append(f"- {p}")
        lines.append("")

    if findings:
        lines += ["## 🔍 Findings", ""]
        for i, f in enumerate(findings, 1):
            sev_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(f.severity, "")
            lines += [
                f"### {i}. {sev_emoji} [{f.severity.upper()}] {f.title}",
                f"**Category:** `{f.category}` | **Line:** `{f.line}` | **Confidence:** `{f.confidence:.0%}`",
                "",
                f.description,
                "",
                f"**💡 Suggestion:** {f.suggestion}",
                "",
            ]
            if f.code_snippet:
                lines += [f"**Problematic Code:**", "```", f.code_snippet, "```", ""]
            if f.fix_code:
                lines += [f"**✅ Suggested Fix:**", "```", f.fix_code, "```", ""]

    if missing_tests:
        lines += ["## 🧪 Missing Tests", ""]
        for t in missing_tests:
            lines.append(f"- {t}")
        lines.append("")

    lines += [
        "---",
        "",
        "## ⏱ Processing Statistics",
        "",
        "| Agent | Time (ms) |",
        "|-------|-----------|",
    ]
    for agent, ms in stats.agent_timings.items():
        lines.append(f"| `{agent}` | {ms:.0f} ms |")

    return "\n".join(lines)
