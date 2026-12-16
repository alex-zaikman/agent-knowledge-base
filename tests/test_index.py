"""The search index follows the fetched commit: it is built once, then refreshed by embedding only what changed."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import lancedb

from tests.kit import (
    CACHE_HOME,
    CACHE_NAME,
    KNOWLEDGE_REPOSITORY,
    REAL_MODEL,
    REF_BRANCH,
    Workspace,
    approved_hash,
    changed_configuration,
    published_frontmatter,
    sample_document,
)
from tests.paths import SAMPLE_COLLECTION
from tests.peer import HOST
from tests.plans import APPROVED_PLAN, SOURCE

NATS = sample_document("Agent transport over NATS")
SESSION = sample_document("Session timeout of thirty minutes")
WEBHOOKS = sample_document("Webhook signature verification")
UPLOADS = sample_document("Idempotent retries for file uploads")
BUDGET = sample_document("Retry budget for tool calls")
DOCUMENTS = len(
    [file for directory in ("plans", "decisions", "docs") for file in (SAMPLE_COLLECTION / directory).glob("*.md")]
)
PENDING_ID = f"PLAN-20261201-{approved_hash(APPROVED_PLAN)[:6]}"


def index_report(workspace: Workspace, *arguments: str) -> dict[str, Any]:
    return workspace.search(*arguments)["index"]


def edited(document: Any, line: str) -> str:
    return (SAMPLE_COLLECTION / document.path).read_text() + f"\n{line}\n"


def table(workspace: Workspace) -> Any:
    directory = workspace.root / CACHE_HOME / CACHE_NAME / "index" / HOST / KNOWLEDGE_REPOSITORY
    return lancedb.connect(directory).open_table("chunks")


def with_env(workspace: Workspace, **values: str) -> Workspace:
    return dataclasses.replace(workspace, env=workspace.env | values)


class TestRefresh:
    def test_the_first_search_builds_the_index_and_the_next_embeds_nothing(self, workspace: Workspace) -> None:
        first = index_report(workspace, "--term", "transport")
        second = index_report(workspace, "--term", "transport")

        assert (first["rebuilt"], first["embedded"]) == ("no index yet", DOCUMENTS)
        assert (second["rebuilt"], second["embedded"], second["removed"]) == (None, 0, 0)

    def test_a_new_commit_embeds_only_the_documents_it_changed(self, workspace: Workspace) -> None:
        workspace.search("--term", "transport")
        renamed = SESSION.path.replace("PLAN-", "PLAN-renamed-")
        workspace.commit(
            workspace.knowledge_remote,
            {
                NATS.path: edited(NATS, "Brokers run in three zones."),
                WEBHOOKS.path: edited(WEBHOOKS, "Signatures use SHA-256."),
                SESSION.path: None,
                renamed: (SAMPLE_COLLECTION / SESSION.path).read_text(),
                UPLOADS.path: None,
            },
            "Edit two plans, rename one, delete one",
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

        assert [path for path, _ in result["invalid_documents"]] == ["plans/PLAN-20261118-0cb523.md"]

    def test_a_document_that_is_not_utf8_is_reported_and_search_goes_on(self, workspace: Workspace) -> None:
        latin1 = "plans/PLAN-20250101-c0ffee.md"
        workspace.commit(workspace.knowledge_remote, {latin1: "# Caf\u00e9 transport\n".encode("latin-1")}, "Latin-1")

        result = workspace.search("--term", "transport")

        assert result["documents"] and latin1 in [path for path, _ in result["invalid_documents"]]

    def test_a_pending_plan_leaves_the_index_when_its_branch_is_gone(self, workspace: Workspace) -> None:
        branch = workspace.publication_branch(
            f"plans/{PENDING_ID}.md", published_frontmatter(PENDING_ID, APPROVED_PLAN, SOURCE), APPROVED_PLAN
        )
        workspace.peer.open_pull(KNOWLEDGE_REPOSITORY, branch, REF_BRANCH, "knowledge: the plan", "Publishes it.")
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
        loud = "plans/PLAN-20261001-aaaaaa.md"
        workspace.commit(
            workspace.knowledge_remote,
            {
                loud: "---\ntitle: Retry everything\nstatus: superseded\nproject: agent-mesh\n---\n# Retry\n\n"
                + "retry retries " * 50
                + "\n"
            },
            "Add a superseded plan that says retry everywhere",
        )

        result = with_env(workspace, AKB_SEARCH_MAX_RESULTS="1").search("--term", "retry")

        assert [found["path"] for found in result["documents"] if found["reached_through"] is None] != [loud]
        assert len([found for found in result["documents"] if found["reached_through"] is None]) == 1

    def test_a_model_that_cannot_be_downloaded_stops_the_search_and_says_what_to_run(
        self, workspace: Workspace, tmp_path: Path
    ) -> None:
        offline = with_env(workspace, AKB_EMBEDDING_MODEL=REAL_MODEL, HF_HUB_OFFLINE="1", HF_HOME=str(tmp_path))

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
