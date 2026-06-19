"""Testing specialist agent."""
from app.agents.base import run_agent


async def testing_agent(state: dict) -> dict:
    findings, elapsed, usage = await run_agent(
        prompt_file="testing.txt",
        variables={
            "language": state["language"],
            "filename": state["filename"],
            "diff_context": state.get("code_context", state["diff"]),
        },
        agent_name="testing_agent",
        state=state,
    )
    return {
        "findings": findings,
        "agent_timings": {"testing_agent": round(elapsed, 2)},
        "token_usage": usage,
    }
