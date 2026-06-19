"""
In-memory review storage backed by an ordered dict.
Thread-safe enough for single-process FastAPI with asyncio.
"""
from __future__ import annotations
from collections import OrderedDict
from typing import Optional
from app.models.review import ReviewReport


class ReviewStore:
    def __init__(self, max_size: int = 500):
        self._store: OrderedDict[str, ReviewReport] = OrderedDict()
        self._max_size = max_size

    def save(self, review_id: str, report: ReviewReport) -> None:
        if len(self._store) >= self._max_size:
            self._store.popitem(last=False)  # Evict oldest
        self._store[review_id] = report

    def get(self, review_id: str) -> Optional[ReviewReport]:
        return self._store.get(review_id)

    def list_all(self) -> list[ReviewReport]:
        return list(reversed(list(self._store.values())))

    def count(self) -> int:
        return len(self._store)


# Singleton instance shared across requests
review_store = ReviewStore()
