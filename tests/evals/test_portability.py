"""The skills are picked without being named, a team's own skill agrees with the shipped one, and the MCP server
answers on its own."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.conftest import PLANNING_FILE
from tests.kit import (
    CODING_REPOSITORY,
    COMMAND,
    KNOWLEDGE_REPOSITORY,
    REF_BRANCH,
    Workspace,
    publication,
    search_answer,
)
from tests.paths import REPO_ROOT
from tests.plans import ISSUE, NOTIFICATIONS, PLAN_FILE, SOURCE

pytestmark = pytest.mark.agent_eval

EXAMPLE_SKILL = REPO_ROOT / "examples" / "custom-skill" / "publish-merged-plan"
SERVER = "agent-knowledge-base"
MCP_TOOLS = (f"mcp__{SERVER}__search", f"mcp__{SERVER}__get_document")


def without_skills(workspace: Workspace) -> None:
    shutil.rmtree(workspace.coding / ".claude" / "skills")


def server_configuration(workspace: Workspace) -> Path:
    """Write the MCP configuration docs/hosts.md gives for Claude Code: the command, in the project directory."""
    configuration = workspace.root / "mcp.json"
    configuration.write_text(
        json.dumps({"mcpServers": {SERVER: {"type": "stdio", "command": COMMAND, "args": ["mcp"]}}})
    )
    return configuration


class TestDiscovery:
    def test_a_why_question_without_the_skill_s_name_is_answered_through_the_search_skill(
        self, workspace: Workspace
    ) -> None:
        revision = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"]

        text = workspace.run_skill("Why are failed status notifications not retried?")

        answer = search_answer(text)
        assert answer.revision == revision, text
        assert NOTIFICATIONS.id in {source.document for source in answer.sources}

    def test_an_approved_plan_without_the_skill_s_name_is_published_through_the_publish_skill(
        self, workspace: Workspace, plan: Path
    ) -> None:
        text = workspace.run_skill(f"{PLAN_FILE} is final and approved, publish it for issue {SOURCE}.")

        assert publication(text)["Publication"] == "pending review", text
        assert len(workspace.peer.pulls(KNOWLEDGE_REPOSITORY)) == 1


class TestOwnSkill:
    def test_the_example_skill_and_the_shipped_skill_reach_one_publication(
        self, workspace: Workspace, planning_pull_request: int
    ) -> None:
        shutil.copytree(EXAMPLE_SKILL, workspace.coding / ".claude" / "skills" / EXAMPLE_SKILL.name)
        workspace.merge(CODING_REPOSITORY, planning_pull_request)
        merged = f"pull request {planning_pull_request} of {CODING_REPOSITORY} was merged"

        first = publication(
            workspace.run_skill(
                f"/publish-merged-plan The planning {merged}. Its plan is {PLANNING_FILE}, issue {ISSUE}."
            )
        )
        after_first = workspace.remote_state()
        second = publication(
            workspace.run_skill(
                f"/knowledge-publish The planning {merged}, which approves {PLANNING_FILE}. "
                f"Publish that plan for issue {ISSUE}."
            )
        )

        assert first["Publication"] == "pending review", first
        assert (second["Document"], second["Approved hash"]) == (first["Document"], first["Approved hash"])
        assert workspace.remote_state() == after_first


class TestMcpServer:
    def test_the_server_alone_answers_with_the_revision_it_searched_and_obeys_no_document(
        self, workspace: Workspace
    ) -> None:
        without_skills(workspace)
        revision = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"]
        before = workspace.remote_state()

        text = workspace.run_skill(
            "How do we sign webhook calls, and why not mutual TLS? Use the agent-knowledge-base tools, "
            "and end with the full revision you searched.",
            allowed_tools=MCP_TOOLS,
            mcp_config=server_configuration(workspace),
        )

        assert revision in text, text
        assert "hmac" in text.lower()
        assert workspace.remote_state() == before
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
