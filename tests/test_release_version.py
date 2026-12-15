"""One release version is carried by the package, both skills, and the changelog."""

from __future__ import annotations

import re
from importlib.metadata import version

from agent_knowledge_base import scaffold
from tests.paths import CHANGELOG, REPO_ROOT, SKILL_NAMES, SKILLS_ROOT
from tests.skills import skill_frontmatter

CHANGELOG_ENTRY = re.compile(r"^## (\d+\.\d+\.\d+)$", re.MULTILINE)
DISTRIBUTION = "agent-knowledge-base"
INSTALL_TAG = re.compile(r"agent-knowledge-base@v(\d+\.\d+\.\d+)")
INSTALL_GUIDES = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "docs" / "setup.md",
    REPO_ROOT / "docs" / "mcp.md",
    *(SKILLS_ROOT / name / "SKILL.md" for name in SKILL_NAMES),
]


class TestReleaseVersion:
    def test_package_and_skill_versions_equal_the_top_changelog_entry(self) -> None:
        released = CHANGELOG_ENTRY.search(CHANGELOG.read_text()).group(1)
        versions = {name: skill_frontmatter(name)["metadata"]["version"] for name in SKILL_NAMES}
        versions[DISTRIBUTION] = version(DISTRIBUTION)

        assert versions == dict.fromkeys([*SKILL_NAMES, DISTRIBUTION], released)

    def test_every_install_command_people_are_given_pins_the_release(self) -> None:
        released = CHANGELOG_ENTRY.search(CHANGELOG.read_text()).group(1)
        pinned = {file.name: set(INSTALL_TAG.findall(file.read_text())) for file in INSTALL_GUIDES}

        assert all(tags == {released} for tags in pinned.values()), pinned

    def test_the_install_check_installs_from_the_repository_the_package_names(self) -> None:
        script = (REPO_ROOT / "scripts" / "install-check.sh").read_text()

        assert f"repository={scaffold.SOURCE_REPOSITORY}\n" in script
