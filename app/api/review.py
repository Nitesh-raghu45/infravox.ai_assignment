"""
Review API endpoints — POST /review, GET /review/{id}, GET /reviews
"""
import uuid
import asyncio
from typing import AsyncGenerator
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse

from app.models.review import ReviewRequest, ReviewReport
from app.graph.builder import build_review_graph, run_pipeline_with_cache
from app.storage.memory import review_store
from app.utils.logger import get_logger
from app.utils.timer import Timer

logger = get_logger(__name__)
router = APIRouter()


@router.post("", response_model=ReviewReport, summary="Submit a PR diff for AI code review")
async def create_review(request: ReviewRequest) -> ReviewReport:
    """
    Submit a raw git diff for multi-agent AI code review.

    The pipeline:
    1. Parse the diff into structured chunks
    2. Build rich context for each chunk
    3. Run 5 specialist agents in parallel (Security, Performance, Correctness, Style, Testing)
    4. Reflect on findings to remove hallucinations
    5. Deduplicate overlapping findings
    6. Deterministically score severity
    7. Generate concrete code fixes
    8. Produce the final ReviewReport
    """
    review_id = str(uuid.uuid4())
    timer = Timer()

    logger.info(f"[{review_id}] Starting review for {request.filename or 'unknown file'}")

    try:
        result = await run_pipeline_with_cache({
            "review_id": review_id,
            "diff": request.diff,
            "language": request.language,
            "filename": request.filename or "unknown",
            "context": request.context or "",
            "findings": [],
            "agent_timings": {},
            "token_usage": {},
            "errors": [],
        })

        report: ReviewReport = result["report"]
        review_store.save(review_id, report)

        elapsed = timer.elapsed_ms()
        logger.info(f"[{review_id}] Review complete in {elapsed:.0f}ms — verdict: {report.verdict}")
        return report

    except Exception as e:
        logger.error(f"[{review_id}] Review pipeline failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Review pipeline error: {str(e)}")


@router.post("/stream", summary="Stream a PR diff review via Server-Sent Events")
async def stream_review(request: ReviewRequest, req: Request):
    """
    Stream code review progress using Server-Sent Events.
    Emits agent-level progress events and the final report.
    """
    review_id = str(uuid.uuid4())

    async def event_generator() -> AsyncGenerator[dict, None]:
        import json as _json
        yield {"event": "start", "data": f'{{"review_id": "{review_id}", "status": "started"}}'}
        await asyncio.sleep(0.05)

        state = {
            "review_id": review_id,
            "diff": request.diff,
            "language": request.language,
            "filename": request.filename or "unknown",
            "context": request.context or "",
            "findings": [],
            "agent_timings": {},
            "token_usage": {},
            "errors": [],
        }

        try:
            # Stream events from the graph — emit SSE for each completed node
            graph = build_review_graph(streaming=True)
            final_result = None

            async for event in graph.astream(state, stream_mode="updates"):
                for node_name, node_output in event.items():
                    yield {
                        "event": "agent_complete",
                        "data": _json.dumps({"agent": node_name, "status": "complete"}),
                    }
                    await asyncio.sleep(0.02)
                    if node_name == "merge_node" and node_output.get("report"):
                        final_result = node_output

            # If we didn't capture the report from stream, do a final invoke
            if not final_result:
                final_result = await build_review_graph().ainvoke(state)

            report: ReviewReport = final_result.get("report") or (await run_pipeline_with_cache(state))["report"]
            review_store.save(review_id, report)
            yield {"event": "complete", "data": report.model_dump_json()}

        except Exception as e:
            logger.error(f"[{review_id}] Stream error: {e}", exc_info=True)
            yield {"event": "error", "data": f'{{"error": "{str(e)}"}}'}

    return EventSourceResponse(event_generator())


@router.get("/{review_id}", response_model=ReviewReport, summary="Get a stored review by ID")
async def get_review(review_id: str) -> ReviewReport:
    """Retrieve a previously computed review report by its UUID."""
    report = review_store.get(review_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found")
    return report


@router.get("", summary="List all stored reviews")
async def list_reviews() -> dict:
    """List all review IDs and their verdicts."""
    all_reviews = review_store.list_all()
    return {
        "total": len(all_reviews),
        "reviews": [
            {
                "id": r.review_id,
                "filename": r.filename,
                "verdict": r.verdict,
                "overall_severity": r.overall_severity,
                "total_findings": r.statistics.total_findings,
                "created_at": r.created_at,
            }
            for r in all_reviews
        ],
    }
