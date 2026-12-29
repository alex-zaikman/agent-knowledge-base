"""An approved text reaches a file unchanged, and its hash ignores how it was fetched."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_knowledge_base import document
from agent_knowledge_base.errors import DocumentError
from tests.conftest import HANDBOOK_FILE
from tests.decisions import APPROVED_DECISION, ISSUE, REFERENCE_DOCUMENT
from tests.kit import CODING_REPOSITORY, COMMAND, Workspace, approved_hash
from tests.paths import VECTORS_ROOT
from tests.peer import DEFAULT_LOGIN, HOST, MERGED_AT

VECTORS = json.loads((VECTORS_ROOT / "vectors.json").read_text())


@pytest.fixture
def output(workspace: Workspace) -> Path:
    """Where a fetched text is written: a file outside every repository."""
    return workspace.root / "scratch" / "fetched.md"


def vector(name: str) -> str:
    return (VECTORS_ROOT / name).read_bytes().decode()


def printed(text: str) -> dict[str, str]:
    return dict(line.split(": ", 1) for line in text.splitlines())


class TestHash:
    @pytest.mark.parametrize("name", sorted(VECTORS["approved"]))
    def test_a_text_has_the_recorded_hash_however_its_lines_end(self, name: str) -> None:
        assert document.approved_hash(vector(name)) == VECTORS["approved"][name]

    @pytest.mark.parametrize("name", sorted(VECTORS["documents"]))
    def test_a_published_document_s_body_has_the_recorded_hash(self, name: str) -> None:
        _, body = document.split(vector(name))

        assert document.approved_hash(body) == VECTORS["documents"][name]

    def test_a_document_with_unclosed_frontmatter_is_rejected(self) -> None:
        with pytest.raises(DocumentError):
            document.split(vector("document-unclosed.md"))

    def test_an_empty_text_has_no_hash(self, workspace: Workspace, approved_file: Path) -> None:
        approved_file.write_bytes((VECTORS_ROOT / "empty.md").read_bytes())

        done = workspace.run("approved-text", "file", str(approved_file))

        assert (done.returncode, done.stdout) == (1, "")

    def test_the_command_prints_the_hash_of_a_file_and_the_command_that_publishes_it(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        done = workspace.run("approved-text", "file", str(approved_file))

        assert printed(done.stdout) == {
            "File": str(approved_file),
            "Approved hash": approved_hash(APPROVED_DECISION),
            "Publish with": f"{COMMAND} publish {approved_file} --type TYPE "
            f"--approved-hash {approved_hash(APPROVED_DECISION)} --source URL",
        }


class TestSources:
    def test_an_issue_body_is_written_to_the_file_unchanged(self, workspace: Workspace, output: Path) -> None:
        workspace.peer.add_issue(CODING_REPOSITORY, ISSUE, REFERENCE_DOCUMENT.replace("\n", "\r\n"))

        done = workspace.run("approved-text", "issue", CODING_REPOSITORY, ISSUE, "--output", str(output))

        assert output.read_bytes().decode().replace("\r", "").rstrip("\n") == REFERENCE_DOCUMENT.rstrip("\n")
        source = f"https://{HOST}/{CODING_REPOSITORY}/issues/{ISSUE}"
        assert printed(done.stdout) == {
            "File": str(output),
            "Approved hash": approved_hash(REFERENCE_DOCUMENT),
            "Source": source,
            "Publish with": f"{COMMAND} publish {output} --type TYPE --approved-hash {approved_hash(REFERENCE_DOCUMENT)} --source {source}",
        }

    def test_a_merged_pull_request_gives_the_text_and_the_approval_record(
        self, workspace: Workspace, handbook_pull_request: int, output: Path
    ) -> None:
        workspace.merge(CODING_REPOSITORY, handbook_pull_request)

        done = workspace.run(
            "approved-text",
            "pull",
            CODING_REPOSITORY,
            str(handbook_pull_request),
            HANDBOOK_FILE,
            "--output",
            str(output),
        )

        assert output.read_text() == REFERENCE_DOCUMENT
        source = f"https://{HOST}/{CODING_REPOSITORY}/pull/{handbook_pull_request}"
        assert printed(done.stdout) == {
            "File": str(output),
            "Approved hash": approved_hash(REFERENCE_DOCUMENT),
            "Source": source,
            "Approved by": DEFAULT_LOGIN,
            "Approved at": MERGED_AT[:10],
            "Publish with": f"{COMMAND} publish {output} --type TYPE --approved-hash {approved_hash(REFERENCE_DOCUMENT)} "
            f"--source {source} --approved-by {DEFAULT_LOGIN} --approved-at {MERGED_AT[:10]}",
        }

    def test_json_carries_the_values_the_printed_lines_carry(
        self, workspace: Workspace, handbook_pull_request: int, output: Path
    ) -> None:
        workspace.merge(CODING_REPOSITORY, handbook_pull_request)
        arguments = ("approved-text", "pull", CODING_REPOSITORY, str(handbook_pull_request), HANDBOOK_FILE)

        lines = printed(workspace.run(*arguments, "--output", str(output)).stdout)
        data = json.loads(workspace.run(*arguments, "--output", str(output), "--json").stdout)

        assert data == {
            "file": lines["File"],
            "approved_hash": lines["Approved hash"],
            "source": lines["Source"],
            "approved_by": lines["Approved by"],
            "approved_at": lines["Approved at"],
        }

    def test_an_unmerged_pull_request_is_not_an_approval(
        self, workspace: Workspace, handbook_pull_request: int, output: Path
    ) -> None:
        done = workspace.run(
            "approved-text",
            "pull",
            CODING_REPOSITORY,
            str(handbook_pull_request),
            HANDBOOK_FILE,
            "--output",
            str(output),
        )

        assert (done.returncode, done.stdout, output.exists()) == (1, "", False)
        assert "not merged" in done.stderr
