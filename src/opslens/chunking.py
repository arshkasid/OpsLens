"""Structure-aware chunking: Markdown by heading, Terraform/Bicep by resource block."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source: str  # path relative to the corpus root
    start_line: int  # 1-indexed, inclusive
    end_line: int
    heading: str
    text: str

    @property
    def citation(self) -> str:
        return f"{self.source}:{self.start_line}-{self.end_line}"


_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_TF_BLOCK = re.compile(r'^(resource|module|data|variable|output|locals|provider)\b[^{]*\{?\s*$')
_BICEP_BLOCK = re.compile(r"^(resource|module|param|var|output)\s+\w+")
MAX_CHUNK_LINES = 60


def _split_long(chunks: list[Chunk], source: str, heading: str, lines: list[str], start: int) -> None:
    for offset in range(0, len(lines), MAX_CHUNK_LINES):
        part = lines[offset : offset + MAX_CHUNK_LINES]
        s = start + offset
        e = s + len(part) - 1
        text = "\n".join(part).strip()
        if text:
            chunks.append(Chunk(f"{source}#{s}", source, s, e, heading, text))


def chunk_markdown(source: str, content: str) -> list[Chunk]:
    lines = content.splitlines()
    chunks: list[Chunk] = []
    heading, start, buf = Path(source).stem, 1, []
    in_fence = False
    for i, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        has_body = any(b.strip() and not _HEADING.match(b) for b in buf)
        if m and has_body:
            _split_long(chunks, source, heading, buf, start)
            buf, start = [], i
        if m:
            heading = m.group(2).strip()
        buf.append(line)
    if buf:
        _split_long(chunks, source, heading, buf, start)
    return chunks


def chunk_iac(source: str, content: str) -> list[Chunk]:
    """Split on top-level blocks; a new block begins at a non-indented keyword line."""
    pattern = _BICEP_BLOCK if source.endswith(".bicep") else _TF_BLOCK
    lines = content.splitlines()
    chunks: list[Chunk] = []
    heading, start, buf = Path(source).name, 1, []
    for i, line in enumerate(lines, start=1):
        if pattern.match(line) and buf:
            _split_long(chunks, source, heading, buf, start)
            buf, start = [], i
        if pattern.match(line):
            heading = line.strip().rstrip("{").strip()
        buf.append(line)
    if buf:
        _split_long(chunks, source, heading, buf, start)
    return chunks


def chunk_file(root: Path, path: Path) -> list[Chunk]:
    source = path.relative_to(root).as_posix()
    content = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix in {".md", ".markdown"}:
        return chunk_markdown(source, content)
    if path.suffix in {".tf", ".bicep"}:
        return chunk_iac(source, content)
    return []
