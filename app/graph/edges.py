"""
Edge definitions for the LangGraph review pipeline.

The graph edges are assembled in builder.py.
This module documents the edge logic and provides
edge condition functions if conditional routing is needed.

Current graph topology:
    START → parse
    parse → [security_agent, performance_agent, correctness_agent, style_agent, testing_agent]
    [all 5 agents] → reflection_agent
    reflection_agent → fix_generator_node
    fix_generator_node → merge_node
    merge_node → END

All edges are unconditional — the supervisor pattern decides what to run
based on the accumulated state, not conditional branching.
"""


def should_run_security(state: dict) -> bool:
    """
    Supervisor condition: always run security agent.
    Could be extended to skip for known-safe file types.
    """
    return True


def should_run_performance(state: dict) -> bool:
    """Supervisor condition: always run performance agent."""
    return True


def should_run_correctness(state: dict) -> bool:
    """Supervisor condition: always run correctness agent."""
    return True


def should_run_style(state: dict) -> bool:
    """Supervisor condition: run style agent for non-config files."""
    filename = state.get("filename", "")
    skip_extensions = {".json", ".yaml", ".yml", ".toml", ".env", ".txt"}
    return not any(filename.endswith(ext) for ext in skip_extensions)


def should_run_testing(state: dict) -> bool:
    """Supervisor condition: skip testing agent for test files themselves."""
    filename = state.get("filename", "")
    return "test" not in filename.lower() and "spec" not in filename.lower()
