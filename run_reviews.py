"""
run_reviews.py — Read the 3 test diffs and POST them to the review API.
Saves responses as diff1_review.json, diff2_review.json, diff3_review.json
"""
import asyncio
import json
import sys
from pathlib import Path
import httpx

BASE_URL = "http://localhost:8000"
DIFFS_DIR = Path(__file__).parent

DIFFS = [
    ("diff1_python.txt",     "python",     "payments_service.py",  "diff1_review.json"),
    ("diff2_javascript.txt", "javascript", "userController.js",    "diff2_review.json"),
    ("diff3_typescript.txt", "typescript", "orderService.ts",      "diff3_review.json"),
]

OUTPUT_DIR = Path(__file__).parent / "reviews"


async def review_diff(
    client: httpx.AsyncClient,
    diff_file: str,
    language: str,
    filename: str,
    output_file: str,
) -> None:
    diff_path = DIFFS_DIR / diff_file
    if not diff_path.exists():
        print(f"❌ Diff file not found: {diff_path}")
        return

    diff_text = diff_path.read_text(encoding="utf-8")

    print(f"\n📤 Submitting {diff_file} ({language})...")

    try:
        response = await client.post(
            f"{BASE_URL}/review",
            json={
                "diff": diff_text,
                "language": language,
                "filename": filename,
            },
            timeout=120.0,  # LLM calls can take a while
        )
        response.raise_for_status()
        report = response.json()

        OUTPUT_DIR.mkdir(exist_ok=True)
        out_path = OUTPUT_DIR / output_file
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        verdict = report.get("verdict", "unknown")
        severity = report.get("overall_severity", "unknown")
        n_findings = report.get("statistics", {}).get("total_findings", 0)
        cache_hit = report.get("statistics", {}).get("cache_hit", False)
        cache_tag = " [CACHE HIT]" if cache_hit else ""

        print(f"✅ {filename}: {n_findings} findings | verdict={verdict} | severity={severity}{cache_tag}")
        print(f"   💾 Saved → {out_path}")

    except httpx.ConnectError:
        print(f"❌ Could not connect to {BASE_URL}. Is the server running?")
        print("   Run: uvicorn main:app --reload")
        sys.exit(1)
    except httpx.HTTPStatusError as e:
        print(f"❌ HTTP {e.response.status_code}: {e.response.text[:300]}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")


async def main():
    print("🚀 InfraVox AI Code Reviewer — Running all 3 diffs\n")

    # Check server is up
    async with httpx.AsyncClient() as client:
        try:
            r = await client.get(f"{BASE_URL}/health", timeout=5.0)
            health = r.json()
            groq = health.get("groq", {})
            print(f"✅ Server healthy | Groq: {groq.get('status')} ({groq.get('latency_ms')} ms)")
            print(f"   Model: {groq.get('model')}")
        except Exception as e:
            print(f"⚠️  Health check failed: {e} — proceeding anyway...")

        for diff_file, language, filename, output_file in DIFFS:
            await review_diff(client, diff_file, language, filename, output_file)

    print(f"\n✅ All reviews complete. JSON outputs in: {OUTPUT_DIR}/")


if __name__ == "__main__":
    asyncio.run(main())
