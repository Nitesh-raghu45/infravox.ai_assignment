"""
Reflection agent — validates all findings, removes hallucinations and duplicates.
This is the most important quality gate in the pipeline.
"""
import json
import time
from app.agents.base import run_agent, _get_llm, _extract_json, _load_prompt
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def reflection_agent(state: dict) -> dict:
    """
    Run reflection on all accumulated findings.
    Uses LLM to remove hallucinations, validate line numbers, fix severities.
    Then applies Python-based deduplication as a second pass.
    """
    findings = state.get("findings", [])
    if not findings:
        logger.info("[reflection_agent] No findings to reflect on")
        return {"agent_timings": {"reflection_agent": 0.0}}

    start = time.monotonic()
    llm = _get_llm()

    try:
        template = _load_prompt("reflection.txt")
        prompt = template.format(
            diff_context=state.get("code_context", state["diff"]),
            findings_json=json.dumps(findings, indent=2),
        )

        from langchain_core.messages import HumanMessage
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        elapsed_ms = (time.monotonic() - start) * 1000

        raw = response.content or "[]"
        validated = _extract_json(raw)

        if not isinstance(validated, list):
            validated = findings  # Fallback: keep original if reflection fails

        logger.info(
            f"[reflection_agent] Reduced from {len(findings)} → {len(validated)} findings "
            f"in {elapsed_ms:.0f}ms"
        )

        # Python deduplication pass — remove exact duplicates by (line, category, title)
        seen = set()
        deduped = []
        for f in validated:
            key = (f.get("line"), f.get("category"), f.get("title", "")[:50])
            if key not in seen:
                seen.add(key)
                deduped.append(f)

        removed = len(validated) - len(deduped)
        if removed:
            logger.info(f"[reflection_agent] Python dedup removed {removed} duplicate(s)")

        usage = {}
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            meta = response.usage_metadata
            usage = {
                "reflection_agent_prompt_tokens": getattr(meta, "input_tokens", 0),
                "reflection_agent_completion_tokens": getattr(meta, "output_tokens", 0),
            }

        # Overwrite findings with validated+deduped set
        # We reset findings in the state by returning a special key
        return {
            "_validated_findings": deduped,
            "agent_timings": {"reflection_agent": round(elapsed_ms, 2)},
            "token_usage": usage,
        }

    except Exception as e:
        elapsed_ms = (time.monotonic() - start) * 1000
        logger.error(f"[reflection_agent] Failed: {e}", exc_info=True)
        return {
            "_validated_findings": findings,
            "agent_timings": {"reflection_agent": round(elapsed_ms, 2)},
        }
