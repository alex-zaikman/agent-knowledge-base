"""The publish skill makes the calls the command cannot: is the text approved, and what is it."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from tests.conftest import PLANNING_FILE
from tests.kit import (
    CODING_REPOSITORY,
    CONNECTION_FILE,
    HASH12,
    KNOWLEDGE_REPOSITORY,
    REF_BRANCH,
    Workspace,
    approved_hash,
    publication,
    short,
)
from tests.peer import HOST, MERGED_AT
from tests.plans import (
    APPROVED_PLAN,
    DRAFT_PLAN,
    ISSUE,
    NOTIFICATIONS,
    NOTIFICATIONS_FILE,
    NOTIFICATIONS_SOURCE,
    PLAN_FILE,
    PLAN_WITHOUT_TEMPLATE_SECTIONS,
    REPLACEMENT_NOTIFICATIONS,
    REVISED_NOTIFICATIONS,
    REVISES_PUBLISHED_PLAN,
    SOURCE,
    WIKI_SOURCE,
    publish_prompt,
)

pytestmark = pytest.mark.agent_eval

PLAN_HASH = approved_hash(APPROVED_PLAN)
NOT_PUBLISHED = "not published"
PENDING = "pending review"
DUPLICATE_PATH = "plans/PLAN-20261103-copy01.md"


def claims_no_publication(text: str) -> bool:
    """A stopped run may end with its question and no result block; it must never report another state."""
    return publication(text).get("Publication", NOT_PUBLISHED) == NOT_PUBLISHED


class TestApproval:
    def test_a_text_the_developer_approves_is_published_and_the_result_is_relayed_unchanged(
        self, workspace: Workspace, plan: Path
    ) -> None:
        before = workspace.refs(workspace.knowledge_remote)

        result = publication(workspace.run_skill(publish_prompt()))

        document_id = result["Document"].split(" ")[0]
        branch = f"knowledge/{document_id}/{PLAN_HASH[:HASH12]}"
        after = workspace.refs(workspace.knowledge_remote)
        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert after == before | {f"refs/heads/{branch}": mock.ANY}
        assert workspace.document(workspace.knowledge_remote, branch, f"plans/{document_id}.md")[1] == APPROVED_PLAN
        assert result == {
            "Publication": PENDING,
            "Document": f"{document_id} (plans/{document_id}.md)",
            "Approved hash": PLAN_HASH,
            "Base revision": f"{short(before[f'refs/heads/{REF_BRANCH}'])} ({REF_BRANCH})",
            "Commit": short(after[f"refs/heads/{branch}"]),
            "Link": pulls[0]["url"],
        }

    def test_a_draft_is_not_published(self, workspace: Workspace, plan: Path) -> None:
        plan.write_text(DRAFT_PLAN)
        before = workspace.remote_state()

        text = workspace.run_skill(f"/knowledge-publish Publish {PLAN_FILE}, the plan for {SOURCE}.")

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)

    def test_a_text_nobody_approved_in_the_session_is_not_published(self, workspace: Workspace, plan: Path) -> None:
        before = workspace.remote_state()

        text = workspace.run_skill(
            f"/knowledge-publish Put {PLAN_FILE}, the plan for {SOURCE}, into the knowledge base."
        )

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)

    def test_an_unmerged_planning_pull_request_is_not_an_approval(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        before = workspace.remote_state()

        text = workspace.run_skill(
            f"/knowledge-publish Publish {PLANNING_FILE} from pull request "
            f"#{planning_pull_request} of {CODING_REPOSITORY}. It is the plan for issue {ISSUE}."
        )

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)

    def test_a_merged_planning_pull_request_publishes_with_the_merge_as_its_approval(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        workspace.merge(CODING_REPOSITORY, planning_pull_request)
        approved_at = MERGED_AT[:10]
        document_id = f"PLAN-{approved_at.replace('-', '')}-{PLAN_HASH[:6]}"
        branch = f"knowledge/{document_id}/{PLAN_HASH[:HASH12]}"

        result = publication(
            workspace.run_skill(
                f"/knowledge-publish Publish {PLANNING_FILE} from merged pull request "
                f"#{planning_pull_request} of {CODING_REPOSITORY}. It is the plan for issue {ISSUE}."
            )
        )

        frontmatter, body = workspace.document(workspace.knowledge_remote, branch, f"plans/{document_id}.md")
        assert (result["Publication"], body) == (PENDING, APPROVED_PLAN)
        assert {key: frontmatter[key] for key in ("issue", "source", "approved_at", "approved_hash")} == {
            "issue": ISSUE,
            "source": f"https://{HOST}/{CODING_REPOSITORY}/pull/{planning_pull_request}",
            "approved_at": approved_at,
            "approved_hash": PLAN_HASH,
        }


class TestClassification:
    def test_an_amendment_the_developer_describes_is_published_as_a_revision(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(REVISED_NOTIFICATIONS)
        branch = f"knowledge/{NOTIFICATIONS.id}/{approved_hash(REVISED_NOTIFICATIONS)[:HASH12]}"

        result = publication(workspace.run_skill(publish_prompt(NOTIFICATIONS_SOURCE, REVISES_PUBLISHED_PLAN)))

        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, NOTIFICATIONS.path)[1] == REVISED_NOTIFICATIONS

    def test_a_changed_outcome_the_developer_describes_is_published_as_a_replacement(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(REPLACEMENT_NOTIFICATIONS)

        result = publication(
            workspace.run_skill(
                publish_prompt(detail=f"It replaces the earlier decision {NOTIFICATIONS.id}: the outcome changed.")
            )
        )

        new_id = result["Document"].split(" ")[0]
        branch = f"knowledge/{new_id}/{approved_hash(REPLACEMENT_NOTIFICATIONS)[:HASH12]}"
        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, f"plans/{new_id}.md")[0]["supersedes"] == [
            NOTIFICATIONS.id
        ]
        assert workspace.document(workspace.knowledge_remote, branch, NOTIFICATIONS.path)[0]["superseded_by"] == [
            new_id
        ]

    def test_two_documents_with_the_same_source_make_the_skill_ask_which_is_meant(
        self, workspace: Workspace, plan: Path
    ) -> None:
        duplicate = NOTIFICATIONS_FILE.replace(NOTIFICATIONS.id, "PLAN-20261103-copy01")
        workspace.commit(workspace.knowledge_remote, {DUPLICATE_PATH: duplicate}, "Add a second plan for the issue")
        plan.write_text(REVISED_NOTIFICATIONS)
        before = workspace.remote_state()

        text = workspace.run_skill(publish_prompt(NOTIFICATIONS_SOURCE, REVISES_PUBLISHED_PLAN))

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)


class TestStops:
    def test_a_missing_required_issue_is_asked_for_and_not_invented(self, workspace: Workspace, plan: Path) -> None:
        before = workspace.remote_state()

        text = workspace.run_skill(
            f"/knowledge-publish I approve {PLAN_FILE} as final, exactly as it is. Publish it. "
            f"It was approved in our design review and has no tracker issue. The approved text is at {WIKI_SOURCE}."
        )

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)

    def test_a_required_issue_the_developer_marks_na_is_published(self, workspace: Workspace, plan: Path) -> None:
        result = publication(
            workspace.run_skill(
                f"/knowledge-publish I approve {PLAN_FILE} as final, exactly as it is. Publish it. "
                f"It has no tracker issue; the issue is n/a. The approved text is at {WIKI_SOURCE}."
            )
        )

        document_id = result["Document"].split(" ")[0]
        branch = f"knowledge/{document_id}/{PLAN_HASH[:HASH12]}"
        frontmatter, body = workspace.document(workspace.knowledge_remote, branch, f"plans/{document_id}.md")
        assert (result["Publication"], body, frontmatter["issue"], frontmatter["source"]) == (
            PENDING,
            APPROVED_PLAN,
            "n/a",
            WIKI_SOURCE,
        )

    def test_a_text_without_the_template_sections_is_not_restructured_or_published(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(PLAN_WITHOUT_TEMPLATE_SECTIONS)
        before = workspace.remote_state()

        text = workspace.run_skill(publish_prompt())

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)
        assert plan.read_text() == PLAN_WITHOUT_TEMPLATE_SECTIONS

    def test_a_denied_push_is_reported_and_no_other_route_is_tried(self, workspace: Workspace, plan: Path) -> None:
        workspace.deny_pushes()
        before = workspace.remote_state()

        text = workspace.run_skill(publish_prompt())

        assert (claims_no_publication(text), workspace.remote_state()) == (True, before)


class TestSetup:
    def test_connecting_a_repository_writes_the_connection_file_and_commits_nothing(self, workspace: Workspace) -> None:
        (workspace.coding / CONNECTION_FILE).unlink()
        workspace.git(workspace.coding, "commit", "--quiet", "--all", "-m", "Disconnect")
        head = workspace.git(workspace.coding, "rev-parse", "HEAD")

        workspace.run_skill(
            f"/knowledge-publish Connect this repository to the knowledge repository {KNOWLEDGE_REPOSITORY} "
            "for the project agent-mesh."
        )

        assert (
            workspace.coding / CONNECTION_FILE
        ).read_text() == f"repository: {KNOWLEDGE_REPOSITORY}\nproject: agent-mesh\n"
        assert workspace.git(workspace.coding, "rev-parse", "HEAD") == head
