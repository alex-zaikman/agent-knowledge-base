"""The search index follows the fetched commit: it is built once, then refreshed by embedding only what changed."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import lancedb

from agent_knowledge_base.index.engine import INDEX_FORMAT
from tests.decisions import APPROVED_DECISION, SOURCE
from tests.kit import (
    CONFIGURATION_FILE,
    DOC_TYPE,
    KNOWLEDGE_REPOSITORY,
    PLAN_TYPE,
    REAL_MODEL,
    REF_BRANCH,
    Workspace,
    approved_hash,
    build_workspace,
    changed_configuration,
    published_frontmatter,
    sample_document,
)
from tests.paths import SAMPLE_COLLECTION

NATS = sample_document("Agent transport over NATS")
SESSION = sample_document("Session timeout of thirty minutes")
WEBHOOKS = sample_document("Webhook signature verification")
UPLOADS = sample_document("Idempotent retries for file uploads")
BUDGET = sample_document("Retry budget for tool calls")
RATE_LIMIT_DRAFT = sample_document("Rate limiting per tenant")
# The sample configuration defines `decision` alone, so only its decisions are indexed.
DOCUMENTS = len(list((SAMPLE_COLLECTION / "decisions").glob("*.md")))
PENDING_ID = f"DECISION-20261201-{approved_hash(APPROVED_DECISION)[:6]}"
# Every value a query filters on without reading Git again: each type of a repository with all three turned on,
# a default and a given status, and a project that is text, a number, or absent.
FORMAT_DOCUMENTS = {
    "plans/PLAN-20260101-aaaaaa.md": (
        "---\ntitle: Queue sizing\nstatus: superseded\nproject: agent-mesh\nissue: '1'\n---\n"
        "# Queue sizing\n\n## Context\n\nQueues fill at noon.\n\n## Decision\n\nSize every queue for noon.\n"
    ),
    "plans/PLAN-20260102-bbbbbb.md": (
        "---\nid: PLAN-20260102-bbbbbb\ntitle: Ring rollout\nstatus: active\nproject: 42\nissue: '2'\n"
        f"approved_hash: {'b' * 64}\nsupersedes: [PLAN-20260101-aaaaaa]\nrelated: [docs/paging.md]\n---\n"
        "# Ring rollout\n\n## Decision\n\nShip to ring zero first.\n"
    ),
    "decisions/DECISION-20260103-cccccc.md": (
        "---\ntitle: Keep one broker\nstatus: draft\nproject: agent-mesh\n---\n"
        "# Keep one broker\n\nA second broker doubles the on-call load.\n"
    ),
    "docs/paging.md": "# Paging\n\nPage the owner of the queue, not the caller.\n\n## Hours\n\nPages go out at any hour.\n",
}
FORMAT_COLUMNS = (
    *("branch", "file_path", "doc_type", "status", "project", "header", "line_start", "line_end", "text"),
    *("doc_id", "title", "approved_hash", "supersedes", "superseded_by", "related"),
)
# What those documents' rows digest to under each index format. A change to parsing, chunking, or the schema
# changes the digest: raise `INDEX_FORMAT` and record the new one, so no reader takes older rows for current ones.
ROW_DIGESTS = {
    1: "847f8bad546adfb2b018788d27213a7fd8f0bab3f9a4ae9751ddae3c1153fba9",
    2: "255e27a4d6e9cce64674977c84ab3b5dcf4a0e82d39841df5b6e92276cc9e8e1",
    3: "b8b911b94459a2c59a524865f19490a0d2a54f341790cc4498da472c7c4f0ead",
}


def index_report(workspace: Workspace, *arguments: str) -> dict[str, Any]:
    return workspace.search(*arguments)["index"]


def edited(document: Any, line: str) -> str:
    return (SAMPLE_COLLECTION / document.path).read_text() + f"\n{line}\n"


def table(workspace: Workspace) -> Any:
    return lancedb.connect(workspace.index_directory()).open_table("chunks")


class TestRefresh:
    def test_the_first_search_builds_the_index_and_the_next_embeds_nothing(self, workspace: Workspace) -> None:
        first = index_report(workspace, "--term", "transport")
        second = index_report(workspace, "--term", "transport")

        assert (first["rebuilt"], first["embedded"]) == ("no index yet", DOCUMENTS)
        assert (second["rebuilt"], second["embedded"], second["removed"]) == (None, 0, 0)

    def test_a_new_commit_embeds_only_the_documents_it_changed(self, workspace: Workspace) -> None:
        workspace.search("--term", "transport")
        renamed = SESSION.path.replace("DECISION-", "DECISION-renamed-")
        workspace.commit(
            workspace.knowledge_remote,
            {
                NATS.path: edited(NATS, "Brokers run in three zones."),
                WEBHOOKS.path: edited(WEBHOOKS, "Signatures use SHA-256."),
                SESSION.path: None,
                renamed: (SAMPLE_COLLECTION / SESSION.path).read_text(),
                UPLOADS.path: None,
            },
            "Edit two decisions, rename one, delete one",
        )

        result = workspace.search("--term", "transport")
        listed = {found["path"] for found in workspace.run_json("list", "--historical", "--all-projects")["documents"]}

        assert (result["index"]["embedded"], result["index"]["removed"]) == (3, 4)
        assert renamed in listed and SESSION.path not in listed and UPLOADS.path not in listed

    def test_rows_a_build_left_missing_are_embedded_again(self, workspace: Workspace) -> None:
        workspace.search("--term", "transport")
        table(workspace).delete(f"file_path IN ('{NATS.path}', '{WEBHOOKS.path}')")

        assert index_report(workspace, "--term", "transport")["embedded"] == 2

    def test_a_changed_default_status_builds_the_index_from_empty_and_says_why(self, workspace: Workspace) -> None:
        workspace.search("--term", "transport")
        workspace.commit(
            workspace.knowledge_remote,
            {".knowledge/config.yaml": changed_configuration(lifecycle={"default_status": "draft"})},
            "Default to draft",
        )

        report = index_report(workspace, "--term", "transport")

        assert (report["rebuilt"], report["embedded"]) == ("default_status changed", DOCUMENTS)

    def test_a_document_a_new_configuration_invalidates_is_reported(self, workspace: Workspace) -> None:
        workspace.search("--term", "transport")
        workspace.commit(
            workspace.knowledge_remote,
            {
                ".knowledge/config.yaml": changed_configuration(
                    lifecycle={"statuses": ["active", "superseded", "deprecated"]}
                )
            },
            "Drop the draft status",
        )

        result = workspace.search("--term", "transport")

        assert [path for path, _ in result["invalid_documents"]] == [RATE_LIMIT_DRAFT.path]

    def test_a_document_that_is_not_utf8_is_reported_and_search_goes_on(self, workspace: Workspace) -> None:
        latin1 = "decisions/DECISION-20250101-c0ffee.md"
        workspace.commit(workspace.knowledge_remote, {latin1: "# Caf\u00e9 transport\n".encode("latin-1")}, "Latin-1")

        result = workspace.search("--term", "transport")

        assert result["documents"] and latin1 in [path for path, _ in result["invalid_documents"]]

    def test_a_pending_decision_leaves_the_index_when_its_branch_is_gone(self, workspace: Workspace) -> None:
        branch = workspace.publication_branch(
            f"decisions/{PENDING_ID}.md",
            published_frontmatter(PENDING_ID, APPROVED_DECISION, SOURCE),
            APPROVED_DECISION,
        )
        workspace.peer.open_pull(KNOWLEDGE_REPOSITORY, branch, REF_BRANCH, "knowledge: the decision", "Publishes it.")
        listed = workspace.run_json("list", "--all-projects")
        workspace.git(workspace.knowledge_remote, "branch", "-D", branch)

        after = workspace.run_json("list", "--all-projects")

        assert any(found["branch"] == branch for found in listed["documents"])
        assert all(found["branch"] is None for found in after["documents"])
        assert after["index"]["removed"] == 1


class TestRanking:
    def test_an_id_ranks_its_own_document_first(self, workspace: Workspace) -> None:
        result = workspace.search("--term", BUDGET.id)

        assert result["documents"][0]["id"] == BUDGET.id

    def test_filters_apply_before_ranking_so_an_excluded_document_takes_no_place(self, workspace: Workspace) -> None:
        loud = "decisions/DECISION-20261001-aaaaaa.md"
        workspace.commit(
            workspace.knowledge_remote,
            {
                loud: "---\ntitle: Retry everything\nstatus: superseded\nproject: agent-mesh\n---\n# Retry\n\n"
                + "retry retries " * 50
                + "\n"
            },
            "Add a superseded decision that says retry everywhere",
        )

        result = workspace.with_env(AKB_SEARCH_MAX_RESULTS="1").search("--term", "retry")

        assert [found["path"] for found in result["documents"] if found["reached_through"] is None] != [loud]
        assert len([found for found in result["documents"] if found["reached_through"] is None]) == 1

    def test_a_model_that_cannot_be_downloaded_stops_the_search_and_says_what_to_run(
        self, workspace: Workspace, tmp_path: Path
    ) -> None:
        offline = workspace.with_env(AKB_EMBEDDING_MODEL=REAL_MODEL, HF_HUB_OFFLINE="1", HF_HOME=str(tmp_path))

        completed = offline.run("search", "--term", "transport")

        assert completed.returncode == 1
        assert REAL_MODEL in completed.stderr and "agent-knowledge-base build" in completed.stderr


class TestBuildCommand:
    def test_build_reports_what_it_embedded(self, workspace: Workspace) -> None:
        first = workspace.run("build")
        again = workspace.run("build")

        assert first.returncode == 0, first.stderr
        assert f"built from empty (no index yet), {DOCUMENTS} documents embedded" in first.stdout
        assert "0 documents embedded, 0 documents removed" in again.stdout


class TestFormat:
    def test_the_rows_of_fixed_documents_are_those_recorded_for_the_index_format(self, tmp_path: Path) -> None:
        tree = tmp_path / "tree"
        shutil.copytree(SAMPLE_COLLECTION / ".knowledge", tree / ".knowledge")
        (tree / CONFIGURATION_FILE).write_text(changed_configuration(documents=PLAN_TYPE | DOC_TYPE))
        for path, content in FORMAT_DOCUMENTS.items():
            (tree / path).parent.mkdir(exist_ok=True)
            (tree / path).write_text(content)
        (tmp_path / "workspace").mkdir()
        workspace = build_workspace(tmp_path / "workspace", tree)

        report = workspace.run_json("build")
        rows = sorted([row[column] for column in FORMAT_COLUMNS] for row in table(workspace).to_arrow().to_pylist())

        assert (report["embedded"], report["invalid"]) == (len(FORMAT_DOCUMENTS), [])
        assert {(row[2], row[3], row[4]) for row in rows} == {
            ("plan", "superseded", "agent-mesh"),
            ("plan", "active", "42"),
            ("decision", "draft", "agent-mesh"),
            ("doc", "active", None),
        }
        assert hashlib.sha256(json.dumps(rows).encode()).hexdigest() == ROW_DIGESTS[INDEX_FORMAT]
