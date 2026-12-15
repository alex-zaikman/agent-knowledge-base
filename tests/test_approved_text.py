"""An approved text reaches a file unchanged, and its hash ignores how it was fetched."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_knowledge_base import document
from agent_knowledge_base.errors import DocumentError
from tests.conftest import PLANNING_FILE
from tests.kit import CODING_REPOSITORY, COMMAND, Workspace, approved_hash
from tests.paths import VECTORS_ROOT
from tests.peer import DEFAULT_LOGIN, HOST, MERGED_AT
from tests.plans import APPROVED_PLAN, ISSUE

VECTORS = json.loads((VECTORS_ROOT / "vectors.json").read_text())
OUTPUT = "approved.md"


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

    def test_an_empty_text_has_no_hash(self, workspace: Workspace) -> None:
        (workspace.coding / "empty.md").write_bytes((VECTORS_ROOT / "empty.md").read_bytes())

        done = workspace.run("approved-text", "file", "empty.md")

        assert (done.returncode, done.stdout) == (1, "")

    def test_the_command_prints_the_hash_of_a_file(self, workspace: Workspace, plan: Path) -> None:
        done = workspace.run("approved-text", "file", plan.name)

        assert printed(done.stdout)["Approved hash"] == approved_hash(APPROVED_PLAN)


class TestSources:
    def test_an_issue_body_is_written_to_the_file_unchanged(self, workspace: Workspace) -> None:
        workspace.peer.add_issue(CODING_REPOSITORY, ISSUE, APPROVED_PLAN.replace("\n", "\r\n"))

        done = workspace.run("approved-text", "issue", CODING_REPOSITORY, ISSUE, "--output", OUTPUT)

        assert (workspace.coding / OUTPUT).read_bytes().decode().replace("\r", "").rstrip("\n") == APPROVED_PLAN.rstrip(
            "\n"
        )
        source = f"https://{HOST}/{CODING_REPOSITORY}/issues/{ISSUE}"
        assert printed(done.stdout) == {
            "File": OUTPUT,
            "Approved hash": approved_hash(APPROVED_PLAN),
            "Source": source,
            "Publish with": f"{COMMAND} publish {OUTPUT} --type TYPE --approved-hash {approved_hash(APPROVED_PLAN)} --source {source}",
        }

    def test_a_merged_pull_request_gives_the_text_and_the_approval_record(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        workspace.merge(CODING_REPOSITORY, planning_pull_request)

        done = workspace.run(
            "approved-text", "pull", CODING_REPOSITORY, str(planning_pull_request), PLANNING_FILE, "--output", OUTPUT
        )

        assert (workspace.coding / OUTPUT).read_text() == APPROVED_PLAN
        source = f"https://{HOST}/{CODING_REPOSITORY}/pull/{planning_pull_request}"
        assert printed(done.stdout) == {
            "File": OUTPUT,
            "Approved hash": approved_hash(APPROVED_PLAN),
            "Source": source,
            "Approved by": DEFAULT_LOGIN,
            "Approved at": MERGED_AT[:10],
            "Publish with": f"{COMMAND} publish {OUTPUT} --type TYPE --approved-hash {approved_hash(APPROVED_PLAN)} "
            f"--source {source} --approved-by {DEFAULT_LOGIN} --approved-at {MERGED_AT[:10]}",
        }

    def test_json_carries_the_values_the_printed_lines_carry(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        workspace.merge(CODING_REPOSITORY, planning_pull_request)
        arguments = ("approved-text", "pull", CODING_REPOSITORY, str(planning_pull_request), PLANNING_FILE)

        lines = printed(workspace.run(*arguments, "--output", OUTPUT).stdout)
        data = json.loads(workspace.run(*arguments, "--output", OUTPUT, "--json").stdout)

        assert data == {
            "file": lines["File"],
            "approved_hash": lines["Approved hash"],
            "source": lines["Source"],
            "approved_by": lines["Approved by"],
            "approved_at": lines["Approved at"],
        }

    def test_an_unmerged_pull_request_is_not_an_approval(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        done = workspace.run(
            "approved-text", "pull", CODING_REPOSITORY, str(planning_pull_request), PLANNING_FILE, "--output", OUTPUT
        )

        assert (done.returncode, done.stdout, (workspace.coding / OUTPUT).exists()) == (1, "", False)
        assert "not merged" in done.stderr
