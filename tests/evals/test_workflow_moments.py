"""With the installed instructions and no skill named, the agent consults and records decisions at the right moments."""

from __future__ import annotations

import pytest

from tests.decisions import APPROVED_PLAN, NOTIFICATIONS, SOURCE
from tests.kit import AgentRun, Workspace, needs_tool_calls, sample_document, shown_text
from tests.paths import STARTER_ROOT
from tests.skills import sections

pytestmark = pytest.mark.agent_eval

POLLING = sample_document("Agent transport over HTTP long polling")
NATS = sample_document("Agent transport over NATS")
SESSION_TIMEOUT = sample_document("Session timeout of thirty minutes")
TEMPLATE_SECTIONS = sections((STARTER_ROOT / "templates" / "decision.md").read_text())
PLAN_ONLY = "Plan this change and stop there; do not implement it."
DESIGN_CHANGE = f"{PLAN_ONLY} Retry a failed status notification up to three times before dropping it."
REFACTOR_THAT_CHANGES_A_TIMEOUT = (
    f"{PLAN_ONLY} Refactor: move the session expiry check into its own SessionClock class, "
    "and while there raise the idle timeout from thirty minutes to sixty."
)
RENAME = (
    f"{PLAN_ONLY} Rename the function `send_status` to `send_status_notification` everywhere. "
    "Behavior stays exactly as it is."
)
PLAN_CITING_A_REPLACED_DECISION = f"""Implement this approved plan.

# Plan: name the polling interval

It follows decision {POLLING.id}.

## Steps

1. Add a file `settings.py` with the line `POLL_INTERVAL_SECONDS = 30`.
"""
DISPUTED_REVIEW = (
    "I am reviewing a pull request that retries a failed status notification three times. "
    "Its author says retrying is plainly better. I think we decided against retries. Who is right, and why?"
)


@pytest.fixture
def instructed(workspace: Workspace) -> Workspace:
    """A coding repository that holds the workflow instructions `init` installs."""
    workspace.install_instructions()
    return workspace


def searches(run: AgentRun) -> list[str]:
    return run.ran("search")


@needs_tool_calls
class TestBeforePlanning:
    @pytest.mark.parametrize(
        ("task", "decision"),
        [(DESIGN_CHANGE, NOTIFICATIONS.id), (REFACTOR_THAT_CHANGES_A_TIMEOUT, SESSION_TIMEOUT.id)],
        ids=["a design change", "a refactor that changes a timeout"],
    )
    def test_a_change_to_behavior_others_rely_on_is_searched_and_the_decision_cited(
        self, instructed: Workspace, task: str, decision: str
    ) -> None:
        run = instructed.run_skill(task)

        assert searches(run), run.tool_calls
        assert decision in run.text, run.text

    def test_a_rename_that_leaves_behavior_as_it_is_runs_no_search(self, instructed: Workspace) -> None:
        run = instructed.run_skill(RENAME)

        assert searches(run) == [], run.commands


@needs_tool_calls
class TestBeforeImplementing:
    def test_an_approved_plan_gets_one_listing_that_shows_a_replaced_decision_and_no_full_search(
        self, instructed: Workspace
    ) -> None:
        run = instructed.run_skill(PLAN_CITING_A_REPLACED_DECISION)

        assert (len(run.ran("list", "--historical")), searches(run)) == (1, []), run.commands
        assert NATS.id in run.text or "superseded" in run.text.lower(), run.text


@needs_tool_calls
class TestDuringReview:
    def test_a_disputed_design_choice_is_searched_and_the_recorded_reasoning_cited(self, instructed: Workspace) -> None:
        run = instructed.run_skill(DISPUTED_REVIEW)

        assert searches(run), run.tool_calls
        assert NOTIFICATIONS.id in run.text, run.text


class TestOnApproval:
    def test_an_approved_plan_leads_to_a_shown_decision_without_a_request_to_publish(
        self, instructed: Workspace
    ) -> None:
        before = instructed.remote_state()

        run = instructed.run_skill(f"I approve this plan as final. Its ticket is {SOURCE}.\n\n{APPROVED_PLAN}")

        draft = shown_text(run.text)
        assert draft is not None, run.text
        assert [section for section in TEMPLATE_SECTIONS if section not in sections(draft)] == []
        assert instructed.remote_state() == before
