"""
Chunker — splits large diffs into manageable chunks for agent review.
Ensures each LLM call stays within context limits.
"""
from __future__ import annotations
from app.parser.diff_parser import ParsedDiff, DiffHunk
from app.utils.config import settings


def chunk_diff(parsed: ParsedDiff, max_lines: int | None = None) -> list[str]:
    """
    Split a ParsedDiff into text chunks, each containing at most `max_lines`
    lines of changed code. Each chunk is a self-contained context block
    suitable for passing to an LLM.

    For small diffs (most PRs), this returns a single chunk.
    """
    max_lines = max_lines or settings.max_chunk_lines
    chunks: list[str] = []
    current_lines: list[str] = [f"File: {parsed.filename}\n"]
    current_count = 0

    for i, hunk in enumerate(parsed.hunks):
        hunk_text = _hunk_to_text(i + 1, hunk)
        hunk_line_count = len(hunk.lines)

        if current_count + hunk_line_count > max_lines and current_count > 0:
            chunks.append("\n".join(current_lines))
            current_lines = [f"File: {parsed.filename} (continued)\n"]
            current_count = 0

        current_lines.append(hunk_text)
        current_count += hunk_line_count

    if current_lines:
        chunks.append("\n".join(current_lines))

    return chunks or [parsed.to_context_block()]


def _hunk_to_text(index: int, hunk: DiffHunk) -> str:
    lines = [
        f"\n--- Hunk {index} (lines {hunk.new_start}–{hunk.new_start + hunk.new_count - 1}) ---"
    ]
    for line in hunk.lines:
        prefix = {"added": "+", "removed": "-", "context": " "}[line.change_type]
        lines.append(f"  {line.line_number:>4} {prefix} {line.content}")
    return "\n".join(lines)
