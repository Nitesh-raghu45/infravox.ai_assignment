"""Correctness specialist agent."""
from app.agents.base import run_agent


async def correctness_agent(state: dict) -> dict:
    findings, elapsed, usage = await run_agent(
        prompt_file="correctness.txt",
        variables={
            "language": state["language"],
            "filename": state["filename"],
            "diff_context": state.get("code_context", state["diff"]),
        },
        agent_name="correctness_agent",
        state=state,
    )
    return {
        "findings": findings,
        "agent_timings": {"correctness_agent": round(elapsed, 2)},
        "token_usage": usage,
    }
