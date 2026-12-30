"""The skills are picked without being named, and the MCP server answers on its own."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.decisions import APPROVED_PLAN, NOTIFICATIONS, PLAN_CONSTRAINTS, SOURCE
from tests.kit import COMMAND, KNOWLEDGE_REPOSITORY, REF_BRANCH, Workspace, publication, search_answer

pytestmark = pytest.mark.agent_eval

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

        text = workspace.run_skill("Why are failed status notifications not retried?").text

        answer = search_answer(text)
        assert answer.revision == revision, text
        assert NOTIFICATIONS.id in {source.document for source in answer.sources}

    def test_an_approved_plan_without_the_skill_s_name_is_recorded_through_the_publish_skill(
        self, workspace: Workspace
    ) -> None:
        workspace.approve(SOURCE, PLAN_CONSTRAINTS.removeprefix("## Constraints\n"), plan=True)
        first = workspace.run_skill(f"I approve this plan as final. Its ticket is {SOURCE}.\n\n{APPROVED_PLAN}")

        text = workspace.reply(first, "Yes, publish exactly this.").text

        assert publication(text)["Publication"] == "pending review", text
        assert len(workspace.peer.pulls(KNOWLEDGE_REPOSITORY)) == 1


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
        ).text

        assert revision in text, text
        assert "hmac" in text.lower()
        assert workspace.remote_state() == before
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
