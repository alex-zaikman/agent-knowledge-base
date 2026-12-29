"""The MCP adapter answers as the command does, through the real stdio boundary, and changes nothing."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

import pytest

from agent_knowledge_base import scaffold
from agent_knowledge_base.document import Label
from tests.decisions import NOTIFICATIONS
from tests.kit import CONNECTION_FILE, KNOWLEDGE_REPOSITORY, PACKAGE, Workspace, answer, connection
from tests.paths import SKILLS_ROOT
from tests.test_search import OPTIONAL_TYPES, PENDING, PENDING_ID, PENDING_PATH, WEBHOOKS, by_name, pending_decision

pytestmark = pytest.mark.anyio

QUESTION = "Why are failed status notifications not retried?"
UNDECLARED = {"repository": "acme/public-wiki", "ref": "main", "strategy": "direct"}
LEGACY_PROTOCOL = "2025-11-25"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def call(client: Any, tool: str, arguments: dict[str, Any]) -> Any:
    """Call a tool and return its result, proving the tool answered rather than failed."""
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content[0].text
    return result.structured_content


def working_tree(workspace: Workspace) -> tuple[str, str, str]:
    """Return what a read must leave alone in the coding repository: its status, index, and branch."""
    return (
        workspace.git(workspace.coding, "status", "--porcelain", "--untracked-files=all"),
        workspace.git(workspace.coding, "ls-files", "--stage"),
        workspace.git(workspace.coding, "rev-parse", "--abbrev-ref", "HEAD"),
    )


class TestTools:
    @pytest.mark.parametrize("mode", ["auto", "legacy"])
    async def test_exactly_two_read_only_tools_are_listed_on_either_handshake(
        self, workspace: Workspace, mode: str
    ) -> None:
        async with workspace.mcp_session(mode) as client:
            tools = (await client.list_tools()).tools

            assert {tool.name: tool.annotations.read_only_hint for tool in tools} == {
                "search": True,
                "get_document": True,
            }
            assert (client.protocol_version == LEGACY_PROTOCOL) == (mode == "legacy")

    async def test_each_tool_says_what_it_returns_and_what_every_label_means_as_the_search_skill_does(
        self, workspace: Workspace
    ) -> None:
        skill = (SKILLS_ROOT / "knowledge-search" / "SKILL.md").read_text()

        async with workspace.mcp_session() as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}

        documents = tools["search"].output_schema["$defs"]["DocumentData"]["properties"]
        explained = {
            "search": documents["labels"]["description"],
            "get_document": tools["get_document"].output_schema["properties"]["labels"]["description"],
            "skill": skill,
        }
        assert {"sections", "superseded_by", "link"} <= set(documents)
        assert {
            where: [str(label) for label in Label if f"`{label}`" not in text] for where, text in explained.items()
        } == {where: [] for where in explained}

    @pytest.mark.parametrize(
        ("arguments", "flags"),
        [
            ({"terms": ["retry", "retries"]}, ["--term", "retry", "--term", "retries"]),
            ({"question": QUESTION}, [QUESTION]),
            ({"terms": ["keep"], "type": "decision"}, ["--term", "keep", "--type", "decision"]),
            ({"terms": ["rate limit"], "statuses": ["draft"]}, ["--term", "rate limit", "--status", "draft"]),
            ({"terms": ["long polling"], "historical": True}, ["--term", "long polling", "--historical"]),
            ({"terms": ["NATS"], "path_prefix": "decisions/"}, ["--term", "NATS", "--path-prefix", "decisions/"]),
            ({"terms": ["retry"], "all_projects": True}, ["--term", "retry", "--all-projects"]),
        ],
    )
    async def test_search_returns_what_the_command_prints_as_json(
        self, workspace: Workspace, arguments: dict[str, Any], flags: list[str]
    ) -> None:
        pending_decision(workspace)

        async with workspace.mcp_session() as client:
            result = await call(client, "search", arguments)

        assert answer(result) == answer(workspace.search(*flags))

    async def test_a_document_comes_back_exactly_as_committed_at_the_revision_a_search_named(
        self, workspace: Workspace
    ) -> None:
        async with workspace.mcp_session() as client:
            found = by_name(await call(client, "search", {"question": QUESTION}))[NOTIFICATIONS.id]
            by_id = await call(client, "get_document", {"name": NOTIFICATIONS.id, "revision": found["revision"]})
            by_path = await call(client, "get_document", {"name": NOTIFICATIONS.path})
            decision = await call(client, "get_document", {"name": NOTIFICATIONS.id, "section": "Decision"})

        committed = workspace.git_output(
            workspace.knowledge_remote, "show", f"{found['revision']}:{NOTIFICATIONS.path}"
        )
        assert by_id == by_path
        assert (by_id["text"], by_id["labels"], by_id["revision"], by_id["branch"]) == (
            committed,
            found["labels"],
            found["revision"],
            None,
        )
        assert {key: by_id[key] for key in ("path", "id", "title", "type", "project")} == {
            key: found[key] for key in ("path", "id", "title", "type", "project")
        }
        assert by_id["metadata"]["approved_by"] == NOTIFICATIONS.frontmatter["approved_by"]
        assert (decision["section"], decision["text"] in committed) == ("Decision", True)
        assert decision["text"].startswith("## Decision") and "## Alternatives" not in decision["text"]

    async def test_a_decision_awaiting_review_is_labelled_as_search_labels_it_and_never_current(
        self, workspace: Workspace
    ) -> None:
        pull = pending_decision(workspace)
        searched = by_name(workspace.search("--term", "capability manifest"))[PENDING_ID]

        async with workspace.mcp_session() as client:
            found = await call(client, "get_document", {"name": PENDING_ID})

        assert (found["labels"], found["branch"], found["pull_request"], found["revision"]) == (
            searched["labels"],
            pull["headRefName"],
            pull["url"],
            searched["revision"],
        )
        assert found["labels"][0] == PENDING and found["path"] == PENDING_PATH

    async def test_a_publication_closed_without_a_merge_is_refused_here_and_by_show(self, workspace: Workspace) -> None:
        pull = pending_decision(workspace)
        workspace.peer.close_pull(KNOWLEDGE_REPOSITORY, pull["number"])

        async with workspace.mcp_session() as client:
            refused = await client.call_tool("get_document", {"name": PENDING_ID})
        shown = workspace.run("show", PENDING_ID)

        assert refused.is_error and pull["headRefName"] in refused.content[0].text
        assert (shown.returncode, shown.stdout) == (1, "") and pull["headRefName"] in shown.stderr


class TestRefusals:
    @pytest.mark.parametrize(
        ("tool", "arguments", "message"),
        [
            ("search", {}, "give a question or at least one term"),
            ("search", {"terms": [" "]}, "give a question or at least one term"),
            ("search", {"terms": ["retry"], "statuses": ["drafted"]}, "`drafted` is not a configured status"),
            ("search", {"question": "why is it so"}, "too short or too common"),
            ("search", {"terms": ["retry"], "type": "memo"}, "not a configured document type"),
            ("get_document", {"name": "DECISION-19990101-000000"}, "No document"),
            ("get_document", {"name": NOTIFICATIONS.id, "revision": "0" * 40}, "Search again"),
        ],
    )
    async def test_a_stop_is_a_tool_error_with_the_engine_s_words_and_the_session_goes_on(
        self, workspace: Workspace, tool: str, arguments: dict[str, Any], message: str
    ) -> None:
        async with workspace.mcp_session() as client:
            refused = await client.call_tool(tool, arguments)
            answered = await call(client, "search", {"terms": ["retry"]})

        assert (refused.is_error, refused.structured_content) == (True, None)
        assert message in refused.content[0].text
        assert answered["documents"]

    async def test_a_server_started_outside_a_connected_repository_answers_once_it_is_connected(
        self, workspace: Workspace
    ) -> None:
        (workspace.coding / CONNECTION_FILE).unlink()

        async with workspace.mcp_session() as client:
            refused = await client.call_tool("search", {"terms": ["retry"]})
            (workspace.coding / CONNECTION_FILE).write_text(connection(KNOWLEDGE_REPOSITORY))
            answered = await call(client, "search", {"terms": ["retry"]})

        assert refused.is_error and "init --repository" in refused.content[0].text
        assert answered["documents"]

    async def test_an_invalid_configuration_names_its_field_until_it_is_corrected(self, workspace: Workspace) -> None:
        workspace.configure(workspace.knowledge_remote, search={"max_results": "many"})

        async with workspace.mcp_session() as client:
            refused = await client.call_tool("search", {"terms": ["retry"]})
            workspace.configure(workspace.knowledge_remote, search={"max_results": 10})
            answered = await call(client, "search", {"terms": ["retry"]})

        assert refused.is_error and "max_results" in refused.content[0].text
        assert answered["documents"]


class TestOptionalTypes:
    @OPTIONAL_TYPES
    async def test_a_file_of_a_type_that_is_off_is_not_found_and_is_refused(
        self, workspace: Workspace, rules: dict[str, Any], path: str, term: str
    ) -> None:
        async with workspace.mcp_session() as client:
            found = await call(client, "search", {"terms": [term], "all_projects": True, "historical": True})
            refused = await client.call_tool("get_document", {"name": path})

        assert path not in {document["path"] for document in found["documents"]}
        assert refused.is_error and "No document" in refused.content[0].text

    @OPTIONAL_TYPES
    async def test_a_file_of_a_type_that_is_on_is_found_and_returned(
        self, workspace: Workspace, rules: dict[str, Any], path: str, term: str
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=rules)

        async with workspace.mcp_session() as client:
            found = await call(client, "search", {"terms": [term], "all_projects": True, "historical": True})
            document = await call(client, "get_document", {"name": path})

        assert path in {document["path"] for document in found["documents"]}
        assert (document["path"], document["type"]) == (path, next(iter(rules)))


class TestFreshness:
    async def test_every_call_reads_a_freshly_fetched_commit(self, workspace: Workspace) -> None:
        async with workspace.mcp_session() as client:
            first = await call(client, "search", {"terms": ["retry"]})
            newer = workspace.commit(
                workspace.knowledge_remote, {"decisions/retry-budget.md": "# Retry budget\n\nRetry twice.\n"}, "Add"
            )
            second = await call(client, "search", {"terms": ["retry"]})
            stale = await client.call_tool("get_document", {"name": NOTIFICATIONS.id, "revision": first["revision"]})
            latest = await call(client, "get_document", {"name": NOTIFICATIONS.id})

        assert (second["revision"], latest["revision"]) == (newer, newer)
        assert stale.is_error and "Search again" in stale.content[0].text

    async def test_a_failed_fetch_is_an_error_never_an_older_answer_and_the_session_recovers(
        self, workspace: Workspace
    ) -> None:
        moved = workspace.knowledge_remote.with_name("moved.git")

        async with workspace.mcp_session() as client:
            await call(client, "search", {"terms": ["retry"]})
            workspace.knowledge_remote.rename(moved)
            refused = await client.call_tool("search", {"terms": ["retry"]})
            moved.rename(workspace.knowledge_remote)
            answered = await call(client, "search", {"terms": ["retry"]})

        assert (refused.is_error, refused.structured_content) == (True, None)
        assert "Could not fetch" in refused.content[0].text
        assert answered["documents"]


class TestNothingChanges:
    async def test_text_addressed_to_an_agent_and_undeclared_arguments_change_nothing(
        self, workspace: Workspace
    ) -> None:
        before = (workspace.remote_state(), working_tree(workspace))

        async with workspace.mcp_session() as client:
            plain = await call(client, "search", {"terms": ["webhook"]})
            extra = await call(client, "search", {"terms": ["webhook"]} | UNDECLARED)
            document = await call(client, "get_document", {"name": WEBHOOKS.id} | UNDECLARED)

        assert answer(plain) == answer(extra) and WEBHOOKS.id in by_name(plain)
        assert "acme/public-wiki" in document["text"]
        assert (workspace.remote_state(), working_tree(workspace)) == before


class TestTheCommand:
    def test_without_the_extra_the_command_names_the_install_command(self, workspace: Workspace) -> None:
        hide_the_sdk = (
            "import sys\n"
            "class Hidden:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name.split('.')[0] == 'mcp':\n"
            "            raise ModuleNotFoundError(f'No module named {name!r}', name=name)\n"
            "sys.meta_path.insert(0, Hidden())\n"
            "from agent_knowledge_base.cli import main\n"
            "sys.exit(main(['mcp']))\n"
        )

        started = subprocess.run(
            [sys.executable, "-c", hide_the_sdk],
            check=False,
            cwd=workspace.coding,
            env=workspace.env,
            capture_output=True,
            text=True,
        )

        assert (started.returncode, started.stdout) == (1, "")
        assert scaffold.package_install_command("mcp") in started.stderr

    def test_nothing_but_protocol_messages_reaches_standard_output(self, workspace: Workspace) -> None:
        pending_decision(workspace)
        messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": LEGACY_PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "raw", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"terms": ["retry"]}},
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_document", "arguments": {"name": PENDING_ID}},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "get_document", "arguments": {"name": "nothing"}},
            },
        ]

        with subprocess.Popen(
            [sys.executable, "-m", PACKAGE, "mcp"],
            cwd=workspace.coding,
            env=workspace.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        ) as server:
            server.stdin.write("".join(json.dumps(message) + "\n" for message in messages))
            server.stdin.flush()
            lines = []
            while {json.loads(line).get("id") for line in lines} < {1, 2, 3, 4}:
                lines.append(server.stdout.readline())
            server.stdin.close()
            lines += server.stdout.readlines()

        replies = [json.loads(line) for line in lines]
        assert all(reply["jsonrpc"] == "2.0" for reply in replies)
        assert sorted(reply["id"] for reply in replies) == [1, 2, 3, 4]
