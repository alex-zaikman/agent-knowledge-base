"""Each shipped skill, and the example skill, is a valid Agent Skill that any specification host can load."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest

from tests.paths import REPO_ROOT, SKILL_NAMES, SKILLS_ROOT
from tests.skills import relative_links, split_frontmatter

SPECIFICATION_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
MAX_SKILL_LINES = 500
MAX_LINK_DEPTH = 2
SKILL_DIRECTORIES = [
    *(SKILLS_ROOT / name for name in SKILL_NAMES),
    REPO_ROOT / "examples" / "custom-skill" / "publish-merged-plan",
]


def frontmatter(skill: Path) -> dict[str, Any]:
    return split_frontmatter((skill / "SKILL.md").read_text())[0]


@pytest.mark.parametrize("skill", SKILL_DIRECTORIES, ids=lambda skill: skill.name)
class TestSkillFormat:
    def test_name_is_the_directory_name_in_the_specification_pattern(self, skill: Path) -> None:
        name = frontmatter(skill)["name"]

        assert name == skill.name
        assert NAME_PATTERN.fullmatch(name) and len(name) <= MAX_NAME_LENGTH

    def test_description_fits_the_specification_limit(self, skill: Path) -> None:
        assert 0 < len(frontmatter(skill)["description"]) <= MAX_DESCRIPTION_LENGTH

    def test_frontmatter_uses_only_specification_keys(self, skill: Path) -> None:
        assert set(frontmatter(skill)) - SPECIFICATION_KEYS == set()

    def test_skill_file_stays_under_the_line_limit(self, skill: Path) -> None:
        lines = (skill / "SKILL.md").read_text().splitlines()

        assert len(lines) < MAX_SKILL_LINES

    def test_every_relative_link_stays_in_the_skill_and_resolves(self, skill: Path) -> None:
        root = skill
        broken = []
        for directory, _, files in os.walk(root, followlinks=True):
            for markdown_file in (root / directory / f for f in files if f.endswith(".md")):
                for link in relative_links(markdown_file):
                    target = os.path.normpath(markdown_file.parent / link)
                    inside = os.path.relpath(target, root)
                    reachable = (
                        not inside.startswith("..")
                        and len(inside.split(os.sep)) <= MAX_LINK_DEPTH
                        and os.path.exists(target)
                    )
                    if not reachable:
                        broken.append(f"{markdown_file.relative_to(root)} -> {link}")

        assert broken == []
