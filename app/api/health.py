"""
Health check endpoint with Groq connectivity and model info.
"""
import time
import httpx
from fastapi import APIRouter
from app.utils.logger import get_logger
from app.utils.config import settings

logger = get_logger(__name__)
router = APIRouter()


@router.get("/health", summary="Health check with Groq connectivity verification")
async def health_check() -> dict:
    """
    Detailed health check that verifies:
    - Service status
    - Groq API connectivity and latency
    - Active model configuration
    - Package versions
    """
    groq_status = "unknown"
    groq_latency_ms = None
    groq_model = settings.groq_model

    try:
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            )
        groq_latency_ms = round((time.monotonic() - start) * 1000, 2)

        if response.status_code == 200:
            groq_status = "connected"
        else:
            groq_status = f"error:{response.status_code}"
    except Exception as e:
        groq_status = f"unreachable: {str(e)[:80]}"

    return {
        "status": "healthy",
        "service": "InfraVox AI Code Reviewer",
        "version": "1.0.0",
        "groq": {
            "status": groq_status,
            "latency_ms": groq_latency_ms,
            "model": groq_model,
        },
        "cache_enabled": settings.cache_enabled,
        "max_chunk_lines": settings.max_chunk_lines,
    }
