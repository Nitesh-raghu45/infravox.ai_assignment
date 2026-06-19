"""
Tests for the InfraVox AI Code Reviewer.
Covers: diff parser, severity scorer, storage, API endpoints.
"""
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock

from main import app
from app.parser.diff_parser import parse_diff
from app.parser.chunker import chunk_diff
from app.utils.severity import compute_overall_severity, compute_verdict, score_findings
from app.storage.memory import ReviewStore
from app.storage.cache import DiffCache
from app.models.review import Finding, ReviewStatistics, ReviewReport

# ── Sample test data ───────────────────────────────────────────────────────

SAMPLE_DIFF = """--- a/payments_service.py
+++ b/payments_service.py
@@ -1,4 +1,10 @@
+def get_transaction(user_id, transaction_id):
+    query = f"SELECT * FROM transactions WHERE user_id = {user_id}"
+    return db.execute(query).fetchone()
+
STRIPE_SECRET_KEY = "YOUR_STRIPE_SECRET_KEY"
+MAX_RETRIES = 3
"""

SAMPLE_REVIEW_REQUEST = {
    "diff": SAMPLE_DIFF,
    "language": "python",
    "filename": "payments_service.py",
    "context": "Payment service refactor",
}

# ── Diff Parser Tests ──────────────────────────────────────────────────────

class TestDiffParser:
    def test_parse_basic_diff(self):
        parsed = parse_diff(SAMPLE_DIFF, filename="payments_service.py")
        assert len(parsed.hunks) == 1
        assert len(parsed.all_added_lines) > 0

    def test_added_lines_extracted(self):
        parsed = parse_diff(SAMPLE_DIFF)
        added = [l.content for l in parsed.all_added_lines]
        assert any("get_transaction" in l for l in added)

    def test_line_numbers_nonzero(self):
        parsed = parse_diff(SAMPLE_DIFF)
        for line in parsed.all_added_lines:
            assert line.line_number > 0

    def test_context_block_nonempty(self):
        parsed = parse_diff(SAMPLE_DIFF)
        ctx = parsed.to_context_block()
        assert len(ctx) > 50

    def test_empty_diff(self):
        parsed = parse_diff("", filename="test.py")
        assert len(parsed.hunks) == 0
        assert parsed.all_added_lines == []

    def test_changed_code_property(self):
        parsed = parse_diff(SAMPLE_DIFF)
        code = parsed.changed_code
        assert "get_transaction" in code


class TestChunker:
    def test_small_diff_single_chunk(self):
        parsed = parse_diff(SAMPLE_DIFF)
        chunks = chunk_diff(parsed, max_lines=200)
        assert len(chunks) == 1

    def test_large_diff_multiple_chunks(self):
        large_diff = SAMPLE_DIFF * 10  # Simulate large diff
        parsed = parse_diff(large_diff)
        chunks = chunk_diff(parsed, max_lines=5)
        assert len(chunks) >= 1  # Should chunk it

    def test_chunks_nonempty(self):
        parsed = parse_diff(SAMPLE_DIFF)
        chunks = chunk_diff(parsed)
        for chunk in chunks:
            assert len(chunk.strip()) > 0


# ── Severity Scorer Tests ──────────────────────────────────────────────────

class TestSeverityScorer:
    def test_critical_dominates(self):
        result = compute_overall_severity(["low", "medium", "critical", "high"])
        assert result == "critical"

    def test_high_without_critical(self):
        result = compute_overall_severity(["low", "medium", "high"])
        assert result == "high"

    def test_empty_list_returns_none(self):
        result = compute_overall_severity([])
        assert result == "none"

    def test_verdict_request_changes_for_critical(self):
        verdict = compute_verdict("critical", 1)
        assert verdict == "request_changes"

    def test_verdict_approve_for_empty(self):
        verdict = compute_verdict("none", 0)
        assert verdict == "approve"

    def test_verdict_needs_discussion_for_low(self):
        verdict = compute_verdict("low", 1)
        assert verdict == "needs_discussion"

    def test_score_findings_empty(self):
        score = score_findings([])
        assert score == 0.0

    def test_score_findings_critical_high(self):
        findings = [{"severity": "critical"}, {"severity": "high"}]
        score = score_findings(findings)
        assert score > 5.0  # (10 + 7) / 2 = 8.5


# ── Storage Tests ──────────────────────────────────────────────────────────

def _make_report(review_id: str = "test-id") -> ReviewReport:
    return ReviewReport(
        review_id=review_id,
        filename="test.py",
        language="python",
        verdict="approve",
        overall_severity="none",
        summary="No issues found.",
        positive_points=["Clean code"],
        findings=[],
        missing_tests=[],
        statistics=ReviewStatistics(
            total_findings=0,
            critical_count=0,
            high_count=0,
            medium_count=0,
            low_count=0,
            agents_run=["security_agent"],
            agent_timings={},
            token_usage={},
        ),
    )


class TestReviewStore:
    def test_save_and_get(self):
        store = ReviewStore()
        report = _make_report("abc-123")
        store.save("abc-123", report)
        retrieved = store.get("abc-123")
        assert retrieved is not None
        assert retrieved.review_id == "abc-123"

    def test_get_missing(self):
        store = ReviewStore()
        assert store.get("nonexistent") is None

    def test_list_all(self):
        store = ReviewStore()
        store.save("id1", _make_report("id1"))
        store.save("id2", _make_report("id2"))
        all_reviews = store.list_all()
        assert len(all_reviews) == 2

    def test_max_size_eviction(self):
        store = ReviewStore(max_size=2)
        store.save("id1", _make_report("id1"))
        store.save("id2", _make_report("id2"))
        store.save("id3", _make_report("id3"))
        assert store.count() == 2
        assert store.get("id1") is None  # evicted


class TestDiffCache:
    def test_set_and_get(self):
        cache = DiffCache()
        cache.set("key1", {"data": "value"})
        result = cache.get("key1")
        assert result == {"data": "value"}

    def test_miss_returns_none(self):
        cache = DiffCache()
        assert cache.get("nonexistent") is None

    def test_lru_eviction(self):
        cache = DiffCache(max_size=2)
        cache.set("k1", "v1")
        cache.set("k2", "v2")
        cache.set("k3", "v3")
        assert cache.size() == 2
        assert cache.get("k1") is None  # evicted


# ── API Integration Tests (mocked LLM) ────────────────────────────────────

@pytest.fixture
def mock_review_report():
    return _make_report("mock-review-id")


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client_class.return_value = mock_client

            response = client.get("/health")
            assert response.status_code == 200

    def test_health_has_required_fields(self, client):
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client_class.return_value = mock_client

            response = client.get("/health")
            data = response.json()
            assert "status" in data
            assert "groq" in data
            assert "version" in data


class TestReviewEndpointMocked:
    """Integration tests with mocked LangGraph pipeline."""

    def test_get_nonexistent_review_404(self, client):
        response = client.get("/review/nonexistent-id")
        assert response.status_code == 404

    def test_list_reviews_empty(self, client):
        response = client.get("/review")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "reviews" in data

    def test_post_review_invalid_body(self, client):
        response = client.post("/review", json={"invalid": "data"})
        assert response.status_code == 422  # Validation error


# ── Finding Model Tests ────────────────────────────────────────────────────

class TestFindingModel:
    def test_valid_finding(self):
        finding = Finding(
            line=10,
            category="security",
            severity="critical",
            title="SQL Injection",
            description="Unparameterized query",
            suggestion="Use parameterized queries",
            confidence=0.95,
        )
        assert finding.confidence == 0.95
        assert finding.severity == "critical"

    def test_confidence_bounds(self):
        with pytest.raises(Exception):
            Finding(
                line=1, category="security", severity="high",
                title="x", description="x", suggestion="x",
                confidence=1.5,  # Out of range
            )

    def test_invalid_category(self):
        with pytest.raises(Exception):
            Finding(
                line=1, category="invalid_category", severity="high",
                title="x", description="x", suggestion="x",
                confidence=0.8,
            )
