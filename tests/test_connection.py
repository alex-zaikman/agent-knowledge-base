"""A command stops with a correction when the connection or the configuration is unusable."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from takdiff import config
from takdiff.errors import ConfigurationError
from takdiff.resources import starter_files
from tests.decisions import APPROVED_DECISION, SOURCE
from tests.kit import (
    CACHE_HOME,
    CACHE_NAME,
    CODING_REPOSITORY,
    CONFIGURATION_FILE,
    CONNECTION_FILE,
    KNOWLEDGE_REPOSITORY,
    PROJECT,
    REF_BRANCH,
    Workspace,
    connection,
)
from tests.paths import CONFIG_CASES_ROOT
from tests.peer import HOST

EXPECTED_FIELDS: dict[str, str | None] = json.loads((CONFIG_CASES_ROOT / "expected.json").read_text())
INVALID_CASES = sorted(case for case, field in EXPECTED_FIELDS.items() if field is not None)
VALID_CASES = sorted(case for case, field in EXPECTED_FIELDS.items() if field is None)
SEARCH = ("search", "--term", "retry")
# Stand for the paths only a workspace knows.
CHECKOUT_PATH, GIT_DIRECTORY, ORIGIN_PATH, KNOWLEDGE_PATH = "<checkout>", "<checkout>/.git", "<origin>", "<knowledge>"


def case_text(case: str) -> str:
    return (CONFIG_CASES_ROOT / case / "config.yaml").read_text()


def named_in(workspace: Workspace, named: str) -> str:
    """Return how a connection names a repository, with a stand-in replaced by the workspace's path."""
    paths = {
        CHECKOUT_PATH: workspace.coding,
        GIT_DIRECTORY: workspace.coding / ".git",
        ORIGIN_PATH: workspace.coding_remote,
        KNOWLEDGE_PATH: workspace.knowledge_remote,
    }
    return str(paths[named]) if named in paths else named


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
            loaded.lifecycle.statuses,
            loaded.lifecycle.default_status,
            loaded.publish.strategy,
            loaded.search.model_dump(),
        ) == (
            {"decision": "decisions"},
            ["active", "superseded", "deprecated"],
            "active",
            "pull_request",
            {"scope": "project", "include_related": True, "max_results": 10},
        )

    def test_unknown_keys_are_reported_and_ignored(self) -> None:
        loaded = config.parse(case_text("valid-with-unknown-keys"), starter_has)

        assert loaded.unknown_keys


class TestStops:
    @pytest.mark.parametrize("case", ["version-unsupported", "strategy-unknown", "template-file-missing"])
    def test_an_invalid_configuration_stops_search_and_publication(
        self, workspace: Workspace, approved_file: Path, case: str
    ) -> None:
        workspace.commit(workspace.knowledge_remote, {CONFIGURATION_FILE: case_text(case)}, "Break the configuration")
        before = workspace.remote_state()

        searched = workspace.run(*SEARCH)
        published = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        expected = f"Configuration error: {EXPECTED_FIELDS[case]}: "
        assert (searched.returncode, searched.stdout) == (1, "")
        assert expected in searched.stderr and expected in published["Reason"]
        assert (published["Publication"], workspace.remote_state()) == ("not published", before)

    def test_an_unsupported_version_names_the_supported_ones(self, workspace: Workspace) -> None:
        workspace.commit(
            workspace.knowledge_remote, {CONFIGURATION_FILE: case_text("version-unsupported")}, "Use a newer schema"
        )

        assert "this release supports schema version 1" in workspace.run(*SEARCH).stderr

    def test_without_a_connection_file_nothing_is_cloned_or_written(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        (workspace.coding / CONNECTION_FILE).unlink()
        before = workspace.remote_state()

        searched = workspace.run(*SEARCH)
        published = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (searched.returncode, "takdiff init" in searched.stderr) == (1, True)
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
        release = workspace.commit(
            workspace.knowledge_remote, {"decisions/only-here.md": "# Retry on release\n"}, "Release", "release"
        )
        (workspace.coding / CONNECTION_FILE).write_text(connection("acme/knowledge") + "ref: release\n")

        result = workspace.search("--term", "release")

        assert (result["revision"], [found["path"] for found in result["documents"]]) == (
            release,
            ["decisions/only-here.md"],
        )

    def test_publish_guidance_prints_the_template_and_instructions_from_the_base_commit(
        self, workspace: Workspace
    ) -> None:
        printed = workspace.run("publish", "--guidance", "--type", "decision")

        starter = starter_files()
        assert printed.returncode == 0
        assert (
            starter["templates/decision.md"] in printed.stdout and starter["instructions/publish.md"] in printed.stdout
        )
        assert list(workspace.refs(workspace.knowledge_remote)) == ["refs/heads/main"]

    @pytest.mark.parametrize(
        "command",
        [SEARCH, ("list",), ("show", "decisions/any.md"), ("publish", "--guidance", "--type", "decision"), ("config",)],
        ids=lambda command: command[0],
    )
    def test_a_connection_that_names_the_coding_repository_itself_is_refused_with_the_reason(
        self, workspace: Workspace, command: tuple[str, ...]
    ) -> None:
        (workspace.coding / CONNECTION_FILE).write_text(connection("."))
        before = workspace.remote_state(CODING_REPOSITORY)

        stopped = workspace.run(*command)

        assert (stopped.returncode, stopped.stdout) == (1, "")
        assert "a knowledge repository is a repository of its own" in stopped.stderr
        assert "owner/name" in stopped.stderr
        assert workspace.remote_state(CODING_REPOSITORY) == before
        assert not (workspace.root / CACHE_HOME / CACHE_NAME).exists()

    @pytest.mark.parametrize(
        "named",
        [
            CODING_REPOSITORY,
            CODING_REPOSITORY.upper(),
            f"https://{HOST}/{CODING_REPOSITORY}.git",
            f"git@{HOST}:{CODING_REPOSITORY}",
            f"HTTPS://{HOST}/{CODING_REPOSITORY}",
            CHECKOUT_PATH,
            GIT_DIRECTORY,
            ORIGIN_PATH,
        ],
        ids=[
            "owner/name",
            "another letter case",
            "an HTTPS URL",
            "an SSH URL",
            "a scheme in capitals",
            "the checkout's path",
            "the checkout's Git directory",
            "origin's path",
        ],
    )
    def test_the_coding_repository_named_in_any_form_is_refused_and_nothing_is_published_into_it(
        self, workspace: Workspace, approved_file: Path, named: str
    ) -> None:
        if named == ORIGIN_PATH:
            workspace.git(workspace.coding, "remote", "set-url", "origin", str(workspace.coding_remote))
        named = named_in(workspace, named)
        (workspace.coding / CONNECTION_FILE).write_text(connection(named))
        before = workspace.remote_state(CODING_REPOSITORY)

        listed = workspace.run("list")
        published = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (listed.returncode, listed.stdout) == (1, "")
        assert f"`repository: {named}` names this repository itself" in listed.stderr
        assert published["Publication"] == "not published"
        assert workspace.remote_state(CODING_REPOSITORY) == before

    def test_a_linked_worktree_refuses_the_main_checkout_of_its_own_repository(self, workspace: Workspace) -> None:
        worktree = workspace.root / "scratch" / "worktree"
        workspace.git(workspace.coding, "worktree", "add", "--quiet", "--detach", str(worktree))
        (worktree / CONNECTION_FILE).write_text(connection(str(workspace.coding)))

        listed = workspace.run("-C", str(worktree), "list")

        assert (listed.returncode, listed.stdout) == (1, "")
        assert "names this repository itself" in listed.stderr

    @pytest.mark.parametrize(
        "named", [f"https://{HOST}/{KNOWLEDGE_REPOSITORY}.git", KNOWLEDGE_PATH], ids=["a URL", "a path"]
    )
    def test_another_repository_named_by_url_or_by_path_is_accepted(self, workspace: Workspace, named: str) -> None:
        (workspace.coding / CONNECTION_FILE).write_text(connection(named_in(workspace, named)))

        assert workspace.run_json("list")["documents"]


class TestEnvironment:
    """An operator sets the connection and search preferences per run; the team's rules stay in the repository."""

    def test_a_run_connects_from_environment_variables_alone(self, workspace: Workspace) -> None:
        (workspace.coding / CONNECTION_FILE).unlink()
        workspace.env.update({"TAKDIFF_REPOSITORY": KNOWLEDGE_REPOSITORY, "TAKDIFF_PROJECT": PROJECT})

        assert workspace.search("--term", "retry")["documents"]

    def test_a_search_preference_from_the_environment_overrides_the_repository_s(self, workspace: Workspace) -> None:
        everything = len(workspace.search("--term", "retry")["documents"])
        workspace.env.update({"TAKDIFF_SEARCH_MAX_RESULTS": "1", "TAKDIFF_SEARCH_INCLUDE_RELATED": "false"})

        assert (everything > 1, len(workspace.search("--term", "retry")["documents"])) == (True, 1)

    def test_the_cache_goes_where_the_variable_says(self, workspace: Workspace) -> None:
        cache = workspace.root / "elsewhere"
        workspace.env.update({"TAKDIFF_CACHE_DIR": str(cache)})

        workspace.search("--term", "retry")

        assert (any(cache.iterdir()), (workspace.root / CACHE_HOME / CACHE_NAME).exists()) == (True, False)

    def test_a_wrong_value_stops_and_names_the_variable(self, workspace: Workspace) -> None:
        workspace.env.update({"TAKDIFF_SEARCH_MAX_RESULTS": "many"})

        searched = workspace.run(*SEARCH)

        assert (searched.returncode, searched.stdout) == (1, "")
        assert searched.stderr.startswith("TAKDIFF_SEARCH_MAX_RESULTS: ")

    def test_no_variable_changes_how_a_publication_is_reviewed(self, workspace: Workspace, approved_file: Path) -> None:
        workspace.env.update({"TAKDIFF_PUBLISH_STRATEGY": "direct_commit", "TAKDIFF_STRATEGY": "direct_commit"})
        ref_before = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"]

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert result["Publication"] == "pending review"
        assert workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"] == ref_before

    def test_config_shows_each_setting_and_where_it_comes_from(self, workspace: Workspace) -> None:
        workspace.env.update({"TAKDIFF_PROJECT": "elsewhere", "TAKDIFF_SEARCH_MAX_RESULTS": "3"})

        shown = workspace.run("config").stdout

        assert f"repository: {KNOWLEDGE_REPOSITORY}  ({CONNECTION_FILE})" in shown
        assert "project: elsewhere  (TAKDIFF_PROJECT)" in shown
        assert "max_results: 3" in shown and "search.max_results is set by TAKDIFF_SEARCH_MAX_RESULTS" in shown
