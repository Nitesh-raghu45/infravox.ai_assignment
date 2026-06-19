"""
Application factory — creates and configures the FastAPI app.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.api import review_router, health_router
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("InfraVox AI Code Reviewer starting up...")
    yield
    logger.info("InfraVox AI Code Reviewer shutting down...")


def create_app() -> FastAPI:
    app = FastAPI(
        title="InfraVox AI Code Reviewer",
        description=(
            "Production-grade LangGraph multi-agent pipeline for AI-powered code review. "
            "Accepts raw GitHub PR diffs and returns structured, line-level reviews "
            "with severity ratings, code fixes, and an overall verdict."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(review_router, prefix="/review", tags=["Review"])
    app.include_router(health_router, tags=["Health"])

    return app
