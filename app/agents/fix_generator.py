"""
Code Fix Generator — produces concrete, runnable fix code for each finding.
This is a huge differentiator: reviewers see actual corrected code, not just suggestions.
"""
import json
import time
from langchain_core.messages import HumanMessage
from app.agents.base import _get_llm, _extract_json
from app.utils.logger import get_logger

logger = get_logger(__name__)

FIX_PROMPT_TEMPLATE = """You are a senior engineer. For the following code finding, generate a concrete code fix.

Finding:
- Category: {category}
- Severity: {severity}
- Title: {title}
- Description: {description}
- Suggestion: {suggestion}
- Problematic code snippet:
```
{code_snippet}
```

Language: {language}

Respond with ONLY the corrected code snippet (no explanation, no markdown fences unless it's code).
The fix should be minimal — change only what is necessary to address the finding.
If a fix is not possible or not applicable, respond with exactly: NO_FIX
"""


async def fix_generator_agent(state: dict) -> dict:
    """
    Generate concrete code fixes for each validated finding.
    Runs concurrently using asyncio.gather for speed.
    """
    import asyncio

    findings = state.get("_validated_findings", state.get("findings", []))
    if not findings:
        return {"agent_timings": {"fix_generator": 0.0}}

    start = time.monotonic()
    llm = _get_llm()

    async def generate_fix(finding: dict) -> dict:
        snippet = finding.get("code_snippet") or ""
        if not snippet:
            return {**finding, "fix_code": None}

        prompt = FIX_PROMPT_TEMPLATE.format(
            category=finding.get("category", ""),
            severity=finding.get("severity", ""),
            title=finding.get("title", ""),
            description=finding.get("description", ""),
            suggestion=finding.get("suggestion", ""),
            code_snippet=snippet,
            language=state.get("language", ""),
        )
        try:
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            fix = response.content.strip()
            if fix == "NO_FIX" or not fix:
                fix = None
            return {**finding, "fix_code": fix}
        except Exception as e:
            logger.warning(f"Fix generation failed for finding: {e}")
            return {**finding, "fix_code": None}

    fixed_findings = await asyncio.gather(*[generate_fix(f) for f in findings])
    elapsed_ms = (time.monotonic() - start) * 1000

    logger.info(
        f"[fix_generator] Generated fixes for {len(fixed_findings)} findings in {elapsed_ms:.0f}ms"
    )

    return {
        "_validated_findings": list(fixed_findings),
        "agent_timings": {"fix_generator": round(elapsed_ms, 2)},
    }
