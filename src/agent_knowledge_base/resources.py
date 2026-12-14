"""The files the package carries: schemas, starter files, and the workflow instructions."""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Any

PACKAGE = "agent_knowledge_base"
STARTER_DIRECTORY = "starter"
WORKFLOW_INSTRUCTIONS = "workflow-instructions.md"


@cache
def schema(name: str) -> dict[str, Any]:
    return json.loads((resources.files(PACKAGE) / "schema" / f"{name}.json").read_text(encoding="utf-8"))


def starter_files() -> dict[str, str]:
    """Return the starter files by their path under `.knowledge/`."""
    root = resources.files(PACKAGE) / STARTER_DIRECTORY
    return dict(sorted(_walk(root, "")))


def workflow_instructions() -> str:
    return (resources.files(PACKAGE) / WORKFLOW_INSTRUCTIONS).read_text(encoding="utf-8")


def _walk(directory: Traversable, prefix: str) -> list[tuple[str, str]]:
    found = []
    for entry in directory.iterdir():
        if entry.is_dir():
            found += _walk(entry, f"{prefix}{entry.name}/")
        else:
            found.append((f"{prefix}{entry.name}", entry.read_text(encoding="utf-8")))
    return found
