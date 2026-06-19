"""
Git diff parser — converts raw diff text into structured ParsedDiff objects.
Extracts: filename, added lines, removed lines, context lines, hunks.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field


@dataclass
class DiffLine:
    line_number: int
    content: str
    change_type: str  # "added", "removed", "context"


@dataclass
class DiffHunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLine] = field(default_factory=list)

    @property
    def added_lines(self) -> list[DiffLine]:
        return [l for l in self.lines if l.change_type == "added"]

    @property
    def removed_lines(self) -> list[DiffLine]:
        return [l for l in self.lines if l.change_type == "removed"]

    @property
    def context_lines(self) -> list[DiffLine]:
        return [l for l in self.lines if l.change_type == "context"]


@dataclass
class ParsedDiff:
    filename: str
    old_filename: str
    hunks: list[DiffHunk] = field(default_factory=list)
    raw_diff: str = ""

    @property
    def all_added_lines(self) -> list[DiffLine]:
        lines = []
        for hunk in self.hunks:
            lines.extend(hunk.added_lines)
        return lines

    @property
    def all_removed_lines(self) -> list[DiffLine]:
        lines = []
        for hunk in self.hunks:
            lines.extend(hunk.removed_lines)
        return lines

    @property
    def changed_code(self) -> str:
        """Returns only the changed (+ lines) code as a string."""
        return "\n".join(
            line.content for line in self.all_added_lines
        )

    def to_context_block(self) -> str:
        """
        Build a rich context block for LLM prompts showing
        what changed, where, and the surrounding context.
        """
        parts = [f"File: {self.filename}\n"]
        for i, hunk in enumerate(self.hunks):
            parts.append(
                f"\n--- Hunk {i+1} (lines {hunk.new_start}–{hunk.new_start + hunk.new_count}) ---"
            )
            for line in hunk.lines:
                prefix = {"added": "+", "removed": "-", "context": " "}[line.change_type]
                parts.append(f"  {line.line_number:>4} {prefix} {line.content}")
        return "\n".join(parts)


HUNK_HEADER_RE = re.compile(
    r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
)


def parse_diff(raw_diff: str, filename: str = "unknown") -> ParsedDiff:
    """
    Parse a raw git diff string into a structured ParsedDiff.

    Handles:
    - Single and multi-file diffs (returns first file's parsed diff)
    - Multiple hunks per file
    - Correctly tracks line numbers for added/removed/context lines
    """
    lines = raw_diff.splitlines()

    parsed = ParsedDiff(filename=filename, old_filename=filename, raw_diff=raw_diff)

    # Try to extract filename from diff header
    for line in lines[:5]:
        if line.startswith("+++ b/"):
            parsed.filename = line[6:].strip()
        elif line.startswith("--- a/"):
            parsed.old_filename = line[6:].strip()

    current_hunk: DiffHunk | None = None
    new_line_num = 0
    old_line_num = 0

    for raw_line in lines:
        hunk_match = HUNK_HEADER_RE.search(raw_line)
        if hunk_match:
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2) or 1)
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4) or 1)
            current_hunk = DiffHunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
            )
            parsed.hunks.append(current_hunk)
            new_line_num = new_start
            old_line_num = old_start
            continue

        if current_hunk is None:
            continue

        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            current_hunk.lines.append(
                DiffLine(
                    line_number=new_line_num,
                    content=raw_line[1:],
                    change_type="added",
                )
            )
            new_line_num += 1

        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            current_hunk.lines.append(
                DiffLine(
                    line_number=old_line_num,
                    content=raw_line[1:],
                    change_type="removed",
                )
            )
            old_line_num += 1

        elif not raw_line.startswith("\\"):
            # context line
            content = raw_line[1:] if raw_line.startswith(" ") else raw_line
            current_hunk.lines.append(
                DiffLine(
                    line_number=new_line_num,
                    content=content,
                    change_type="context",
                )
            )
            new_line_num += 1
            old_line_num += 1

    return parsed
