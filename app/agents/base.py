"""
Base agent with shared LLM invocation, JSON parsing, timing, and token tracking.
All specialist agents inherit from this.
"""
from __future__ import annotations
import json
import re
import time
from pathlib import Path
from typing import Any

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage

from app.utils.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


def _load_prompt(filename: str) -> str:
    path = PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8")


def _get_llm() -> ChatGroq:
    return ChatGroq(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        temperature=0.1,  # Low temp for deterministic, factual output
        max_tokens=4096,
    )


def _extract_json(text: str) -> Any:
    """
    Robustly extract JSON from LLM output that may contain markdown
    code fences, extra text, or be already clean JSON.
    """
    # Try direct parse first
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences
    patterns = [
        r"```json\s*([\s\S]*?)\s*```",
        r"```\s*([\s\S]*?)\s*```",
        r"(\[[\s\S]*\])",  # bare JSON array
        r"(\{[\s\S]*\})",  # bare JSON object
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                continue

    logger.warning(f"Could not extract JSON from response: {text[:200]}")
    return []


async def run_agent(
    prompt_file: str,
    variables: dict[str, str],
    agent_name: str,
    state: dict,
) -> tuple[list[dict], float, dict[str, int]]:
    """
    Core agent runner. Loads prompt, formats it, calls Groq, parses output.

    Returns:
        (findings, elapsed_ms, token_usage_dict)
    """
    start = time.monotonic()
    llm = _get_llm()

    try:
        template = _load_prompt(prompt_file)
        prompt = template.format(**variables)

        response = await llm.ainvoke([HumanMessage(content=prompt)])
        elapsed_ms = (time.monotonic() - start) * 1000

        # Token tracking
        usage = {}
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            meta = response.usage_metadata
            usage = {
                f"{agent_name}_prompt_tokens": getattr(meta, "input_tokens", 0),
                f"{agent_name}_completion_tokens": getattr(meta, "output_tokens", 0),
                f"{agent_name}_total_tokens": getattr(meta, "total_tokens", 0),
            }

        raw = response.content or "[]"
        findings = _extract_json(raw)

        if not isinstance(findings, list):
            logger.warning(f"[{agent_name}] Expected list, got {type(findings)}")
            findings = []

        # Validate and normalize each finding
        validated = []
        for f in findings:
            if not isinstance(f, dict):
                continue
            if f.get("confidence", 0) < 0.7:
                continue  # Pre-filter low-confidence before reflection
            f.setdefault("fix_code", None)
            f.setdefault("code_snippet", None)
            validated.append(f)

        logger.info(
            f"[{agent_name}] Found {len(validated)} findings in {elapsed_ms:.0f}ms"
        )
        return validated, elapsed_ms, usage

    except Exception as e:
        elapsed_ms = (time.monotonic() - start) * 1000
        logger.error(f"[{agent_name}] Failed: {e}", exc_info=True)
        return [], elapsed_ms, {}
