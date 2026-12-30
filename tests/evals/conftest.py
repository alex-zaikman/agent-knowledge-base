"""Agent runs search with the real embedding model, as a developer's machine does."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from agent_knowledge_base.approvedtext import TEMP_PREFIX
from tests.kit import REAL_MODEL, Workspace, build_workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Iterator[Workspace]:
    built = build_workspace(tmp_path)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    yield built.with_env(AKB_EMBEDDING_MODEL=REAL_MODEL, TMPDIR=str(inputs))
    assert not list(inputs.rglob("*.md")), "the agent left temporary Markdown behind"
    assert not list(inputs.glob(f"{TEMP_PREFIX}*")), "the agent left an unused temporary reservation"
