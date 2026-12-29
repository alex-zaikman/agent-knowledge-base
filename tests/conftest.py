"""Fixtures shared by the whole suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.corpus import write_corpus
from tests.decisions import APPROVED_DECISION, APPROVED_FILE, REFERENCE_DOCUMENT
from tests.kit import CODING_REPOSITORY, REF_BRANCH, TEST_MODEL, Workspace, build_workspace

HANDBOOK_BRANCH = "docs/on-call"
HANDBOOK_FILE = "docs/on-call.md"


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
        AKB_EMBEDDING_MODEL=embedding_model
    )
    assert workspace.run("build").returncode == 0
    return workspace


@pytest.fixture
def approved_file(workspace: Workspace) -> Path:
    """An approved decision with every template section, as a file outside every repository."""
    file = workspace.root / "scratch" / APPROVED_FILE
    file.write_text(APPROVED_DECISION)
    return file


@pytest.fixture
def handbook_pull_request(workspace: Workspace) -> int:
    """An open pull request in the coding repository that adds a reference document."""
    workspace.git(workspace.coding_remote, "branch", HANDBOOK_BRANCH, REF_BRANCH)
    workspace.commit(
        workspace.coding_remote, {HANDBOOK_FILE: REFERENCE_DOCUMENT}, "Add the on-call handbook", HANDBOOK_BRANCH
    )
    pull = workspace.peer.open_pull(
        CODING_REPOSITORY, HANDBOOK_BRANCH, REF_BRANCH, "Add the on-call handbook", "Adds the handbook."
    )
    return pull["number"]
