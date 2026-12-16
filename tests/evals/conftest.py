"""Agent runs search with the real embedding model, as a developer's machine does."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from tests.kit import REAL_MODEL, Workspace, build_workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    built = build_workspace(tmp_path)
    return dataclasses.replace(built, env=built.env | {"AKB_EMBEDDING_MODEL": REAL_MODEL})
