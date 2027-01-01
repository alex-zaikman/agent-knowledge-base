"""`init` creates what is missing, keeps every existing file byte for byte, and commits nothing."""

from __future__ import annotations

import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml

from takdiff.resources import DISTRIBUTION, starter_files, workflow_instructions
from tests.kit import CONFIGURATION_FILE, CONNECTION_FILE, DOC_TYPE, PACKAGE, PLAN_TYPE, Workspace
from tests.paths import REPO_ROOT, SAMPLE_COLLECTION, SKILL_NAMES, STARTER_ROOT

WORKFLOW_HEADING = "## Knowledge base"
INDEX_WORKFLOW = ".github/workflows/knowledge.yml"
REUSABLE_WORKFLOW = "alex-zaikman/takdiff/.github/workflows/knowledge-index.yml"
CUSTOMER_TEMPLATE = "# <Title>\n\n## Problem\n\n## Decision\n"
SAMPLE_DECISIONS = list((SAMPLE_COLLECTION / "decisions").glob("*.md"))
STARTER_DOCUMENTS = yaml.safe_load((STARTER_ROOT / "config.yaml").read_text())["documents"]
DECISION_TEMPLATE = ".knowledge/templates/decision.md"
MOMENTS = (
    "Before planning a change that alters behavior others rely on",
    "When the developer approves a plan as final",
    "Before implementing an approved plan",
    "During pull request review, when a design choice is disputed",
)


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """An empty Git repository."""
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    return tmp_path


def init(directory: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", PACKAGE, "-C", str(directory), "init", *arguments],
        capture_output=True,
        text=True,
        check=False,
    )


def tree(directory: Path) -> dict[str, bytes]:
    """Return every file outside `.git` with its content."""
    return {
        str(file.relative_to(directory)): file.read_bytes()
        for file in sorted(directory.rglob("*"))
        if file.is_file() and ".git" not in file.relative_to(directory).parts
    }


class TestKnowledgeRepository:
    def test_an_empty_repository_gets_the_starter_files_and_the_document_directories(self, repository: Path) -> None:
        done = init(repository)

        created = tree(repository)
        assert done.returncode == 0, done.stderr
        assert {path: content.decode() for path, content in created.items() if path.startswith(".knowledge/")} == {
            f".knowledge/{name}": content for name, content in starter_files().items()
        }
        assert {path.split("/")[0] for path in created} == {".knowledge", ".github", "decisions"}
        assert all(f"created: .knowledge/{name}" in done.stdout for name in starter_files())

    @pytest.mark.parametrize(
        ("flags", "added"),
        [
            ((), {}),
            (("--with-plans",), PLAN_TYPE),
            (("--with-docs",), DOC_TYPE),
            (("--with-plans", "--with-docs"), PLAN_TYPE | DOC_TYPE),
        ],
        ids=["decisions alone", "with plans", "with docs", "with both"],
    )
    def test_the_configuration_defines_decisions_and_the_types_the_flags_turn_on(
        self, repository: Path, flags: tuple[str, ...], added: dict[str, dict[str, object]]
    ) -> None:
        done = init(repository, *flags)
        before = tree(repository)

        again = init(repository, *flags)

        written = yaml.safe_load((repository / CONFIGURATION_FILE).read_text())
        directories = {rules["directory"] for rules in (STARTER_DOCUMENTS | added).values()}
        assert (done.returncode, list(STARTER_DOCUMENTS)) == (0, ["decision"]), done.stderr
        assert written["documents"] == STARTER_DOCUMENTS | added
        assert {path.split("/")[0] for path in before} == {".knowledge", ".github", *directories}
        assert (again.returncode, tree(repository)) == (0, before)

    def test_a_flag_never_changes_a_configuration_that_is_already_there(self, repository: Path) -> None:
        init(repository)
        before = tree(repository)

        done = init(repository, "--with-plans")

        assert (done.returncode, tree(repository)) == (0, before)
        assert "Not turned on: `plan`" in done.stdout and "by hand" in done.stdout

    def test_the_index_workflow_calls_the_reusable_one_of_the_installed_release(self, repository: Path) -> None:
        done = init(repository)

        workflow = yaml.safe_load((repository / INDEX_WORKFLOW).read_text())
        assert f"created: {INDEX_WORKFLOW}" in done.stdout
        check = workflow["jobs"]["approvals"]
        assert check["permissions"] == {"contents": "read"}
        assert check["steps"][-1]["env"]["BASE"] == "${{ github.event.pull_request.base.sha }}"
        assert check["steps"][-1]["run"] == (
            f'uvx --no-config --from "takdiff=={version(DISTRIBUTION)}" takdiff verify-approvals --base "$BASE"'
        )
        assert workflow["jobs"]["index"]["uses"] == f"{REUSABLE_WORKFLOW}@v{version(DISTRIBUTION)}"
        assert workflow["jobs"]["index"]["permissions"] == {"contents": "read", "actions": "write"}
        assert (REPO_ROOT / ".github/workflows/knowledge-index.yml").is_file()

    def test_an_index_workflow_the_customer_changed_is_kept_and_reported(self, repository: Path) -> None:
        init(repository)
        pinned = (repository / INDEX_WORKFLOW).read_text().replace("branches: [main]", "branches: [trunk]")
        (repository / INDEX_WORKFLOW).write_text(pinned)

        done = init(repository)

        assert (repository / INDEX_WORKFLOW).read_text() == pinned
        assert f"kept, differs from the starter: {INDEX_WORKFLOW}" in done.stdout

    def test_a_second_run_changes_nothing_and_names_the_files_that_differ(self, repository: Path) -> None:
        shutil.copytree(SAMPLE_COLLECTION, repository, dirs_exist_ok=True)
        (repository / DECISION_TEMPLATE).write_text(CUSTOMER_TEMPLATE)
        (repository / ".knowledge/instructions/search.md").unlink()
        init(repository)
        before = tree(repository)

        done = init(repository)

        assert (done.returncode, tree(repository)) == (0, before)
        assert before[DECISION_TEMPLATE].decode() == CUSTOMER_TEMPLATE
        assert before[".knowledge/instructions/search.md"].decode() == starter_files()["instructions/search.md"]
        assert f"kept, differs from the starter: {DECISION_TEMPLATE}" in done.stdout
        assert "kept: .knowledge/instructions/publish.md" in done.stdout

    def test_existing_documents_without_a_status_or_an_approval_record_are_counted(self, repository: Path) -> None:
        shutil.copytree(SAMPLE_COLLECTION, repository, dirs_exist_ok=True)
        without_status = sum("\nstatus:" not in path.read_text() for path in SAMPLE_DECISIONS)
        without_approval = sum("\napproved_hash:" not in path.read_text() for path in SAMPLE_DECISIONS)

        done = init(repository)

        assert f"Documents: {len(SAMPLE_DECISIONS)}\n" in done.stdout
        assert f"Without an explicit status: {without_status}\n" in done.stdout
        assert f"Without an approval record: {without_approval}\n" in done.stdout

    def test_an_invalid_existing_configuration_is_a_conflict_and_is_left_untouched(self, repository: Path) -> None:
        (repository / ".knowledge").mkdir()
        (repository / CONFIGURATION_FILE).write_text("version: 7\n")

        done = init(repository)

        assert done.returncode == 1
        assert "Configuration error: version: 7 is not supported" in done.stderr
        assert (repository / CONFIGURATION_FILE).read_text() == "version: 7\n"
        assert (repository / DECISION_TEMPLATE).is_file()


class TestCodingRepository:
    def test_connecting_writes_the_connection_file_and_the_workflow_instructions(self, repository: Path) -> None:
        done = init(repository, "--repository", "acme/knowledge", "--project", "agent-mesh")

        assert done.returncode == 0, done.stderr
        assert tree(repository) == {
            CONNECTION_FILE: b"repository: acme/knowledge\nproject: agent-mesh\n",
            "AGENTS.md": workflow_instructions().encode(),
        }
        assert all(moment in workflow_instructions() for moment in MOMENTS)
        assert (
            "not installed" in done.stdout
            and f"add alex-zaikman/takdiff@v{version(DISTRIBUTION)} --skill knowledge-publish" in done.stdout
            and "npx skills@" in done.stdout
            and "--skill knowledge-search" in done.stdout
        )

    def test_the_coding_repository_itself_is_refused_as_its_knowledge_repository(self, repository: Path) -> None:
        done = init(repository, "--repository", ".", "--project", "agent-mesh")

        assert (done.returncode, tree(repository)) == (1, {})
        assert "a knowledge repository is a repository of its own" in done.stderr

    def test_the_flags_of_a_knowledge_repository_are_refused_when_connecting(self, repository: Path) -> None:
        done = init(repository, "--repository", "acme/knowledge", "--project", "agent-mesh", "--with-plans")

        assert (done.returncode, tree(repository)) == (2, {})
        assert "--with-plans" in done.stderr

    def test_connecting_again_adds_nothing_twice(self, workspace: Workspace) -> None:
        (workspace.coding / "CLAUDE.md").write_text("# App\n")
        arguments = ("--repository", "acme/knowledge", "--project", "agent-mesh")
        init(workspace.coding, *arguments)
        before = tree(workspace.coding)

        done = init(workspace.coding, *arguments)

        assert (done.returncode, tree(workspace.coding)) == (0, before)
        assert before["CLAUDE.md"].decode().count(WORKFLOW_HEADING) == 1 and "AGENTS.md" not in before
        assert "Skills: already installed" in done.stdout
        assert sorted(path.name for path in (workspace.coding / ".claude" / "skills").iterdir()) == sorted(SKILL_NAMES)

    def test_a_connection_file_naming_another_project_is_a_conflict_and_is_left_untouched(
        self, workspace: Workspace
    ) -> None:
        before = (workspace.coding / CONNECTION_FILE).read_text()

        done = init(workspace.coding, "--repository", "acme/knowledge", "--project", "billing")

        assert (done.returncode, (workspace.coding / CONNECTION_FILE).read_text()) == (1, before)
        assert CONNECTION_FILE in done.stderr
