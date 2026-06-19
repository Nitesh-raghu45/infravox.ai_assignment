"""
LangGraph graph builder — assembles the full review pipeline as a StateGraph.

Architecture:
    START → parse → [security, performance, correctness, style, testing] (parallel)
          → reflection → fix_generator → merge → END

The 5 specialist agents run in parallel using LangGraph's Send API / fan-out pattern.
"""
from __future__ import annotations
import hashlib

from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph

from app.graph.state import ReviewState
from app.graph.nodes import (
    parse_node,
    run_security,
    run_performance,
    run_correctness,
    run_style,
    run_testing,
    run_reflection,
    run_fix_generator,
    merge_node,
)
from app.storage.cache import review_cache
from app.utils.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_compiled_graph: CompiledStateGraph | None = None


def build_review_graph(streaming: bool = False) -> CompiledStateGraph:
    """
    Build and compile the LangGraph review pipeline.
    Caches the compiled graph for reuse (LangGraph compilation is expensive).
    """
    global _compiled_graph
    if _compiled_graph is not None and not streaming:
        return _compiled_graph

    builder = StateGraph(ReviewState)

    # ── Nodes ──────────────────────────────────────────────────────────────
    builder.add_node("parse", parse_node)
    builder.add_node("security_agent", run_security)
    builder.add_node("performance_agent", run_performance)
    builder.add_node("correctness_agent", run_correctness)
    builder.add_node("style_agent", run_style)
    builder.add_node("testing_agent", run_testing)
    builder.add_node("reflection_agent", run_reflection)
    builder.add_node("fix_generator_node", run_fix_generator)
    builder.add_node("merge_node", merge_node)

    # ── Edges ──────────────────────────────────────────────────────────────
    # START → parse
    builder.add_edge(START, "parse")

    # parse → all 5 specialist agents (parallel fan-out)
    SPECIALIST_AGENTS = [
        "security_agent",
        "performance_agent",
        "correctness_agent",
        "style_agent",
        "testing_agent",
    ]
    for agent in SPECIALIST_AGENTS:
        builder.add_edge("parse", agent)

    # All 5 agents → reflection (fan-in — LangGraph waits for all to complete)
    for agent in SPECIALIST_AGENTS:
        builder.add_edge(agent, "reflection_agent")

    # reflection → fix_generator → merge → END
    builder.add_edge("reflection_agent", "fix_generator_node")
    builder.add_edge("fix_generator_node", "merge_node")
    builder.add_edge("merge_node", END)

    compiled = builder.compile()

    if not streaming:
        _compiled_graph = compiled

    return compiled


async def run_pipeline_with_cache(state: dict) -> dict:
    """
    Run the review pipeline with SHA-256 caching.
    If the same diff was reviewed before, return cached result immediately.
    """
    diff = state.get("diff", "")
    lang = state.get("language", "")
    cache_key = hashlib.sha256(f"{diff}:{lang}".encode()).hexdigest()

    if settings.cache_enabled:
        cached = review_cache.get(cache_key)
        if cached:
            logger.info(f"[cache] HIT for key {cache_key[:12]}…")
            state["_cache_hit"] = True
            cached["review_id"] = state["review_id"]  # Use fresh ID
            return {"report": cached, "_cache_hit": True}

    graph = build_review_graph()
    result = await graph.ainvoke(state)

    if settings.cache_enabled and result.get("report"):
        review_cache.set(cache_key, result["report"])

    return result
