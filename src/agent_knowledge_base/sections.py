"""Split a Markdown body into its H1 and H2 sections. Fence rules are the CommonMark parser's."""

from __future__ import annotations

import re
from dataclasses import dataclass

from markdown_it import MarkdownIt

SECTION_TAGS = ("h1", "h2")
NOT_IN_ANCHOR = re.compile(r"[^\w\- ]")


@dataclass(frozen=True)
class Section:
    """One section: its heading, the headings above it, its lines (1-based, inclusive), and its anchor."""

    level: int
    heading: str
    ancestry: tuple[str, ...]
    start: int
    end: int
    anchor: str


def split(body: str) -> list[Section]:
    tokens = MarkdownIt("commonmark").parse(body)
    headings = [
        (token.tag, tokens[index + 1].content, token.map[0])
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.tag in SECTION_TAGS and token.level == 0
    ]
    last_line = len(body.splitlines())
    sections = []
    parent: str | None = None
    used: dict[str, int] = {}
    for position, (tag, heading, first) in enumerate(headings):
        following = headings[position + 1][2] if position + 1 < len(headings) else last_line
        if tag == "h1":
            parent = heading
        ancestry = (parent,) if tag == "h2" and parent else ()
        sections.append(
            Section(
                level=int(tag[1]),
                heading=heading,
                ancestry=ancestry,
                start=first + 1,
                end=following,
                anchor=_anchor(heading, used),
            )
        )
    return sections


def _anchor(heading: str, used: dict[str, int]) -> str:
    """Return the fragment GitHub gives a heading; a repeated heading gets a numeric suffix."""
    anchor = NOT_IN_ANCHOR.sub("", heading.strip().lower()).replace(" ", "-")
    seen = used.get(anchor, 0)
    used[anchor] = seen + 1
    return anchor if seen == 0 else f"{anchor}-{seen}"
