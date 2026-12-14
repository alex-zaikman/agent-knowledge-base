"""A command stops with a correction when the connection or the configuration is unusable."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_knowledge_base import config
from agent_knowledge_base.errors import ConfigurationError
from agent_knowledge_base.resources import starter_files
from tests.kit import CACHE_HOME, CACHE_NAME, CONFIGURATION_FILE, CONNECTION_FILE, Workspace, connection
from tests.paths import CONFIG_CASES_ROOT
from tests.plans import APPROVED_PLAN, PLAN_FILE, SOURCE

EXPECTED_FIELDS: dict[str, str | None] = json.loads((CONFIG_CASES_ROOT / "expected.json").read_text())
INVALID_CASES = sorted(case for case, field in EXPECTED_FIELDS.items() if field is not None)
VALID_CASES = sorted(case for case, field in EXPECTED_FIELDS.items() if field is None)
SEARCH = ("search", "--term", "retry")


def case_text(case: str) -> str:
    return (CONFIG_CASES_ROOT / case / "config.yaml").read_text()


def starter_has(path: str) -> bool:
    return path.removeprefix(f"{config.KNOWLEDGE_DIRECTORY}/") in starter_files()


class TestConfigurationRules:
    @pytest.mark.parametrize("case", INVALID_CASES)
    def test_a_broken_rule_names_its_field_and_a_correction(self, case: str) -> None:
        with pytest.raises(ConfigurationError) as stopped:
            config.parse(case_text(case), starter_has)

        assert stopped.value.field == EXPECTED_FIELDS[case]
        assert str(stopped.value).startswith(f"Configuration error: {EXPECTED_FIELDS[case]}: ")
        assert "Suggested correction: " in str(stopped.value)

    @pytest.mark.parametrize("case", VALID_CASES)
    def test_a_valid_configuration_loads(self, case: str) -> None:
        assert config.parse(case_text(case), starter_has).documents

    def test_absent_keys_take_the_documented_defaults(self) -> None:
        loaded = config.parse("version: 1\n", starter_has)

        assert (
            {name: entry.directory for name, entry in loaded.documents.items()},
            loaded.statuses,
            loaded.default_status,
            loaded.strategy,
            loaded.scope,
            loaded.include_related,
            loaded.max_results,
        ) == ({"plan": "plans", "doc": "docs"}, ("active", "superseded", "deprecated"), "active", "pull_request", "project", True, 10)

    def test_unknown_keys_are_reported_and_ignored(self) -> None:
        loaded = config.parse(case_text("valid-with-unknown-keys"), starter_has)

        assert loaded.unknown_keys


class TestStops:
    @pytest.mark.parametrize("case", ["version-unsupported", "strategy-unknown", "template-file-missing"])
    def test_an_invalid_configuration_stops_search_and_publication(
        self, workspace: Workspace, plan: Path, case: str
    ) -> None:
        workspace.commit(workspace.knowledge_remote, {CONFIGURATION_FILE: case_text(case)}, "Break the configuration")
        before = workspace.remote_state()

        searched = workspace.run(*SEARCH)
        published = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        expected = f"Configuration error: {EXPECTED_FIELDS[case]}: "
        assert (searched.returncode, searched.stdout) == (1, "")
        assert expected in searched.stderr and expected in published["Reason"]
        assert (published["Publication"], workspace.remote_state()) == ("not published", before)

    def test_an_unsupported_version_names_the_supported_ones(self, workspace: Workspace) -> None:
        workspace.commit(
            workspace.knowledge_remote, {CONFIGURATION_FILE: case_text("version-unsupported")}, "Use a newer schema"
        )

        assert "this release supports schema version 1" in workspace.run(*SEARCH).stderr

    def test_without_a_connection_file_nothing_is_cloned_or_written(self, workspace: Workspace, plan: Path) -> None:
        (workspace.coding / CONNECTION_FILE).unlink()
        before = workspace.remote_state()

        searched = workspace.run(*SEARCH)
        published = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (searched.returncode, "agent-knowledge-base init" in searched.stderr) == (1, True)
        assert (published["Publication"], workspace.remote_state()) == ("not published", before)
        assert not (workspace.root / CACHE_HOME / CACHE_NAME).exists()

    def test_an_unreadable_knowledge_repository_is_reported_with_git_s_reason(self, workspace: Workspace) -> None:
        (workspace.coding / CONNECTION_FILE).write_text(connection("acme/private-knowledge"))

        searched = workspace.run(*SEARCH)

        assert (searched.returncode, searched.stdout) == (1, "")
        assert "acme/private-knowledge" in searched.stderr and "credentials" in searched.stderr

    def test_a_fetch_failure_never_answers_from_the_stale_clone(self, workspace: Workspace) -> None:
        assert workspace.run(*SEARCH).returncode == 0
        workspace.knowledge_remote.rename(workspace.knowledge_remote.with_name("moved.git"))

        searched = workspace.run(*SEARCH)

        assert (searched.returncode, searched.stdout) == (1, "")

    def test_a_named_ref_is_the_branch_that_is_read(self, workspace: Workspace) -> None:
        workspace.git(workspace.knowledge_remote, "branch", "release", "main")
        release = workspace.commit(workspace.knowledge_remote, {"plans/only-here.md": "# Retry on release\n"}, "Release", "release")
        (workspace.coding / CONNECTION_FILE).write_text(connection("acme/knowledge") + "ref: release\n")

        result = workspace.search("--term", "release")

        assert (result["revision"], [found["path"] for found in result["documents"]]) == (release, ["plans/only-here.md"])

    def test_publish_guidance_prints_the_template_and_instructions_from_the_base_commit(
        self, workspace: Workspace
    ) -> None:
        printed = workspace.run("publish", "--guidance", "--type", "plan")

        starter = starter_files()
        assert printed.returncode == 0
        assert starter["templates/plan.md"] in printed.stdout and starter["instructions/publish.md"] in printed.stdout
        assert list(workspace.refs(workspace.knowledge_remote)) == ["refs/heads/main"]
