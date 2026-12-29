"""Identify an approved text by its hash, so the file that is published is the text that was approved."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agent_knowledge_base import document
from agent_knowledge_base.errors import ApprovedTextError


@dataclass(frozen=True)
class ApprovedText:
    """A text in a file, and the hash that identifies it."""

    file: Path
    approved_hash: str


def from_file(file: Path) -> ApprovedText:
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise ApprovedTextError(f"Could not read {file}: {error.strerror}") from error
    if not text.strip():
        raise ApprovedTextError(f"{file} is empty")
    return ApprovedText(file=file, approved_hash=document.approved_hash(text))
