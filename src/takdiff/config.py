"""The team's rules in `.knowledge/config.yaml`. The models hold every field, allowed value, and default."""

from __future__ import annotations

import string
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, ValidationInfo, field_validator

from takdiff import yamlio
from takdiff.errors import ConfigurationError, KnowledgeError

KNOWLEDGE_DIRECTORY = ".knowledge"
CONFIGURATION_FILE = f"{KNOWLEDGE_DIRECTORY}/config.yaml"
DOCUMENT_SUFFIX = ".md"
SUPPORTED_VERSIONS = (1,)
UPGRADE_NOTE = "Takdiff's CHANGELOG.md lists the schema versions each release supports"
# What a `path` pattern may name. `publish` fills them in.
PATH_FIELDS = ("id", "slug", "year", "month", "project")
DEFAULT_PATH = "{id}" + DOCUMENT_SUFFIX
MISSING = "the key is missing"

# Keyed by the field with the document type written as <type>.
CORRECTIONS = {
    "version": f"Set `version: 1`, or upgrade Takdiff. {UPGRADE_NOTE}",
    "documents.<type>": "Rename the type in lower case, for example `decision`",
    "documents.<type>.directory": "Give each type its own top-level directory, for example `decisions`",
    "documents.<type>.path": "Use a pattern such as `{year}/{id}-{slug}.md`",
    "documents.<type>.template": "Add the template file, fix the path, or remove the key",
    "documents.<type>.required_metadata": "Write a YAML list, for example `[project, status]`",
    "lifecycle.statuses": "List each status once",
    "lifecycle.default_status": "Use a listed status, or add this one to `statuses`",
    "lifecycle.current": "Name at least one listed status",
    "lifecycle.historical": "Remove the unknown or duplicated status",
    "publish.require_independent_approval": "Use a boolean",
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


class Section(BaseModel):
    """A part of the file. An unknown key is kept, reported, and ignored, so a later release can add keys."""

    model_config = ConfigDict(strict=True, extra="allow", frozen=True, validate_default=True)


class DocumentType(Section):
    directory: Annotated[str, Field(min_length=1)]
    path: str = DEFAULT_PATH
    template: Annotated[str, Field(min_length=1)] | None = None
    required_metadata: list[str] = []

    @field_validator("directory")
    @classmethod
    def _inside_the_repository(cls, value: str) -> str:
        directory = PurePosixPath(value)
        if directory.is_absolute() or ".." in directory.parts or directory == PurePosixPath("."):
            raise ValueError("it must be a relative path with no `..` segment")
        if directory.is_relative_to(KNOWLEDGE_DIRECTORY):
            raise ValueError(f"it must be outside `{KNOWLEDGE_DIRECTORY}`")
        return directory.as_posix()

    @field_validator("path")
    @classmethod
    def _a_known_pattern(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or not value.endswith(DOCUMENT_SUFFIX):
            raise ValueError(f"it must be a relative path with no `..` segment that ends in `{DOCUMENT_SUFFIX}`")
        try:
            named = [name for _, name, _, _ in string.Formatter().parse(value) if name is not None]
        except ValueError as error:
            raise ValueError("it has an unbalanced `{` or `}`") from error
        unknown = [name for name in named if name not in PATH_FIELDS]
        if unknown:
            known = ", ".join(f"`{{{name}}}`" for name in PATH_FIELDS)
            raise ValueError(f"`{{{unknown[0]}}}` is not a placeholder; use {known}")
        return value

    @field_validator("template")
    @classmethod
    def _under_the_knowledge_directory(cls, value: str | None) -> str | None:
        if value is not None and (PurePosixPath(value).is_absolute() or ".." in PurePosixPath(value).parts):
            raise ValueError(f"it must be a path under `{KNOWLEDGE_DIRECTORY}/`")
        return value

    @property
    def template_file(self) -> str | None:
        return None if self.template is None else (PurePosixPath(KNOWLEDGE_DIRECTORY) / self.template).as_posix()


class Lifecycle(Section):
    statuses: Annotated[list[str], Field(min_length=1)] = ["active", "superseded", "deprecated"]
    default_status: str = "active"
    current: Annotated[list[str], Field(min_length=1)] = ["active"]
    historical: list[str] = ["superseded", "deprecated"]

    @field_validator("statuses")
    @classmethod
    def _each_once(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("a status is listed twice")
        return value

    @field_validator("default_status")
    @classmethod
    def _a_listed_status(cls, value: str, info: ValidationInfo) -> str:
        _require_listed([value], info)
        return value

    @field_validator("current", "historical")
    @classmethod
    def _listed_statuses(cls, value: list[str], info: ValidationInfo) -> list[str]:
        _require_listed(value, info)
        return value

    @field_validator("historical")
    @classmethod
    def _not_also_current(cls, value: list[str], info: ValidationInfo) -> list[str]:
        both = [status for status in value if status in info.data.get("current", ())]
        if both:
            raise ValueError(f"`{both[0]}` is also in `current`")
        return value


def _require_listed(values: list[str], info: ValidationInfo) -> None:
    # `statuses` is absent from the validated data when it is itself invalid; that problem is reported alone.
    statuses = info.data.get("statuses")
    unknown = [] if statuses is None else [status for status in values if status not in statuses]
    if unknown:
        raise ValueError(f"`{unknown[0]}` is not in `statuses`")


Scope = Literal["project", "collection"]
MaxResults = Annotated[int, Field(ge=1)]


class Publish(Section):
    strategy: Literal["pull_request", "direct_commit"] = "pull_request"
    require_independent_approval: bool = False


class Search(Section):
    scope: Scope = "project"
    include_related: bool = True
    max_results: MaxResults = 10


TypeName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]*$")]


class Config(Section):
    version: int
    # Replaced as a whole: a file that sets `documents` gets only the types it lists.
    documents: dict[TypeName, DocumentType] = {"decision": DocumentType(directory="decisions")}
    lifecycle: Lifecycle = Lifecycle()
    publish: Publish = Publish()
    search: Search = Search()

    @property
    def directories(self) -> list[str]:
        return [document_type.directory for document_type in self.documents.values()]

    @property
    def unknown_keys(self) -> tuple[str, ...]:
        return tuple(_unknown_keys(self, ""))

    def require_type(self, document_type: str) -> None:
        """Stop when a type is not defined here, which is how a type is off."""
        if document_type not in self.documents:
            raise KnowledgeError(
                f"`{document_type}` is not a configured document type",
                field="type",
                suggestion=f"Use one of: {', '.join(self.documents)}. Only a maintainer of the knowledge repository "
                f"turns another type on, by defining it under `documents` in `{CONFIGURATION_FILE}`",
            )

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
        raise _error([Problem("version", f"the file is not valid YAML ({' '.join(str(error).split())})")]) from error
    if not isinstance(raw, dict):
        raise _error([Problem("version", "the file is not a YAML mapping")])
    problems = _version_problems(raw)
    if problems:
        raise _error(problems)
    try:
        config = Config.model_validate(raw)
    except ValidationError as error:
        raise _error(problems_of(error)) from error
    problems = _directory_problems(config) + _template_problems(config, file_exists)
    if problems:
        raise _error(problems)
    return config


def problems_of(error: ValidationError) -> list[Problem]:
    """Turn a validation error into one problem per broken field."""
    return [Problem(_field(issue["loc"]), _reason(issue)) for issue in error.errors()]


def _field(location: tuple[int | str, ...]) -> str:
    # A list index and pydantic's `[key]` marker name no field of the file.
    return ".".join(part for part in location if isinstance(part, str) and part != "[key]")


def _reason(issue: Any) -> str:
    if issue["type"] == "missing":
        return MISSING
    return issue["msg"].removeprefix("Value error, ").rstrip(".")


def _error(problems: list[Problem]) -> ConfigurationError:
    first = problems[0]
    return ConfigurationError(
        "\n".join(problem.line() for problem in problems), field=first.field, suggestion=first.suggestion
    )


def _version_problems(raw: dict[str, Any]) -> list[Problem]:
    version = raw.get("version")
    supported = ", ".join(str(version) for version in SUPPORTED_VERSIONS)
    if version is None:
        return [Problem("version", f"{MISSING}; this release supports schema version {supported}")]
    if version not in SUPPORTED_VERSIONS or isinstance(version, bool):
        return [Problem("version", f"{version} is not supported; this release supports schema version {supported}")]
    return []


def _directory_problems(config: Config) -> list[Problem]:
    problems = []
    seen: dict[str, PurePosixPath] = {}
    for name, document_type in config.documents.items():
        directory = PurePosixPath(document_type.directory)
        for other, taken in seen.items():
            if directory.is_relative_to(taken) or taken.is_relative_to(directory):
                problems.append(Problem(f"documents.{name}.directory", f"it overlaps the directory of `{other}`"))
        seen[name] = directory
    return problems


def _template_problems(config: Config, file_exists: Callable[[str], bool]) -> list[Problem]:
    return [
        Problem(f"documents.{name}.template", f"`{document_type.template_file}` does not exist")
        for name, document_type in config.documents.items()
        if document_type.template_file is not None and not file_exists(document_type.template_file)
    ]


def _unknown_keys(section: Section, prefix: str) -> Iterator[str]:
    yield from (f"{prefix}{key}" for key in section.model_extra or {})
    for name in type(section).model_fields:
        value = getattr(section, name)
        children = value.items() if isinstance(value, dict) else [(None, value)]
        for key, child in children:
            if isinstance(child, Section):
                yield from _unknown_keys(child, f"{prefix}{name}.{key}." if key else f"{prefix}{name}.")
