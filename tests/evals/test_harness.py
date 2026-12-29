"""What every other paid test assumes of a headless run: its tool calls are reported, and a second turn continues it.

Run this module first. `tests/kit.py` says which switch to set when one of these fails.
"""

from __future__ import annotations

import pytest

from tests.kit import Workspace

pytestmark = pytest.mark.agent_eval

WORD = "heliotrope"


def test_a_run_reports_the_commands_it_ran(workspace: Workspace) -> None:
    run = workspace.run_skill("Run `agent-knowledge-base list` once, then tell me how many documents it listed.")

    assert run.ran("list"), run.tool_calls


def test_a_second_turn_with_resume_sees_the_first(workspace: Workspace) -> None:
    first = workspace.run_skill(f"Remember this word: {WORD}. Answer only: ok.")

    second = workspace.run_skill("Which word did I ask you to remember?", resume=first.session)

    assert WORD in second.text.lower(), second.text
