"""One release version is carried by the package, both skills, and the changelog."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml

from takdiff import scaffold
from tests.paths import CHANGELOG, REPO_ROOT, SKILL_NAMES, SKILLS_ROOT
from tests.skills import skill_frontmatter

CHANGELOG_ENTRY = re.compile(r"^## (\d+\.\d+\.\d+)$", re.MULTILINE)
DISTRIBUTION = "takdiff"
# The tag a release was started by. `just release-check TAG` sets it.
RELEASE_TAG = "RELEASE_TAG"
RELEASE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"
# The package from PyPI (`==`), with or without an extra, and the skills from the Git tag (`@v`).
INSTALL_TAG = re.compile(rf"{DISTRIBUTION}(?:\[\w+\])?(?:==|@v)(\d+\.\d+\.\d+)")
LINK_TARGET = re.compile(r"\]\(([^)]+)\)")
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
        pinned = {file.relative_to(REPO_ROOT): set(INSTALL_TAG.findall(file.read_text())) for file in INSTALL_GUIDES}

        assert all(tags == {released} for tags in pinned.values()), pinned

    def test_installed_command_reports_the_distribution_version(self, tmp_path: Path) -> None:
        command = Path(sys.executable).with_name(DISTRIBUTION)
        result = subprocess.run([command, "--version"], cwd=tmp_path, text=True, capture_output=True, check=True)

        assert result.stdout == f"{version(DISTRIBUTION)}\n"

    @pytest.mark.skipif(RELEASE_TAG not in os.environ, reason="no release is being checked")
    def test_the_release_tag_names_the_package_version(self) -> None:
        tag, released = os.environ[RELEASE_TAG], version(DISTRIBUTION)

        assert tag == f"v{released}", f"the tag is {tag}, and the package version is {released}"

    @pytest.mark.parametrize(("tag", "passes"), [(f"v{version(DISTRIBUTION)}", True), ("v0.0.0", False)])
    def test_a_release_is_refused_unless_its_tag_names_the_package_version(self, tag: str, passes: bool) -> None:
        checked = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:randomly", "-k", "release_tag_names", __file__],
            env=os.environ | {RELEASE_TAG: tag},
            capture_output=True,
            text=True,
            check=False,
        )

        assert (checked.returncode == 0) == passes, checked.stdout
        assert passes or f"the tag is {tag}, and the package version is {version(DISTRIBUTION)}" in checked.stdout

    def test_only_the_approved_publish_job_can_ask_for_a_token_and_every_step_is_a_recipe(self) -> None:
        jobs = yaml.safe_load(RELEASE_WORKFLOW.read_text())["jobs"]
        commands = [step["run"] for job in jobs.values() for step in job["steps"] if "run" in step]

        assert {name for name, job in jobs.items() if "id-token" in job["permissions"]} == {"publish"}
        assert (jobs["publish"]["needs"], "environment" in jobs["publish"]) == ("build", True)
        assert all(command.startswith("just ") for command in commands), commands

    def test_the_page_pypi_shows_has_only_what_pypi_can_render(self) -> None:
        page = subprocess.run(
            [sys.executable, "-m", "hatch_fancy_pypi_readme"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout
        relative = [target for target in LINK_TARGET.findall(page) if not target.startswith(("https://", "#"))]

        assert (relative, "```mermaid" in page, "[!NOTE]" in page) == ([], False, False)
        readme = (REPO_ROOT / "README.md").read_text()
        assert page.count("![") == readme.count("![") + readme.count("<picture>")
        raw = f"https://raw.githubusercontent.com/{scaffold.SOURCE_REPOSITORY}"
        assert re.search(rf"!\[Takdiff\]\({re.escape(raw)}/v[\d.]+/assets/banners/comic\.jpg\)", page)
        assert re.search(rf"!\[[^\]]+\]\({re.escape(raw)}/v[\d.]+/docs/images/how-it-works\.svg\)", page)
        assert re.search(rf"!\[[^\]]+\]\({re.escape(raw)}/v[\d.]+/docs/images/search\.svg\)", page)
        assert "<picture>" not in page

    def test_the_install_check_installs_from_the_repository_the_package_names(self) -> None:
        script = (REPO_ROOT / "scripts" / "install-check.sh").read_text()

        assert f"repository={scaffold.SOURCE_REPOSITORY}\n" in script
