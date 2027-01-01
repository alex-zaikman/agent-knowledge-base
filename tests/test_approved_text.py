"""An approved text has one hash, however its lines end, and the command prints it with the command to publish."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from takdiff import document
from takdiff.errors import DocumentError
from tests.decisions import APPROVED_DECISION, SOURCE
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


RULES = APPROVED_DECISION.split("## Constraints\n")[1].split("\n## Consequences")[0]


class TestTemporaryInput:
    @pytest.mark.parametrize("document_type, expected", [("decision", "pending review"), ("doc", "not published")])
    def test_publication_consumes_only_its_temporary_input(
        self, workspace: Workspace, document_type: str, expected: str
    ) -> None:
        workspace.approve(SOURCE, APPROVED_DECISION)
        created = workspace.run("approved-text", "new")
        assert created.returncode == 0, created.stderr
        file = Path(created.stdout.strip())
        assert not file.is_relative_to(workspace.coding)
        file.write_text(APPROVED_DECISION)
        result = workspace.publish(file, APPROVED_DECISION, SOURCE, "--temporary", document_type=document_type)

        assert result["Publication"] == expected
        assert not file.parent.exists()

    def test_temporary_mode_refuses_a_user_file(self, workspace: Workspace, approved_file: Path) -> None:
        before = workspace.remote_state()
        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE, "--temporary")

        assert result["Publication"] == "not published"
        assert workspace.remote_state() == before
        assert approved_file.read_text() == APPROVED_DECISION


class TestConstraints:
    def test_extracts_the_real_section_and_publishes_only_the_decision(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish={"require_independent_approval": True})
        workspace.approve(SOURCE, RULES, plan=True)
        plan = workspace.root / "ticket.md"
        plan.write_text("~~~\n## Constraints\nExample\n~~~\n\n## Constraints\n" + RULES + "\n## Steps\nPrivate steps")
        done = workspace.run("approved-text", "constraints", str(plan))
        assert done.returncode == 0, done.stderr
        assert done.stdout == RULES
        review = workspace.run("approved-text", "constraints", str(plan), "--hash-only")
        assert review.stdout == f"{approved_hash(RULES)}\n"
        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)
        assert result["Publication"] == "pending review"

    def test_nested_rules_and_code_examples_survive_temporary_input(self, workspace: Workspace) -> None:
        path = Path(workspace.run("approved-text", "new").stdout.strip())
        rules = "\n- Keep order.\n\n### Exceptions\n\n~~~\n## Constraints\n~~~\n"
        path.write_text("## Constraints\n" + rules + "\n## Steps\nPrivate steps")
        result = workspace.run("approved-text", "constraints", str(path), "--temporary")
        assert result.returncode == 0, result.stderr
        assert result.stdout == rules
        assert not path.parent.exists()

    @pytest.mark.parametrize(
        "body", ["", "## Constraints\n", "## Constraints\nx\n## Constraints\ny", "~~~\n## Constraints\nx\n~~~"]
    )
    def test_rejects_missing_empty_or_ambiguous_constraints(
        self, workspace: Workspace, approved_file: Path, body: str
    ) -> None:
        approved_file.write_text(body)
        done = workspace.run("approved-text", "constraints", str(approved_file))
        assert done.returncode == 1
        assert "Constraints" in done.stderr

    @pytest.mark.parametrize("change", ["", "- Cache failures.", "- A failed manifest request is not cached. "])
    def test_a_fresh_draft_hash_cannot_approve_a_changed_rule(
        self, workspace: Workspace, approved_file: Path, change: str
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish={"require_independent_approval": True})
        workspace.approve(SOURCE, RULES, plan=True)
        before = workspace.remote_state()
        changed = APPROVED_DECISION.replace("- A failed manifest request is not cached.", change)
        approved_file.write_text(changed)
        result = workspace.publish(approved_file, changed, SOURCE)
        assert result["Publication"] == "not published"
        assert "Constraints" in result["Reason"]
        assert workspace.remote_state() == before
