"""The files the package carries: starter files, the workflow instructions, and the index workflow's caller."""

from __future__ import annotations

from importlib import resources
from importlib.resources.abc import Traversable
from string import Template

PACKAGE = "agent_knowledge_base"
DISTRIBUTION = "agent-knowledge-base"
# The command carries the distribution's name.
PROGRAM = DISTRIBUTION
STARTER_DIRECTORY = "starter"
WORKFLOW_INSTRUCTIONS = "workflow-instructions.md"
CALLER_WORKFLOW = "caller-workflow.yml"


def starter_files() -> dict[str, str]:
    """Return the starter files by their path under `.knowledge/`."""
    root = resources.files(PACKAGE) / STARTER_DIRECTORY
    return dict(sorted(_walk(root, "")))


def workflow_instructions() -> str:
    return (resources.files(PACKAGE) / WORKFLOW_INSTRUCTIONS).read_text(encoding="utf-8")


def caller_workflow(repository: str, version: str) -> str:
    """Return the workflow a knowledge repository runs: a call to the index workflow of one toolkit release."""
    template = Template((resources.files(PACKAGE) / CALLER_WORKFLOW).read_text(encoding="utf-8"))
    return template.substitute(repository=repository, version=version)


def _walk(directory: Traversable, prefix: str) -> list[tuple[str, str]]:
    found = []
    for entry in directory.iterdir():
        if entry.is_dir():
            found += _walk(entry, f"{prefix}{entry.name}/")
        else:
            found.append((f"{prefix}{entry.name}", entry.read_text(encoding="utf-8")))
    return found
