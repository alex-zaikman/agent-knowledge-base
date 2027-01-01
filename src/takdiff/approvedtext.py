"""Identify an approved text by its hash, so the file that is published is the text that was approved."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from takdiff import document, sections
from takdiff.errors import ApprovedTextError
from takdiff.resources import PROGRAM

TEMP_PREFIX = f"{PROGRAM}-"
TEMP_NAME = "text.md"


def new_input() -> Path:
    """Reserve a private directory so a host can write the confirmed text once."""
    return Path(tempfile.mkdtemp(prefix=TEMP_PREFIX)) / TEMP_NAME


def reserved(file: Path) -> bool:
    parent = file.parent
    return (
        file.name == TEMP_NAME
        and parent.name.startswith(TEMP_PREFIX)
        and parent.parent.resolve() == Path(tempfile.gettempdir()).resolve()
    )


def consume(file: Path) -> str:
    """Remove only the single-use input before publication can have side effects."""
    if not reserved(file) or file.parent.is_symlink() or file.is_symlink():
        raise ApprovedTextError("Use --temporary only with the path printed by approved-text new")
    try:
        return file.read_text(encoding="utf-8")
    finally:
        file.unlink(missing_ok=True)
        file.parent.rmdir()


@dataclass(frozen=True)
class ApprovedText:
    """A text in a file, and the hash that identifies it."""

    file: Path
    approved_hash: str


def constraints(text: str) -> str:
    """Copy the approved section directly, retaining nested headings and Markdown."""
    matches = [s for s in sections.split(text) if s.level == 2 and s.heading == "Constraints"]
    if len(matches) != 1:
        raise ApprovedTextError("Expected exactly one ## Constraints section")
    section = matches[0]
    lines = text.splitlines(keepends=True)
    if lines[section.start - 1].strip() != "## Constraints":
        raise ApprovedTextError("Use a literal ## Constraints heading")
    body = "".join(lines[section.start : section.end])
    if not body.strip():
        raise ApprovedTextError("The ## Constraints section is empty")
    return document.canonical(body)


def read_input(file: Path, *, temporary: bool = False) -> str:
    try:
        return consume(file) if temporary else file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ApprovedTextError(f"Could not read {file}: {error}") from error


def from_file(file: Path) -> ApprovedText:
    text = read_input(file)
    if not text.strip():
        raise ApprovedTextError(f"{file} is empty")
    return ApprovedText(file=file, approved_hash=document.approved_hash(text))
