"""One release version is carried by the package, both skills, and the changelog."""

from __future__ import annotations

import re
from importlib.metadata import version

from tests.paths import CHANGELOG, SKILL_NAMES
from tests.skills import skill_frontmatter

CHANGELOG_ENTRY = re.compile(r"^## (\d+\.\d+\.\d+)$", re.MULTILINE)
DISTRIBUTION = "agent-knowledge-base"


class TestReleaseVersion:
    def test_package_and_skill_versions_equal_the_top_changelog_entry(self) -> None:
        released = CHANGELOG_ENTRY.search(CHANGELOG.read_text()).group(1)
        versions = {name: skill_frontmatter(name)["metadata"]["version"] for name in SKILL_NAMES}
        versions[DISTRIBUTION] = version(DISTRIBUTION)

        assert versions == dict.fromkeys([*SKILL_NAMES, DISTRIBUTION], released)
