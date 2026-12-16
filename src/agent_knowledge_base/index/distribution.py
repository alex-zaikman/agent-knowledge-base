"""The index CI publishes: start from it where a build would start from empty, and prune the old ones.

A published index is a GitHub Actions artifact of the knowledge repository. Only one built by a run on that
repository's own default branch is used: anyone who can put a workflow there can already change the documents.
"""

from __future__ import annotations

import json
import tempfile
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path

from agent_knowledge_base import pullrequests
from agent_knowledge_base.config import Config
from agent_knowledge_base.connection import DEFAULT_HOST, Knowledge
from agent_knowledge_base.errors import IndexRefusedError
from agent_knowledge_base.index import build
from agent_knowledge_base.pullrequests import HostError

INDEX_ARTIFACT = "agent-knowledge-base-index"
KEPT_ARTIFACTS = 2
# GitHub's largest page: fewer calls when artifacts of other branches have piled up.
ARTIFACTS_PER_PAGE = 100
METADATA_TIMEOUT_SECONDS = 15
DOWNLOAD_TIMEOUT_SECONDS = 300
# `GH_HOST` must not send these calls to another host than the remote that was checked.
ON_HOST = ("--hostname", DEFAULT_HOST)
ARCHIVE_FILE = "index.zip"


@dataclass(frozen=True)
class Artifact:
    id: int
    created_at: str


def refreshed(
    knowledge: Knowledge, config: Config, archive: Path | None = None, keep_versions: timedelta = build.CLEANUP_AFTER
) -> build.Index:
    """Refresh the index, starting from a published one where the build would otherwise start from empty.

    With `archive`, that file is the published index, and one that cannot be used is an error. Otherwise the
    newest one on GitHub is tried, and failing to get it only costs time: the report says why in a sentence.
    """
    outcome = _from_archive(knowledge, config, archive) if archive else _from_github(knowledge, config)
    index = build.refresh(knowledge, config, keep_versions)
    return replace(index, report=replace(index.report, published_index=outcome))


def trusted(repository: str) -> list[Artifact]:
    """Return the index artifacts built by runs on the repository's own default branch, newest first."""
    # One artifact a line. GitHub lists them in no promised order, so every page is read.
    listing = _api(
        "--paginate",
        f"repos/{repository}/actions/artifacts?name={INDEX_ARTIFACT}&per_page={ARTIFACTS_PER_PAGE}",
        "--jq",
        ".artifacts[]",
    )
    try:
        entries = [json.loads(line) for line in listing.splitlines()]
        candidates = [entry for entry in entries if entry["workflow_run"] and not entry["expired"]]
        if not candidates:
            return []
        default_branch = _api(f"repos/{repository}", "--jq", ".default_branch")
        own = [
            Artifact(entry["id"], entry["created_at"])
            for entry in candidates
            if entry["workflow_run"]["head_branch"] == default_branch
            and entry["workflow_run"]["head_repository_id"] == entry["workflow_run"]["repository_id"]
        ]
    except (ValueError, KeyError, TypeError) as error:
        raise HostError("GitHub's list of artifacts could not be read") from error
    return sorted(own, key=lambda artifact: artifact.created_at, reverse=True)


def prune(repository: str) -> int:
    """Delete every trusted index artifact but the newest few, and return how many went.

    The one before the newest stays, so a download that began before this build finished still completes.
    """
    old = trusted(repository)[KEPT_ARTIFACTS:]
    for artifact in old:
        _api("--method", "DELETE", f"repos/{repository}/actions/artifacts/{artifact.id}")
    return len(old)


def _api(*arguments: str) -> str:
    return pullrequests.gh("api", *ON_HOST, *arguments, timeout=METADATA_TIMEOUT_SECONDS)


def _from_archive(knowledge: Knowledge, config: Config, archive: Path) -> str:
    try:
        revision = _installed(knowledge, config, archive)
    except (OSError, zipfile.BadZipFile, IndexRefusedError) as error:
        raise IndexRefusedError(f"{archive} cannot be used: {error}") from error
    return _started_from(archive.name, revision)


def _from_github(knowledge: Knowledge, config: Config) -> str | None:
    if not (knowledge.on_github and build.starts_empty(knowledge, config)):
        return None
    repository = knowledge.remote.name
    # Only what GitHub or the archive can cause. A disk that fails here would fail the build too.
    try:
        newest = trusted(repository)[:1]
        if not newest:
            return "No index is published for this repository yet."
        with _scratch(knowledge) as scratch:
            archive = scratch / ARCHIVE_FILE
            pullrequests.download(
                "api",
                *ON_HOST,
                f"repos/{repository}/actions/artifacts/{newest[0].id}/zip",
                target=archive,
                timeout=DOWNLOAD_TIMEOUT_SECONDS,
            )
            revision = _installed(knowledge, config, archive)
    except (HostError, IndexRefusedError, zipfile.BadZipFile) as error:
        return f"The published index was not used: {_first_line(error)}."
    return _started_from(f"the index published {newest[0].created_at}", revision)


def _installed(knowledge: Knowledge, config: Config, archive: Path) -> str | None:
    with _scratch(knowledge) as extracted, zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extracted)
        return build.install(knowledge, config, extracted)


@contextmanager
def _scratch(knowledge: Knowledge) -> Iterator[Path]:
    """Yield a temporary directory on the index's own filesystem, so installing from it is a rename."""
    root = knowledge.settings.cache_root
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as directory:
        yield Path(directory)


def _first_line(error: Exception) -> str:
    """Return what went wrong as part of a sentence. `gh` explains at length."""
    return str(error).strip().splitlines()[0].rstrip(".")


def _started_from(what: str, revision: str | None) -> str:
    if revision is None:
        return f"The local index was already usable, so {what} was not needed."
    return f"Started from {what}, built at commit {revision}."
