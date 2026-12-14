"""Load and validate `.knowledge/config.yaml`. The schema file holds every field, enumeration, and default."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from agent_knowledge_base import yamlio
from agent_knowledge_base.errors import ConfigurationError
from agent_knowledge_base.resources import schema

KNOWLEDGE_DIRECTORY = ".knowledge"
CONFIGURATION_FILE = f"{KNOWLEDGE_DIRECTORY}/config.yaml"
SUPPORTED_VERSIONS = (1,)
SECTIONS_WITH_KEY_DEFAULTS = ("lifecycle", "publish", "search")
UPGRADE_NOTE = "CHANGELOG.md of agent-knowledge-base lists the schema versions each release supports"

# Keyed by the field with the document type written as <type>.
CORRECTIONS = {
    "version": f"Set `version: 1`, or upgrade agent-knowledge-base. {UPGRADE_NOTE}",
    "documents.<type>": "Rename the type in lower case, for example `plan`",
    "documents.<type>.directory": "Give each type its own top-level directory, for example `plans`",
    "documents.<type>.template": "Add the template file, fix the path, or remove the key",
    "documents.<type>.required_metadata": "Write a YAML list, for example `[project, status]`",
    "lifecycle.statuses": "List each status once",
    "lifecycle.default_status": "Use a listed status, or add this one to `statuses`",
    "lifecycle.current": "Name at least one listed status",
    "lifecycle.historical": "Remove the unknown or duplicated status",
    "publish.strategy": "Use one of the two values",
    "search.scope": "Use one of the two values",
    "search.include_related": "Use a boolean",
    "search.max_results": "Use a positive whole number, for example `10`",
}


@dataclass(frozen=True)
class Problem:
    """One broken rule: the field, what is wrong, and how to correct it."""

    field: str
    message: str

    @property
    def suggestion(self) -> str:
        parts = self.field.split(".")
        if parts[0] == "documents" and len(parts) > 1:
            parts[1] = "<type>"
        return CORRECTIONS.get(".".join(parts[:3]), "Correct the value")

    def line(self) -> str:
        return f"Configuration error: {self.field}: {self.message}. Suggested correction: {self.suggestion}."


@dataclass(frozen=True)
class DocumentType:
    directory: str
    template: str | None
    required_metadata: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    documents: dict[str, DocumentType]
    statuses: tuple[str, ...]
    default_status: str
    current: tuple[str, ...]
    historical: tuple[str, ...]
    strategy: str
    scope: str
    include_related: bool
    max_results: int
    unknown_keys: tuple[str, ...]

    @property
    def directories(self) -> list[str]:
        return [document_type.directory for document_type in self.documents.values()]

    def type_of(self, path: str) -> str | None:
        """Return the type whose directory holds a path."""
        for name, document_type in self.documents.items():
            if PurePosixPath(path).is_relative_to(document_type.directory):
                return name
        return None


def parse(text: str, file_exists: Callable[[str], bool]) -> Config:
    """Return the configuration a text describes, or raise with every broken rule."""
    try:
        raw = yamlio.plain(yamlio.load(text))
    except yamlio.YAMLError as error:
        raise _error([Problem("version", f"the file is not valid YAML ({_one_line(error)})")]) from error
    if not isinstance(raw, dict):
        raise _error([Problem("version", "the file is not a YAML mapping")])
    problems = _version_problems(raw) or _schema_problems(raw)
    if problems:
        raise _error(problems)
    merged = _with_defaults(raw)
    problems = _document_problems(merged["documents"], file_exists) + _lifecycle_problems(merged["lifecycle"])
    if problems:
        raise _error(problems)
    return Config(
        documents={
            name: DocumentType(
                directory=_normal(entry["directory"]),
                template=entry.get("template"),
                required_metadata=tuple(entry.get("required_metadata", ())),
            )
            for name, entry in merged["documents"].items()
        },
        statuses=tuple(merged["lifecycle"]["statuses"]),
        default_status=merged["lifecycle"]["default_status"],
        current=tuple(merged["lifecycle"]["current"]),
        historical=tuple(merged["lifecycle"]["historical"]),
        strategy=merged["publish"]["strategy"],
        scope=merged["search"]["scope"],
        include_related=merged["search"]["include_related"],
        max_results=merged["search"]["max_results"],
        unknown_keys=tuple(_unknown_keys(raw, schema("config-v1"), "")),
    )


def _error(problems: list[Problem]) -> ConfigurationError:
    first = problems[0]
    return ConfigurationError(
        "\n".join(problem.line() for problem in problems), field=first.field, suggestion=first.suggestion
    )


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())


def _version_problems(raw: dict[str, Any]) -> list[Problem]:
    version = raw.get("version")
    supported = ", ".join(str(version) for version in SUPPORTED_VERSIONS)
    if version is None:
        return [Problem("version", f"the key is missing; this release supports schema version {supported}")]
    if version not in SUPPORTED_VERSIONS or isinstance(version, bool):
        return [Problem("version", f"{version} is not supported; this release supports schema version {supported}")]
    return []


def _schema_problems(raw: dict[str, Any]) -> list[Problem]:
    errors = sorted(Draft202012Validator(schema("config-v1")).iter_errors(raw), key=lambda error: list(error.absolute_path))
    return [Problem(_field(error), _reason(error)) for error in errors]


def _field(error: ValidationError) -> str:
    path = [str(part) for part in error.absolute_path]
    if error.validator == "required":
        path.append(next(name for name in error.validator_value if name not in error.instance))
    if error.validator == "pattern" and len(path) == 1:
        # A propertyNames failure: the instance is the offending key itself.
        path.append(error.instance)
    return ".".join(path[:3])


def _reason(error: ValidationError) -> str:
    if error.validator == "required":
        return "the key is missing"
    return error.message.rstrip(".")


def _with_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    """Fill absent keys. `documents` is replaced as a whole; the other sections key by key."""
    properties = schema("config-v1")["properties"]
    merged = {"documents": raw.get("documents", properties["documents"]["default"])}
    for section in SECTIONS_WITH_KEY_DEFAULTS:
        given = raw.get(section, {})
        merged[section] = {
            key: given.get(key, rule["default"]) for key, rule in properties[section]["properties"].items()
        }
    return merged


def _normal(directory: str) -> str:
    return PurePosixPath(directory).as_posix()


def _document_problems(documents: dict[str, Any], file_exists: Callable[[str], bool]) -> list[Problem]:
    problems = []
    seen: dict[str, PurePosixPath] = {}
    for name, entry in documents.items():
        field = f"documents.{name}"
        directory = PurePosixPath(entry["directory"])
        if directory.is_absolute() or ".." in directory.parts or directory == PurePosixPath("."):
            problems.append(Problem(f"{field}.directory", "it must be a relative path with no `..` segment"))
        elif directory.is_relative_to(KNOWLEDGE_DIRECTORY):
            problems.append(Problem(f"{field}.directory", f"it must be outside `{KNOWLEDGE_DIRECTORY}`"))
        else:
            for other, taken in seen.items():
                if directory.is_relative_to(taken) or taken.is_relative_to(directory):
                    problems.append(Problem(f"{field}.directory", f"it overlaps the directory of `{other}`"))
            seen[name] = directory
        template = entry.get("template")
        if template is not None:
            path = PurePosixPath(KNOWLEDGE_DIRECTORY) / template
            if PurePosixPath(template).is_absolute() or ".." in path.parts:
                problems.append(Problem(f"{field}.template", f"it must be a path under `{KNOWLEDGE_DIRECTORY}/`"))
            elif not file_exists(path.as_posix()):
                problems.append(Problem(f"{field}.template", f"`{path}` does not exist"))
    return problems


def _lifecycle_problems(lifecycle: dict[str, Any]) -> list[Problem]:
    statuses = lifecycle["statuses"]
    problems = []
    if lifecycle["default_status"] not in statuses:
        problems.append(Problem("lifecycle.default_status", f"`{lifecycle['default_status']}` is not in `statuses`"))
    unknown = [status for status in lifecycle["current"] if status not in statuses]
    if unknown:
        problems.append(Problem("lifecycle.current", f"`{unknown[0]}` is not in `statuses`"))
    unknown = [status for status in lifecycle["historical"] if status not in statuses]
    if unknown:
        problems.append(Problem("lifecycle.historical", f"`{unknown[0]}` is not in `statuses`"))
    both = [status for status in lifecycle["historical"] if status in lifecycle["current"]]
    if both:
        problems.append(Problem("lifecycle.historical", f"`{both[0]}` is also in `current`"))
    return problems


def _unknown_keys(value: Any, rule: dict[str, Any], prefix: str) -> list[str]:
    """Return the keys the schema does not name. They are reported and ignored."""
    if not isinstance(value, dict):
        return []
    known = rule.get("properties", {})
    extra = rule.get("additionalProperties")
    unknown = []
    for key, item in value.items():
        if key in known:
            unknown += _unknown_keys(item, known[key], f"{prefix}{key}.")
        elif isinstance(extra, dict):
            unknown += _unknown_keys(item, extra, f"{prefix}{key}.")
        else:
            unknown.append(f"{prefix}{key}")
    return unknown
