"""Each shipped skill is a valid Agent Skill that any specification host can load."""

from __future__ import annotations

import os
import re

import pytest

from tests.paths import SKILL_NAMES, SKILLS_ROOT
from tests.skills import relative_links, skill_frontmatter

SPECIFICATION_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
MAX_SKILL_LINES = 500
MAX_LINK_DEPTH = 2


@pytest.mark.parametrize("skill", SKILL_NAMES)
class TestSkillFormat:
    def test_name_is_the_directory_name_in_the_specification_pattern(self, skill: str) -> None:
        name = skill_frontmatter(skill)["name"]

        assert name == skill
        assert NAME_PATTERN.fullmatch(name) and len(name) <= MAX_NAME_LENGTH

    def test_description_fits_the_specification_limit(self, skill: str) -> None:
        assert 0 < len(skill_frontmatter(skill)["description"]) <= MAX_DESCRIPTION_LENGTH

    def test_frontmatter_uses_only_specification_keys(self, skill: str) -> None:
        assert set(skill_frontmatter(skill)) - SPECIFICATION_KEYS == set()

    def test_skill_file_stays_under_the_line_limit(self, skill: str) -> None:
        lines = (SKILLS_ROOT / skill / "SKILL.md").read_text().splitlines()

        assert len(lines) < MAX_SKILL_LINES

    def test_every_relative_link_stays_in_the_skill_and_resolves(self, skill: str) -> None:
        root = SKILLS_ROOT / skill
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
