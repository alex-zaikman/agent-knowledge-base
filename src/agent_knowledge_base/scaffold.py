"""`init`: create what is missing in the working tree, and never overwrite a file."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from typing import Any

from agent_knowledge_base import config, document, resources, yamlio
from agent_knowledge_base.connection import CONNECTION_FILE, refuse_working_repository
from agent_knowledge_base.errors import ConfigurationError, DocumentError, KnowledgeError
from agent_knowledge_base.git import Git, GitError

SKILL_NAMES = ("knowledge-publish", "knowledge-search")
SKILL_DIRECTORIES = (".claude/skills", ".agents/skills")
SKILLS_LOCK = "skills-lock.json"
# Pinned because the lock file format has changed between versions of the CLI.
SKILLS_CLI = "skills@1.10.1"
SOURCE_REPOSITORY = "alex-zaikman/agent-knowledge-base"
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")
WORKFLOW_HEADING = "## Knowledge base"
INDEX_WORKFLOW = ".github/workflows/knowledge.yml"
KEEP_FILE = ".gitkeep"
CREATED, KEPT, DIFFERS, CONFLICT = "created", "kept", "kept, differs from the starter", "conflict"


@dataclass(frozen=True)
class OptionalType:
    """A document type `init` defines on request: its flag, what it keeps, and its rules in the configuration."""

    flag: str
    keeps: str
    rules: dict[str, Any]


# A type is on when the configuration defines it; these are off in the starter.
OPTIONAL_TYPES = {
    "plan": OptionalType(
        "--with-plans", "whole plans", {"directory": "plans", "required_metadata": ["project", "issue", "status"]}
    ),
    "doc": OptionalType("--with-docs", "reference documents", {"directory": "docs"}),
}


@dataclass
class Summary:
    """What `init` did, file by file, and what it counted."""

    files: list[tuple[str, str]] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    documents: int | None = None
    without_status: int | None = None
    without_approval: int | None = None


def root_of(directory: Path) -> Path:
    try:
        return Path(Git(directory).out("rev-parse", "--show-toplevel"))
    except GitError as error:
        raise KnowledgeError(
            f"{directory} is not inside a Git repository", suggestion="Run `git init` first"
        ) from error


def scaffold(root: Path, summary: Summary, optional_types: Sequence[str] = ()) -> None:
    """Create the missing starter files and document directories of a knowledge repository.

    A configuration that is created also defines the optional types asked for.
    """
    files = {f"{config.KNOWLEDGE_DIRECTORY}/{name}": content for name, content in resources.starter_files().items()}
    files[config.CONFIGURATION_FILE] = _with_types(files[config.CONFIGURATION_FILE], optional_types)
    for path, content in files.items():
        _create(root, path, content, summary)
    _create(
        root, INDEX_WORKFLOW, resources.caller_workflow(SOURCE_REPOSITORY, version(resources.DISTRIBUTION)), summary
    )
    try:
        text = (root / config.CONFIGURATION_FILE).read_text(encoding="utf-8")
        loaded = config.parse(text, lambda path: (root / path).is_file())
    except ConfigurationError as error:
        summary.files[0] = (config.CONFIGURATION_FILE, CONFLICT)
        summary.conflicts.append(str(error))
        return
    for directory in loaded.directories:
        if not (root / directory).is_dir():
            _create(root, f"{directory}/{KEEP_FILE}", "", summary)
    for name in optional_types:
        if name not in loaded.documents:
            summary.notes.append(
                f"Not turned on: `{name}`. `{config.CONFIGURATION_FILE}` was already there, "
                "so add the type under `documents` by hand."
            )
    _count_documents(root, loaded, summary)


def _with_types(configuration: str, optional_types: Sequence[str]) -> str:
    """Return the starter configuration with some optional types defined after its own."""
    if not optional_types:
        return configuration
    loaded = yamlio.load(configuration)
    for name in optional_types:
        rules = yamlio.mapping()
        for key, value in OPTIONAL_TYPES[name].rules.items():
            rules[key] = yamlio.flow_list(value) if isinstance(value, list) else value
        loaded["documents"][name] = rules
    return yamlio.dump(loaded)


def connect(root: Path, repository: str, project: str, ref: str | None, summary: Summary) -> None:
    """Write the connection file, add the workflow instructions once, and report on the skills."""
    refuse_working_repository(root, repository)
    wanted = {"repository": repository, "project": project} | ({"ref": ref} if ref else {})
    file = root / CONNECTION_FILE
    if file.exists():
        try:
            existing = yamlio.plain(yamlio.load(file.read_text(encoding="utf-8")))
        except yamlio.YAMLError:
            existing = None
        if existing == wanted:
            summary.files.append((CONNECTION_FILE, KEPT))
        else:
            summary.files.append((CONNECTION_FILE, CONFLICT))
            summary.conflicts.append(
                f"`{CONNECTION_FILE}` exists and names something else ({existing}). "
                "Suggested correction: edit the file by hand if the new values are right."
            )
    else:
        _create(root, CONNECTION_FILE, "".join(f"{key}: {value}\n" for key, value in wanted.items()), summary)
    _add_workflow_instructions(root, summary)
    _report_skills(root, summary)


def _create(root: Path, path: str, content: str, summary: Summary) -> None:
    """Write a file only if nothing is there. Exclusive creation keeps a file that appears meanwhile."""
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8", newline="") as file:
            file.write(content)
    except FileExistsError:
        same = target.is_file() and target.read_text(encoding="utf-8") == content
        summary.files.append((path, KEPT if same else DIFFERS))
        return
    summary.files.append((path, CREATED))


def _add_workflow_instructions(root: Path, summary: Summary) -> None:
    existing = [name for name in INSTRUCTION_FILES if (root / name).is_file()]
    if any(WORKFLOW_HEADING in (root / name).read_text(encoding="utf-8") for name in existing):
        summary.notes.append("Workflow instructions: already present")
        return
    name = existing[0] if existing else INSTRUCTION_FILES[0]
    before = (root / name).read_text(encoding="utf-8") if existing else ""
    separator = "" if not before else "\n" if before.endswith("\n") else "\n\n"
    (root / name).write_text(before + separator + resources.workflow_instructions(), encoding="utf-8")
    summary.notes.append(f"Workflow instructions: added to {name}")


def skills_install_command() -> str:
    """Return the command that installs the skills of this release."""
    skills = " ".join(f"--skill {name}" for name in SKILL_NAMES)
    return f"npx {SKILLS_CLI} add {SOURCE_REPOSITORY}@v{version(resources.DISTRIBUTION)} {skills} -a claude-code -a universal -y"


def package_install_command(extra: str | None = None) -> str:
    """Return the command that installs this release of the package, with an optional extra."""
    name = f"{resources.DISTRIBUTION}[{extra}]" if extra else resources.DISTRIBUTION
    return f'uv tool install --force "{name}=={version(resources.DISTRIBUTION)}"'


def _report_skills(root: Path, summary: Summary) -> None:
    locked = {}
    if (root / SKILLS_LOCK).is_file():
        locked = json.loads((root / SKILLS_LOCK).read_text(encoding="utf-8")).get("skills", {})
    missing = [
        name
        for name in SKILL_NAMES
        if name not in locked and not any((root / directory / name).is_dir() for directory in SKILL_DIRECTORIES)
    ]
    if missing:
        summary.notes.append(
            f"Skills: {', '.join(missing)} not installed. Install them with:\n  {skills_install_command()}"
        )
    else:
        summary.notes.append("Skills: already installed")


def _count_documents(root: Path, loaded: config.Config, summary: Summary) -> None:
    """Count the working tree's documents and those with no explicit status or no approval record."""
    summary.documents = summary.without_status = summary.without_approval = 0
    for name, document_type in loaded.documents.items():
        for file in sorted((root / document_type.directory).rglob(f"*{config.DOCUMENT_SUFFIX}")):
            summary.documents += 1
            try:
                meta = document.parse(file.name, name, file.read_text(encoding="utf-8"), loaded).meta
            except DocumentError:
                continue
            summary.without_status += "status" not in meta
            summary.without_approval += "approved_hash" not in meta
