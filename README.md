# 🤖 InfraVox AI Code Reviewer

> Production-grade LangGraph multi-agent pipeline for AI-powered pull request review.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green.svg)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2-purple.svg)](https://langchain-ai.github.io/langgraph/)
[![Groq](https://img.shields.io/badge/Groq-Llama3--70B-orange.svg)](https://groq.com)

---

## 🚀 One-Command Start

```bash
# 1. Clone and enter directory
cd infravox.ai

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set your Groq API key
cp .env.example .env
# Edit .env: GROQ_API_KEY=your_key_here

# 4. Start the server
uvicorn main:app --reload
```

Server runs at: **http://localhost:8000**  
API docs: **http://localhost:8000/docs**

---

## 📐 Architecture

This is not a basic 5-agent pipeline. It's a production-grade AI service.

```
POST /review
     │
     ▼
┌─────────────────────────────────────────────┐
│           DiffParser + Chunker               │
│  Extracts: hunks, line numbers, add/remove   │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
           ┌──────────────────┐
           │  ContextBuilder   │
           │  (Rich prompts)   │
           └────────┬─────────┘
                    │
                    ▼
         ┌──────────────────────┐
         │   LangGraph Supervisor│
         └──────────┬───────────┘
                    │
     ┌──────────────┼──────────────────────────┐
     ▼              ▼              ▼            ▼           ▼
Security      Performance    Correctness    Style      Testing
  Agent          Agent          Agent       Agent       Agent
     │              │              │            │           │
     └──────────────┴──────────────┴────────────┴───────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │   Reflection Agent   │
                        │  (Remove hallucins)  │
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │  Deduplication Pass  │
                        │  (Python, not LLM)   │
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │  Severity Scorer     │
                        │  (Deterministic)     │
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │  Code Fix Generator  │
                        │  (Actual fix code)   │
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │   Merge + Report     │
                        │  JSON + Markdown     │
                        └─────────────────────┘
```

### Why This Architecture?

| Feature | Basic Approach | This System |
|---------|---------------|-------------|
| Diff ingestion | Raw diff → LLM | Structured parse → rich context |
| Agent execution | Sequential | **Parallel fan-out** |
| False positives | High | **Reflection agent** removes them |
| Deduplication | LLM-based | **Deterministic Python** (reliable) |
| Severity scoring | LLM guesses | **Deterministic weights** (critical=10, high=7...) |
| Code fixes | Text suggestions | **Actual corrected code** |
| Caching | None | **SHA-256 hash** of diff — no redundant LLM calls |
| Output | JSON | **JSON + Markdown** report |

---

## 🌐 API Endpoints

### `POST /review`
Submit a PR diff for AI code review.

```bash
curl -X POST http://localhost:8000/review \
  -H "Content-Type: application/json" \
  -d '{
    "diff": "$(cat diff1_python.txt)",
    "language": "python",
    "filename": "payments_service.py"
  }'
```

**Response:** Full `ReviewReport` JSON (see schema below).

### `GET /review/{id}`
Retrieve a stored review by UUID.

### `GET /review`
List all stored reviews with metadata.

### `GET /health`
Detailed health check including Groq connectivity and latency.

### `POST /review/stream`
Server-Sent Events stream — emits progress events per agent, then final report.

---

## 📊 ReviewReport Schema

```json
{
  "review_id": "uuid-v4",
  "filename": "payments_service.py",
  "language": "python",
  "verdict": "request_changes",
  "overall_severity": "critical",
  "summary": "This PR adds a refund endpoint...",
  "positive_points": ["Adds MAX_RETRIES constant"],
  "findings": [
    {
      "line": 7,
      "category": "security",
      "severity": "critical",
      "title": "SQL Injection via f-string interpolation",
      "description": "...",
      "suggestion": "Use parameterized queries",
      "code_snippet": "query = f\"SELECT * FROM transactions WHERE user_id = {user_id}\"",
      "fix_code": "query = \"SELECT * FROM transactions WHERE user_id = %s\"\ndb.execute(query, (user_id,))",
      "confidence": 0.98
    }
  ],
  "missing_tests": ["No tests for refund idempotency"],
  "statistics": {
    "total_findings": 5,
    "critical_count": 2,
    "high_count": 1,
    "medium_count": 1,
    "low_count": 1,
    "agents_run": ["security_agent", "performance_agent", ...],
    "agent_timings": { "security_agent": 420.5, "merge_node": 90.2 },
    "token_usage": { "security_agent_total_tokens": 1240, "grand_total": 6800 },
    "cache_hit": false
  },
  "created_at": "2024-01-15T10:30:00Z",
  "markdown_report": "# AI Code Review..."
}
```

---

## 🔬 Running Reviews on All 3 Diffs

```bash
# With server running:
python run_reviews.py
```

Outputs saved to `reviews/` directory:
- `reviews/diff1_review.json`
- `reviews/diff2_review.json`
- `reviews/diff3_review.json`

---

## 🧪 Running Tests

```bash
pytest tests/ -v
```

Test coverage includes:
- Diff parser (parse, chunking, line numbers)
- Severity scorer (deterministic logic)
- Storage (save, get, eviction)
- Cache (LRU, hit/miss)
- API endpoints (health, review CRUD, validation)
- Pydantic model validation

---

## 🐳 Docker

```bash
docker-compose up --build
```

---

## 🏗 Project Structure

```
infravox.ai/
├── main.py                     # Entrypoint
├── requirements.txt
├── pyproject.toml              # pytest + ruff + black config
├── Dockerfile
├── docker-compose.yml
├── run_reviews.py              # Submit all 3 diffs, save JSONs
├── .env.example
│
├── app/
│   ├── core.py                 # FastAPI factory
│   ├── api/
│   │   ├── review.py           # POST/GET /review, SSE stream
│   │   └── health.py           # GET /health
│   │
│   ├── graph/
│   │   ├── state.py            # ReviewState TypedDict with reducers
│   │   ├── nodes.py            # All node functions
│   │   └── builder.py          # StateGraph assembly + cache
│   │
│   ├── agents/
│   │   ├── base.py             # LLM client, JSON extractor, timing
│   │   ├── security.py
│   │   ├── performance.py
│   │   ├── correctness.py
│   │   ├── style.py
│   │   ├── testing.py
│   │   ├── reflection.py       # ⭐ Hallucination removal
│   │   └── fix_generator.py    # ⭐ Concrete code fixes
│   │
│   ├── prompts/                # Structured, role-based prompts
│   │   ├── security.txt
│   │   ├── performance.txt
│   │   ├── correctness.txt
│   │   ├── style.txt
│   │   ├── testing.txt
│   │   ├── reflection.txt
│   │   └── merge.txt
│   │
│   ├── parser/
│   │   ├── diff_parser.py      # Structured git diff parsing
│   │   └── chunker.py          # Large diff splitting
│   │
│   ├── models/
│   │   └── review.py           # ReviewRequest, Finding, ReviewReport
│   │
│   ├── storage/
│   │   ├── memory.py           # In-memory review store
│   │   └── cache.py            # SHA-256 diff cache
│   │
│   └── utils/
│       ├── config.py           # Settings via pydantic-settings
│       ├── logger.py           # Structured logger
│       ├── timer.py            # High-res timer
│       └── severity.py         # Deterministic severity scoring
│
├── tests/
│   └── test_review.py          # Full pytest suite
│
└── reviews/                    # Auto-created, JSON review outputs
```

---

## 🎯 Architectural Decisions

### ✅ What I'm Most Proud Of

**The Reflection Agent.** Most multi-agent pipelines ship whatever the specialist agents produce. After parallelizing 5 agents over the same diff, you inevitably get duplicates and occasional hallucinations (e.g., "hardcoded API key on line 15" when the line contains something else). The reflection agent does a second LLM pass over all findings with the original diff in context, explicitly tasked with removing invalid findings, fixing line numbers, and catching duplicates. This dramatically reduces false positives — the number one failure mode of automated code review.

**Deterministic Severity Scoring.** The verdict and severity are computed with Python arithmetic (critical=10, high=7, medium=4, low=1), not by asking an LLM. This makes the scoring reproducible, auditable, and immune to LLM mood swings.

**Structured Diff Parsing.** Raw diff strings are not sent to LLMs as-is. The `DiffParser` extracts structured hunks with exact line numbers, added/removed/context line classification, and builds a rich context block. This improves line-number accuracy significantly.

### ⚠️ What I'd Do Differently

**Persistent storage.** The in-memory store loses reviews on restart. A production system would use Redis or PostgreSQL with the `review_id` as primary key.

**Chunk-level parallel review.** For very large PRs (1000+ line diffs), the current approach sends one chunk per agent. A better design would fan out each chunk to its own agent run and aggregate findings across chunks.

**Confidence calibration.** The 0.7 confidence threshold is a reasonable heuristic but isn't calibrated empirically. With a labeled dataset of true/false positives, this threshold could be tuned per agent.

### ❓ Questions for the Engineering Team

- How do you handle the feedback loop where false positives erode engineer trust in the reviewer? Do you have a thumbs-up/down system per finding that feeds back into the prompts?
- What's the latency budget for a review in your GitHub Actions pipeline? That would drive whether Groq's Llama 3 70B is fast enough or whether you'd want to use the 8B model for lower-severity checks.

---

## ⚙️ Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | *(required)* | Groq API key from console.groq.com |
| `GROQ_MODEL` | `llama3-70b-8192` | Groq model to use |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `CACHE_ENABLED` | `true` | Enable SHA-256 diff caching |
| `MAX_CHUNK_LINES` | `150` | Max diff lines per LLM chunk |

---

## 🤖 AI Assistance Note

This project was scaffolded with AI coding assistance (Antigravity/Claude) for boilerplate generation, prompt drafting, and architecture review. All architectural decisions, prompt engineering, the reflection pattern, and the deterministic severity scoring design are original choices made to exceed the basic assignment requirements.

---

*abhijit@infravox.ai | infravox.ai*
