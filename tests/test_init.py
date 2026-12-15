"""`init` creates what is missing, keeps every existing file byte for byte, and commits nothing."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent_knowledge_base.resources import starter_files, workflow_instructions
from tests.kit import CONFIGURATION_FILE, CONNECTION_FILE, PACKAGE, Workspace
from tests.paths import SAMPLE_COLLECTION, SKILL_NAMES

WORKFLOW_HEADING = "## Knowledge base"
CUSTOMER_TEMPLATE = "# <Title>\n\n## Problem\n\n## Decision\n"
SAMPLE_DOCUMENTS = [
    path for directory in ("plans", "decisions", "docs") for path in (SAMPLE_COLLECTION / directory).glob("*.md")
]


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
        assert {"plans", "decisions", "docs"} <= {path.split("/")[0] for path in created}
        assert all(f"created: .knowledge/{name}" in done.stdout for name in starter_files())

    def test_a_second_run_changes_nothing_and_names_the_files_that_differ(self, repository: Path) -> None:
        shutil.copytree(SAMPLE_COLLECTION, repository, dirs_exist_ok=True)
        (repository / ".knowledge/templates/plan.md").write_text(CUSTOMER_TEMPLATE)
        (repository / ".knowledge/instructions/search.md").unlink()
        init(repository)
        before = tree(repository)

        done = init(repository)

        assert (done.returncode, tree(repository)) == (0, before)
        assert before[".knowledge/templates/plan.md"].decode() == CUSTOMER_TEMPLATE
        assert before[".knowledge/instructions/search.md"].decode() == starter_files()["instructions/search.md"]
        assert "kept, differs from the starter: .knowledge/templates/plan.md" in done.stdout
        assert "kept: .knowledge/templates/decision.md" in done.stdout

    def test_existing_documents_without_a_status_or_an_approval_record_are_counted(self, repository: Path) -> None:
        shutil.copytree(SAMPLE_COLLECTION, repository, dirs_exist_ok=True)
        without_status = sum("\nstatus:" not in path.read_text() for path in SAMPLE_DOCUMENTS)
        without_approval = sum("\napproved_hash:" not in path.read_text() for path in SAMPLE_DOCUMENTS)

        done = init(repository)

        assert f"Documents: {len(SAMPLE_DOCUMENTS)}\n" in done.stdout
        assert f"Without an explicit status: {without_status}\n" in done.stdout
        assert f"Without an approval record: {without_approval}\n" in done.stdout

    def test_an_invalid_existing_configuration_is_a_conflict_and_is_left_untouched(self, repository: Path) -> None:
        (repository / ".knowledge").mkdir()
        (repository / CONFIGURATION_FILE).write_text("version: 7\n")

        done = init(repository)

        assert done.returncode == 1
        assert "Configuration error: version: 7 is not supported" in done.stderr
        assert (repository / CONFIGURATION_FILE).read_text() == "version: 7\n"
        assert (repository / ".knowledge/templates/plan.md").is_file()


class TestCodingRepository:
    def test_connecting_writes_the_connection_file_and_the_workflow_instructions(self, repository: Path) -> None:
        done = init(repository, "--repository", "acme/knowledge", "--project", "agent-mesh")

        assert done.returncode == 0, done.stderr
        assert tree(repository) == {
            CONNECTION_FILE: b"repository: acme/knowledge\nproject: agent-mesh\n",
            "AGENTS.md": workflow_instructions().encode(),
        }
        assert (
            "not installed" in done.stdout
            and "npx skills@" in done.stdout
            and "--skill knowledge-search" in done.stdout
        )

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
