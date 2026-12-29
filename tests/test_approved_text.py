"""An approved text has one hash, however its lines end, and the command prints it with the command to publish."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_knowledge_base import document
from agent_knowledge_base.errors import DocumentError
from tests.decisions import APPROVED_DECISION
from tests.kit import COMMAND, Workspace, approved_hash
from tests.paths import VECTORS_ROOT

VECTORS = json.loads((VECTORS_ROOT / "vectors.json").read_text())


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

    def test_json_carries_the_values_the_printed_lines_carry(self, workspace: Workspace, approved_file: Path) -> None:
        lines = printed(workspace.run("approved-text", "file", str(approved_file)).stdout)
        data = json.loads(workspace.run("approved-text", "file", str(approved_file), "--json").stdout)

        assert data == {"file": lines["File"], "approved_hash": lines["Approved hash"]}
