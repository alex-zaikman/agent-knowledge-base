"""Kit for reading the shipped skills and documents as their consumers do."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from tests.paths import SKILLS_ROOT

FRONTMATTER_DELIMITER = "---"
RELATIVE_LINK = re.compile(r"\[[^\]]*\]\((?!https?://|#|mailto:)([^)#\s]+)(?:#[^)]*)?\)")


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Return a Markdown file's frontmatter and body; no block gives an empty mapping."""
    lines = text.split("\n")
    if lines[0] != FRONTMATTER_DELIMITER:
        return {}, text
    end = lines.index(FRONTMATTER_DELIMITER, 1)
    return yaml.safe_load("\n".join(lines[1:end])), "\n".join(lines[end + 1 :])


def skill_frontmatter(name: str) -> dict[str, Any]:
    """Return the frontmatter of a skill's SKILL.md."""
    return split_frontmatter((SKILLS_ROOT / name / "SKILL.md").read_text())[0]


def relative_links(markdown_file: Path) -> list[str]:
    """Return the targets of the relative Markdown links in a file."""
    return RELATIVE_LINK.findall(markdown_file.read_text())


def sections(markdown: str) -> list[str]:
    """Return a Markdown text's level-two headings, in order."""
    return [line.removeprefix("## ") for line in markdown.splitlines() if line.startswith("## ")]
