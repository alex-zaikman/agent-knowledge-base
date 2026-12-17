"""Fixtures shared by the whole suite."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.corpus import write_corpus
from tests.kit import CODING_REPOSITORY, CONNECTION_FILE, REF_BRANCH, TEST_MODEL, Workspace, build_workspace, connection
from tests.paths import SAMPLE_COLLECTION
from tests.plans import APPROVED_PLAN, PLAN_FILE

PLANNING_BRANCH = "plan/cache-manifests"
PLANNING_FILE = "docs/plans/cache-manifests.md"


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
def plan(workspace: Workspace) -> Path:
    """An approved plan with every template section, as a file in the coding repository."""
    file = workspace.coding / PLAN_FILE
    file.write_text(APPROVED_PLAN)
    return file


@pytest.fixture
def same_repository(workspace: Workspace) -> Workspace:
    """The coding repository holds the knowledge itself and is connected with `repository: .`."""
    shutil.copytree(SAMPLE_COLLECTION, workspace.coding, dirs_exist_ok=True)
    (workspace.coding / CONNECTION_FILE).write_text(connection("."))
    workspace.git(workspace.coding, "add", "--all")
    workspace.git(workspace.coding, "commit", "--quiet", "-m", "Keep the knowledge in this repository")
    workspace.git(workspace.coding, "push", "--quiet", "origin", f"HEAD:refs/heads/{REF_BRANCH}")
    return workspace


@pytest.fixture
def planning_pull_request(workspace: Workspace) -> int:
    """An open pull request in the coding repository that adds a plan."""
    workspace.git(workspace.coding_remote, "branch", PLANNING_BRANCH, REF_BRANCH)
    workspace.commit(
        workspace.coding_remote, {PLANNING_FILE: APPROVED_PLAN}, "Plan the manifest cache", PLANNING_BRANCH
    )
    pull = workspace.peer.open_pull(
        CODING_REPOSITORY, PLANNING_BRANCH, REF_BRANCH, "Plan the manifest cache", "Adds the plan."
    )
    return pull["number"]
