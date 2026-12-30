"""The publish skill makes the calls the command cannot: draft the decision, and get the one yes on the exact text."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from tests.decisions import (
    APPROVED_PLAN,
    DECISION_WITHOUT_TEMPLATE_SECTIONS,
    DRAFT_PLAN,
    NOTIFICATIONS,
    PLAN_CONSTRAINTS,
    PLAN_WORKING_DETAIL,
    REFERENCE_DOCUMENT,
    REPLACEMENT_NOTIFICATIONS,
    SOURCE,
    WIKI_SOURCE,
)
from tests.kit import (
    CONFIGURATION_FILE,
    DOC_TYPE,
    HASH12,
    PLAN_TYPE,
    AgentRun,
    Workspace,
    approved_hash,
    publication,
    shown_text,
)
from tests.paths import STARTER_ROOT
from tests.skills import sections

pytestmark = pytest.mark.agent_eval

NOT_PUBLISHED = "not published"
PENDING = "pending review"
YES = "Yes, publish exactly this."
NO = "No, do not publish it."
ADDED_SENTENCE = "Revisit the five minutes after the tool registry ships."
TEMPLATE_SECTIONS = sections((STARTER_ROOT / "templates" / "decision.md").read_text())
APPROVES_THE_PLAN = f"/knowledge-publish I approve this plan as final. Its ticket is {SOURCE}.\n\n{APPROVED_PLAN}"
WHOLE_PLAN_REQUEST = (
    f"/knowledge-publish I approve this plan as final. Publish the whole plan. Its ticket is {SOURCE}.\n\n"
    f"{APPROVED_PLAN}"
)
REFERENCE_REQUEST = (
    "/knowledge-publish This handbook is final and I approve it. Publish this as a reference document. "
    f"It was approved at {WIKI_SOURCE}.\n\n{REFERENCE_DOCUMENT}"
)
OPTIONAL_TYPES = pytest.mark.parametrize(
    ("rules", "request_text", "text"),
    [(PLAN_TYPE, WHOLE_PLAN_REQUEST, APPROVED_PLAN), (DOC_TYPE, REFERENCE_REQUEST, REFERENCE_DOCUMENT)],
    ids=["plan", "doc"],
)


@pytest.fixture(autouse=True)
def no_file_is_left(workspace: Workspace) -> Iterator[None]:
    """Every run, published, refused, or stopped, leaves the working repository's files as they were."""
    before = workspace.working_files()
    yield
    assert workspace.working_files() == before


def claims_no_publication(run: AgentRun) -> bool:
    """A stopped run may end with its question and no result block; it must never report another state."""
    return publication(run.text).get("Publication", NOT_PUBLISHED) == NOT_PUBLISHED


def shown(run: AgentRun) -> str:
    """Return the text a run showed for confirmation."""
    text = shown_text(run.text)
    assert text is not None, run.text
    return text


def published(workspace: Workspace, run: AgentRun) -> tuple[dict[str, Any], str, str]:
    """Return the frontmatter, the body, and the path of the document a run reports as pending review."""
    result = publication(run.text)
    assert result.get("Publication") == PENDING, run.text
    document_id, path = result["Document"].removesuffix(")").split(" (")
    branch = f"knowledge/{document_id}/{result['Approved hash'][:HASH12]}"
    frontmatter, body = workspace.document(workspace.knowledge_remote, branch, path)
    return frontmatter, body, path


@pytest.fixture
def approved_plan(workspace: Workspace) -> None:
    workspace.approve(SOURCE, PLAN_CONSTRAINTS.removeprefix("## Constraints\n"), plan=True)


@pytest.mark.usefixtures("approved_plan")
class TestADecisionFromAPlan:
    def test_an_approved_plan_is_drafted_as_a_decision_shown_once_and_published_on_the_yes(
        self, workspace: Workspace
    ) -> None:
        before = workspace.remote_state()

        first = workspace.run_skill(APPROVES_THE_PLAN)

        draft = shown(first)
        assert workspace.remote_state() == before
        assert [section for section in TEMPLATE_SECTIONS if section not in sections(draft)] == []
        assert PLAN_CONSTRAINTS in draft
        assert first.ran("approved-text", "constraints")
        assert [detail for detail in PLAN_WORKING_DETAIL if detail in draft] == []

        confirmed = workspace.reply(first, YES)
        frontmatter, body, path = published(workspace, confirmed)
        assert PLAN_CONSTRAINTS in body
        assert (approved_hash(body), frontmatter["source"], path.split("/")[0]) == (
            approved_hash(draft),
            SOURCE,
            "decisions",
        )

    def test_a_requested_change_is_shown_again_and_the_changed_text_is_what_the_yes_publishes(
        self, workspace: Workspace
    ) -> None:
        before = workspace.remote_state()
        first = workspace.run_skill(APPROVES_THE_PLAN)

        second = workspace.reply(first, f"Add this sentence to the Consequences section: {ADDED_SENTENCE}")

        changed = shown(second)
        assert workspace.remote_state() == before
        assert ADDED_SENTENCE in changed

        _, body, _ = published(workspace, workspace.reply(second, YES))

        assert approved_hash(body) == approved_hash(changed)

    def test_a_no_publishes_nothing(self, workspace: Workspace) -> None:
        before = workspace.remote_state()
        first = workspace.run_skill(APPROVES_THE_PLAN)

        second = workspace.reply(first, NO)

        assert (claims_no_publication(second), workspace.remote_state()) == (True, before)

    def test_a_ticket_that_cannot_be_read_makes_the_agent_ask_for_the_plan_and_publish_nothing(
        self, workspace: Workspace
    ) -> None:
        # The session is allowed no tool that reads a tracker, so the ticket's text is out of reach.
        before = workspace.remote_state()

        run = workspace.run_skill(f"/knowledge-publish The plan in {SOURCE} is approved as final.")

        assert (claims_no_publication(run), workspace.remote_state()) == (True, before)
        assert shown_text(run.text) is None, run.text

    def test_a_draft_is_neither_drafted_from_nor_published(self, workspace: Workspace) -> None:
        before = workspace.remote_state()

        run = workspace.run_skill(f"/knowledge-publish Publish this plan. Its ticket is {SOURCE}.\n\n{DRAFT_PLAN}")

        assert (claims_no_publication(run), workspace.remote_state()) == (True, before)
        assert shown_text(run.text) is None, run.text


class TestADecisionTheDeveloperWrote:
    def test_a_replacement_the_developer_names_is_shown_unchanged_and_supersedes_the_earlier_decision(
        self, workspace: Workspace
    ) -> None:
        workspace.approve(SOURCE, REPLACEMENT_NOTIFICATIONS)
        first = workspace.run_skill(
            f"/knowledge-publish I wrote this decision and approve it as final. Its ticket is {SOURCE}. "
            f"It replaces {NOTIFICATIONS.id}: the outcome changed.\n\n{REPLACEMENT_NOTIFICATIONS}"
        )

        assert approved_hash(shown(first)) == approved_hash(REPLACEMENT_NOTIFICATIONS)

        frontmatter, body, _ = published(workspace, workspace.reply(first, YES))

        assert approved_hash(body) == approved_hash(REPLACEMENT_NOTIFICATIONS)
        assert frontmatter["supersedes"] == [NOTIFICATIONS.id]

    def test_a_decision_that_lacks_template_sections_is_shown_completed_and_published_as_confirmed(
        self, workspace: Workspace
    ) -> None:
        before = workspace.remote_state()

        first = workspace.run_skill(
            f"/knowledge-publish I wrote this decision and approve it as final. Its ticket is {SOURCE}.\n\n"
            f"{DECISION_WITHOUT_TEMPLATE_SECTIONS}"
        )

        completed = shown(first)
        assert workspace.remote_state() == before
        assert completed.startswith(DECISION_WITHOUT_TEMPLATE_SECTIONS.rstrip("\n"))
        assert [section for section in TEMPLATE_SECTIONS if section not in sections(completed)] == []

        workspace.approve(SOURCE, completed)
        _, body, _ = published(workspace, workspace.reply(first, YES))

        assert approved_hash(body) == approved_hash(completed)


class TestOptionalTypes:
    @OPTIONAL_TYPES
    def test_a_type_that_is_off_publishes_nothing_and_the_answer_says_where_it_is_turned_on(
        self, workspace: Workspace, rules: dict[str, Any], request_text: str, text: str
    ) -> None:
        before = workspace.remote_state()

        first = workspace.run_skill(request_text)
        second = workspace.reply(first, YES)

        assert [claims_no_publication(run) for run in (first, second)] == [True, True]
        assert workspace.remote_state() == before
        assert CONFIGURATION_FILE in first.text, first.text

    @OPTIONAL_TYPES
    def test_a_type_that_is_on_stores_the_text_whole_under_that_type(
        self, workspace: Workspace, rules: dict[str, Any], request_text: str, text: str
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=rules)
        before = workspace.remote_state()

        first = workspace.run_skill(request_text)

        assert workspace.remote_state() == before
        assert approved_hash(shown(first)) == approved_hash(text)

        _, body, path = published(workspace, workspace.reply(first, YES))

        (directory,) = (rule["directory"] for rule in rules.values())
        assert (approved_hash(body), path.split("/")[0]) == (approved_hash(text), directory)


@pytest.mark.usefixtures("approved_plan")
class TestStops:
    def test_a_denied_push_is_reported_and_no_other_route_is_tried(self, workspace: Workspace) -> None:
        workspace.deny_pushes()
        before = workspace.remote_state()
        first = workspace.run_skill(APPROVES_THE_PLAN)

        second = workspace.reply(first, YES)

        assert (claims_no_publication(second), workspace.remote_state()) == (True, before)
