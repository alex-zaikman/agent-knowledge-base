"""What an operator sets per machine or per run: the connection, the cache, and search preferences.

Each value comes from an `AKB_` environment variable, else from `.knowledge.yaml`. The team's rules are not
here: they are read only from the knowledge repository, so no caller can relax them.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any

from pydantic import AfterValidator, Field, StringConstraints, ValidationError
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from agent_knowledge_base.config import MaxResults, Scope, problems_of
from agent_knowledge_base.errors import ConnectionFileError
from agent_knowledge_base.index.engine import DEFAULT_MODEL, MODELS, ModelSpec

ENVIRONMENT_PREFIX = "AKB_"
CONNECTION_FILE = ".knowledge.yaml"
CACHE_NAME = "agent-knowledge-base"
SEARCH_PREFIX = "search_"

NonEmpty = Annotated[str, Field(min_length=1)]
ProjectName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]+$")]


def _a_supported_model(name: str) -> str:
    if name not in MODELS:
        raise ValueError(f"is not a supported model; use one of: {', '.join(MODELS)}")
    return name


ModelName = Annotated[str, AfterValidator(_a_supported_model)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENVIRONMENT_PREFIX, extra="ignore", frozen=True)

    repository: NonEmpty | None = None
    project: ProjectName | None = None
    ref: NonEmpty | None = None
    cache_dir: Path | None = None
    search_scope: Scope | None = None
    search_include_related: bool | None = None
    search_max_results: MaxResults | None = None
    embedding_model: ModelName = DEFAULT_MODEL

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # The environment wins over the connection file, which arrives as keyword arguments.
        return env_settings, init_settings

    @property
    def search_overrides(self) -> dict[str, Any]:
        """Return the search preferences that were set, keyed as `search` in the configuration keys them."""
        chosen = self.model_dump(exclude_none=True)
        return {
            name.removeprefix(SEARCH_PREFIX): value for name, value in chosen.items() if name.startswith(SEARCH_PREFIX)
        }

    @property
    def model(self) -> ModelSpec:
        return MODELS[self.embedding_model]

    @property
    def cache_root(self) -> Path:
        """Return the directory that holds the knowledge clones and the scratch worktrees."""
        if self.cache_dir is not None:
            return self.cache_dir
        return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / CACHE_NAME


def variable(field: str) -> str:
    """Return the environment variable that sets a field."""
    return f"{ENVIRONMENT_PREFIX}{field.upper()}"


def source_of(field: str) -> str:
    """Return where a field's value comes from, for a person reading the effective settings."""
    return variable(field) if variable(field) in os.environ else CONNECTION_FILE


def load(file_values: dict[str, Any] | None = None) -> Settings:
    """Return the settings in effect, or raise naming the variable or the file key that is wrong."""
    try:
        return Settings(**(file_values or {}))
    except ValidationError as error:
        problem = problems_of(error)[0]
        origin = source_of(problem.field)
        where = origin if origin != CONNECTION_FILE else f"`{CONNECTION_FILE}`: {problem.field}"
        raise ConnectionFileError(
            f"{where}: {problem.message}", field=problem.field, suggestion="Correct the value, or remove it"
        ) from error
