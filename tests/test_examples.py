"""A team's own script reaches the same publication and search result as the shipped route."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from tests.conftest import PLANNING_FILE
from tests.kit import CODING_REPOSITORY, COMMAND, Workspace, answer
from tests.paths import REPO_ROOT
from tests.plans import ISSUE

SCRIPT = REPO_ROOT / "examples" / "automation" / "publish-merged-plan.sh"
OUTPUT = "approved-plan.md"
SAME_PUBLICATION = ("id", "path", "branch", "approved_hash")


def run_script(workspace: Workspace, number: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), CODING_REPOSITORY, str(number), PLANNING_FILE, ISSUE],
        cwd=workspace.coding,
        env=workspace.env,
        capture_output=True,
        text=True,
        check=False,
    )


def shipped_route(workspace: Workspace, number: int) -> dict[str, Any]:
    """Publish as the shipped skill does: run the `Publish with:` command `approved-text` prints, as JSON."""
    fetched = workspace.run("approved-text", "pull", CODING_REPOSITORY, str(number), PLANNING_FILE, "--output", OUTPUT)
    printed = dict(line.split(": ", 1) for line in fetched.stdout.splitlines())
    command = printed["Publish with"].replace("--type TYPE", "--type plan").split(" ")
    assert command[0] == COMMAND
    published = workspace.run(*command[1:], "--issue", ISSUE, "--json")
    assert published.returncode == 0, published.stdout
    return json.loads(published.stdout)


def same(publication: dict[str, Any]) -> dict[str, Any]:
    return {key: publication[key] for key in SAME_PUBLICATION}


class TestPublishMergedPlan:
    def test_the_script_publishes_what_the_shipped_route_publishes_and_neither_repeats_the_other(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        workspace.merge(CODING_REPOSITORY, planning_pull_request)

        ran = run_script(workspace, planning_pull_request)
        assert ran.returncode == 0, ran.stderr
        script = json.loads(ran.stdout)
        after_script = workspace.remote_state()
        shipped = shipped_route(workspace, planning_pull_request)

        assert same(shipped) == same(script["publication"])
        assert workspace.remote_state() == after_script
        assert answer(script["search"]) == answer(
            workspace.search("--term", script["publication"]["id"], "--type", "plan", "--all-projects")
        )
        found = next(entry for entry in script["search"]["documents"] if entry["id"] == script["publication"]["id"])
        assert (found["labels"][0], found["branch"]) == ("pending review", script["publication"]["branch"])

    def test_the_shipped_route_first_and_the_script_second_also_gives_one_publication(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        workspace.merge(CODING_REPOSITORY, planning_pull_request)

        shipped = shipped_route(workspace, planning_pull_request)
        after_shipped = workspace.remote_state()
        ran = run_script(workspace, planning_pull_request)

        assert ran.returncode == 0, ran.stderr
        assert same(json.loads(ran.stdout)["publication"]) == same(shipped)
        assert workspace.remote_state() == after_shipped

    def test_a_pull_request_that_is_not_merged_stops_the_script_and_publishes_nothing(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        before = workspace.remote_state()

        ran = run_script(workspace, planning_pull_request)

        assert (ran.returncode, ran.stdout) == (1, "")
        assert "not merged" in ran.stderr
        assert workspace.remote_state() == before
