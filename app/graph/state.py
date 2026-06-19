"""
LangGraph Review State — the shared state schema flowing through all graph nodes.
Uses TypedDict for LangGraph compatibility with proper annotations.
"""
from __future__ import annotations
from typing import Annotated, Any
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


def _merge_lists(existing: list, new: list) -> list:
    """Custom reducer: append new findings without overwriting."""
    return existing + new


def _merge_dicts(existing: dict, new: dict) -> dict:
    """Custom reducer: merge timing/token dicts."""
    return {**existing, **new}


class ReviewState(TypedDict):
    # Input fields
    review_id: str
    diff: str
    language: str
    filename: str
    context: str

    # Parsed structure (set by parse_node)
    parsed_diff: Any  # ParsedDiff
    diff_chunks: list[str]
    code_context: str

    # Accumulated findings from all agents (merged via reducer)
    findings: Annotated[list[dict], _merge_lists]

    # Per-agent timing in ms
    agent_timings: Annotated[dict[str, float], _merge_dicts]

    # Token usage per agent
    token_usage: Annotated[dict[str, int], _merge_dicts]

    # Pipeline errors (non-fatal)
    errors: Annotated[list[str], _merge_lists]

    # Final output
    report: Any  # ReviewReport — set by merge_node
