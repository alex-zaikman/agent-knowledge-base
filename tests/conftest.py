"""Fixtures shared by the whole suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.corpus import write_corpus
from tests.decisions import APPROVED_DECISION, APPROVED_FILE, SOURCE
from tests.kit import TEST_MODEL, Workspace, build_workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """A coding repository connected to a separate knowledge repository holding the sample collection."""
    return build_workspace(tmp_path)


@pytest.fixture
def embedding_model() -> str:
    """The model a workspace searches with. A module that measures the real model overrides this."""
    return TEST_MODEL


@pytest.fixture
def corpus_workspace(tmp_path: Path, embedding_model: str) -> Workspace:
    """A coding repository connected to the generated corpus, its index already built."""
    write_corpus(tmp_path / "corpus")
    (tmp_path / "workspace").mkdir()
    workspace = build_workspace(tmp_path / "workspace", tmp_path / "corpus").with_env(
        TAKDIFF_EMBEDDING_MODEL=embedding_model
    )
    assert workspace.run("build").returncode == 0
    return workspace


@pytest.fixture
def approved_file(workspace: Workspace) -> Path:
    """An approved decision with every template section, as a file outside every repository."""
    workspace.approve(SOURCE, APPROVED_DECISION)
    file = workspace.root / "scratch" / APPROVED_FILE
    file.write_text(APPROVED_DECISION)
    return file
