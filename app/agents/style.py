"""Style specialist agent."""
from app.agents.base import run_agent


async def style_agent(state: dict) -> dict:
    findings, elapsed, usage = await run_agent(
        prompt_file="style.txt",
        variables={
            "language": state["language"],
            "filename": state["filename"],
            "diff_context": state.get("code_context", state["diff"]),
        },
        agent_name="style_agent",
        state=state,
    )
    return {
        "findings": findings,
        "agent_timings": {"style_agent": round(elapsed, 2)},
        "token_usage": usage,
    }
