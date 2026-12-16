"""Cut a document into the chunks the index embeds: its metadata, then its H1 and H2 sections."""

from __future__ import annotations

from dataclasses import dataclass

from agent_knowledge_base import sections
from agent_knowledge_base.document import Document

MAX_CHARACTERS = 2000
FENCES = ("```", "~~~")


@dataclass(frozen=True)
class Chunk:
    """A passage with its heading path. Lines are those of the file as committed, 1-based and inclusive."""

    header: str
    line_start: int
    line_end: int
    text: str


def chunks(found: Document) -> list[Chunk]:
    """Return the head chunk (title, metadata, text before the first heading), then each section's chunks."""
    lines = found.body.splitlines()
    parts = sections.split(found.body)
    first = parts[0].start if parts else len(lines) + 1
    preamble = "\n".join(lines[: first - 1]).strip()
    head = Chunk(found.title, 1, max(first - 1 + found.body_offset, 1), f"{found.title}\n{metadata(found)}\n{preamble}")
    result = [head]
    for section in parts:
        header = " > ".join((found.title, *section.ancestry, section.heading))
        for start, end in _pieces(lines, section.start, section.end):
            body = "\n".join(lines[start - 1 : end])
            result.append(Chunk(header, start + found.body_offset, end + found.body_offset, f"[{header}]\n{body}"))
    return result


def metadata(found: Document) -> str:
    """Return the frontmatter values a search can match, one a line.

    Field names are left out, and so is `status`, which a query filters on: either would make a word such as
    "status" or "active" match every document.
    """
    return "\n".join(str(value) for key, value in found.meta.items() if key != "status")


def _pieces(lines: list[str], start: int, end: int) -> list[tuple[int, int]]:
    """Split lines start..end into runs of whole paragraphs of at most MAX_CHARACTERS; a longer paragraph stays whole."""
    pieces: list[tuple[int, int]] = []
    piece_start, size = start, 0
    for paragraph_start, paragraph_end in _paragraphs(lines, start, end):
        length = sum(len(line) + 1 for line in lines[paragraph_start - 1 : paragraph_end])
        if size and size + length > MAX_CHARACTERS:
            pieces.append((piece_start, paragraph_start - 1))
            piece_start, size = paragraph_start, 0
        size += length
    pieces.append((piece_start, end))
    return pieces


def _paragraphs(lines: list[str], start: int, end: int) -> list[tuple[int, int]]:
    """Return the line ranges between blank lines, never breaking inside a fenced block."""
    paragraphs: list[tuple[int, int]] = []
    paragraph_start: int | None = None
    fenced = False
    for number in range(start, end + 1):
        line = lines[number - 1] if number <= len(lines) else ""
        if line.lstrip().startswith(FENCES):
            fenced = not fenced
        if not line.strip() and not fenced:
            if paragraph_start is not None:
                paragraphs.append((paragraph_start, number - 1))
                paragraph_start = None
        elif paragraph_start is None:
            paragraph_start = number
    if paragraph_start is not None:
        paragraphs.append((paragraph_start, end))
    return paragraphs
