"""Reconcile the local index with the fetched commit and the open publication branches.

A build compares the (branch, path, blob) rows the index holds with those the sources hold, deletes what no
longer matches, and embeds only what is new. Any starting point is valid: an empty index, an old one, or one
left half-written by an interrupted build, or one built elsewhere and installed here.
"""

from __future__ import annotations

import fcntl
import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from agent_knowledge_base import document
from agent_knowledge_base.collection import Collection, PublicationBranch, publication_branches
from agent_knowledge_base.config import DOCUMENT_SUFFIX, Config
from agent_knowledge_base.connection import Knowledge, clone_directory
from agent_knowledge_base.document import LINK_FIELDS, Document
from agent_knowledge_base.errors import DocumentError, IndexRefusedError
from agent_knowledge_base.index import chunking, engine

INDEX_DIRECTORY = "index"
MANIFEST_FILE = "manifest.json"
LOCK_FILE = "lock"
# How long a superseded table version stays on disk. A search in another process queries after the lock is
# released, so the version it opened must outlive it.
CLEANUP_AFTER = timedelta(hours=1)
# For a build nothing else reads: an index about to be uploaded carries no history.
LATEST_ONLY = timedelta(0)

Key = tuple[str | None, str]


@dataclass(frozen=True)
class Source:
    """One document to index: on the ref when `branch` is None, else the one a publication branch proposes."""

    branch: str | None
    path: str
    blob: str


@dataclass(frozen=True)
class Pending:
    branch: PublicationBranch
    document: Document


@dataclass(frozen=True)
class Report:
    """What a refresh did."""

    revision: str
    rebuilt: str | None
    embedded: int
    removed: int
    invalid: tuple[tuple[str, str], ...]
    # What became of the published index, when this refresh would otherwise have started from empty.
    published_index: str | None = None


@dataclass(frozen=True)
class Index:
    """The refreshed index, the model it was built with, and the pending documents it holds."""

    table: engine.Table
    model: engine.ModelSpec
    embed: engine.Embed
    report: Report
    pending: dict[str, Pending]


def directory_of(knowledge: Knowledge) -> Path:
    return clone_directory(knowledge.settings.cache_root / INDEX_DIRECTORY, knowledge.remote)


def starts_empty(knowledge: Knowledge, config: Config) -> bool:
    """Return whether a refresh would build the index from empty."""
    identity = _identity(config, knowledge.settings.model)
    return _identity_change(directory_of(knowledge), identity) is not None


def install(knowledge: Knowledge, config: Config, source: Path) -> str | None:
    """Put an index built elsewhere in place of one that would be built from empty, and return its commit.

    `source` holds a manifest and a table, and is consumed. An index that can be reconciled is kept, and None
    returned: another process may have built it since the caller looked.
    """
    directory = directory_of(knowledge)
    identity = _identity(config, knowledge.settings.model)
    manifest = _accepted(source, identity, knowledge.remote.name)
    with _locked(directory):
        if _identity_change(directory, identity) is None:
            return None
        # Without a manifest the next refresh starts over, so an interruption below leaves nothing half-trusted.
        (directory / MANIFEST_FILE).unlink(missing_ok=True)
        shutil.rmtree(directory / engine.TABLE_DIRECTORY, ignore_errors=True)
        (source / engine.TABLE_DIRECTORY).rename(directory / engine.TABLE_DIRECTORY)
        (directory / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2))
    return manifest["revision"]


def _accepted(source: Path, identity: dict[str, Any], repository: str) -> dict[str, Any]:
    """Return the manifest of an index built elsewhere, or raise saying why it cannot be used here."""
    try:
        manifest = json.loads((source / MANIFEST_FILE).read_text())
        built_for, recorded, _ = str(manifest["repository"]), manifest["identity"], manifest["revision"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise IndexRefusedError("it holds no readable index manifest") from error
    if not (source / engine.TABLE_DIRECTORY).is_dir():
        raise IndexRefusedError("it holds no index table")
    # GitHub treats owner and repository names without regard to case.
    if built_for.lower() != repository.lower():
        raise IndexRefusedError(f"it indexes {built_for}, not {repository}")
    changed = _changed(recorded, identity)
    if changed:
        raise IndexRefusedError(f"it was built with another {', '.join(changed)}")
    return manifest


def refresh(knowledge: Knowledge, config: Config, keep_versions: timedelta = CLEANUP_AFTER) -> Index:
    """Bring the index to the fetched commit and the open publication branches, and return it."""
    directory = directory_of(knowledge)
    model = knowledge.settings.model
    identity = _identity(config, model)
    with _locked(directory):
        rebuilt = _identity_change(directory, identity)
        table = engine.Table.open(directory, fresh=rebuilt is not None)
        pending = _pending(knowledge, config)
        wanted = _sources(knowledge, config, pending)
        present = table.keys()
        stale = [key for key, blob in present.items() if wanted.get(key) != blob]
        new = [
            Source(branch, path, blob) for (branch, path), blob in wanted.items() if present.get((branch, path)) != blob
        ]
        embed = engine.embedder(model)
        for where in _deletions(stale):
            table.delete(where)
        rows, invalid = _rows(knowledge, config, new, embed)
        table.add(rows)
        if stale or rows:
            table.optimize(keep_versions)
        _write_manifest(directory, identity, knowledge)
    report = Report(
        knowledge.base, rebuilt, len({(row["branch"], row["file_path"]) for row in rows}), len(stale), tuple(invalid)
    )
    return Index(table=table, model=model, embed=embed, report=report, pending=pending)


def _identity(config: Config, model: engine.ModelSpec) -> dict[str, Any]:
    """Return everything that changes what the rows hold. Any difference means a build from empty."""
    return {
        "format": engine.INDEX_FORMAT,
        "engine": engine.version(),
        "embedding": engine.embedding_version(),
        "model": model.name,
        "model_revision": model.revision,
        "dimensions": engine.DIMENSIONS,
        "chunk_characters": chunking.MAX_CHARACTERS,
        "documents": {name: kind.directory for name, kind in config.documents.items()},
        "default_status": config.lifecycle.default_status,
        "statuses": config.lifecycle.statuses,  # validation: a document may become invalid
    }


def _identity_change(directory: Path, identity: dict[str, Any]) -> str | None:
    """Return why the index must be built from empty, or None when it can be reconciled."""
    try:
        recorded = json.loads((directory / MANIFEST_FILE).read_text())["identity"]
    except FileNotFoundError:
        return "no index yet"
    except (ValueError, KeyError, TypeError):
        return "the manifest is unreadable"
    changed = _changed(recorded, identity)
    return f"{', '.join(changed)} changed" if changed else None


def _changed(recorded: Any, identity: dict[str, Any]) -> list[str]:
    """Return the parts of the identity an index was not built with."""
    if not isinstance(recorded, dict):
        return list(identity)
    return [name for name in identity if recorded.get(name) != identity[name]]


def _write_manifest(directory: Path, identity: dict[str, Any], knowledge: Knowledge) -> None:
    manifest = {"identity": identity, "revision": knowledge.base, "repository": knowledge.remote.name}
    (directory / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2))


@contextmanager
def _locked(directory: Path) -> Iterator[None]:
    """Serialize refreshes of one index across processes."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / LOCK_FILE).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _pending(knowledge: Knowledge, config: Config) -> dict[str, Pending]:
    collection = Collection(knowledge.git, knowledge.base, config)
    pending = {}
    for branch in publication_branches(knowledge.git):
        proposed = collection.unmerged(branch)
        if proposed is not None:
            pending[branch.name] = Pending(branch, proposed)
    return pending


def _sources(knowledge: Knowledge, config: Config, pending: dict[str, Pending]) -> dict[Key, str]:
    """Return the blob of every document to index, keyed by (branch, path)."""
    listing = knowledge.git.lines("ls-tree", "-r", knowledge.base, "--", *config.directories)
    wanted: dict[Key, str] = {}
    for line in listing:
        meta, path = line.split("\t", 1)
        if path.endswith(DOCUMENT_SUFFIX) and config.type_of(path):
            wanted[(None, path)] = meta.split()[2]
    for name, proposal in pending.items():
        path = proposal.document.path
        wanted[(name, path)] = knowledge.git.out("rev-parse", f"{proposal.branch.commit}:{path}")
    return wanted


def _deletions(stale: list[Key]) -> list[str]:
    """Return one delete filter per branch for the stale rows."""
    by_branch: dict[str | None, list[str]] = {}
    for branch, path in stale:
        by_branch.setdefault(branch, []).append(path)
    return [
        f"{_branch_is(branch)} AND file_path IN ({', '.join(map(literal, paths))})"
        for branch, paths in by_branch.items()
    ]


def _branch_is(branch: str | None) -> str:
    return "branch IS NULL" if branch is None else f"branch = {literal(branch)}"


def literal(value: str) -> str:
    """Return a SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _rows(
    knowledge: Knowledge, config: Config, sources: list[Source], embed: engine.Embed
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Parse, chunk, and embed the new sources. An invalid document is reported and never indexed."""
    texts = knowledge.git.blobs([source.blob for source in sources])
    pieces: list[tuple[Source, Document, chunking.Chunk]] = []
    invalid = []
    for source in sources:
        try:
            text = texts[source.blob].decode("utf-8")
            parsed = document.parse(source.path, config.type_of(source.path) or "", text, config)
        except (UnicodeDecodeError, DocumentError) as error:
            if source.branch is None:
                invalid.append((source.path, str(error)))
            continue
        pieces += [(source, parsed, chunk) for chunk in chunking.chunks(parsed)]
    vectors = embed([chunk.text for _, _, chunk in pieces]) if pieces else []
    rows = [
        {
            "branch": source.branch,
            "file_path": source.path,
            "blob": source.blob,
            "doc_type": parsed.type,
            "status": parsed.status(config),
            "project": parsed.project,
            "doc_id": parsed.id,
            "title": parsed.title,
            "approved_hash": parsed.approved_hash,
            **{field: parsed.links(field) for field in LINK_FIELDS},
            "header": chunk.header,
            "line_start": chunk.line_start,
            "line_end": chunk.line_end,
            "text": chunk.text,
            "vector": vector,
        }
        for (source, parsed, chunk), vector in zip(pieces, vectors, strict=True)
    ]
    return rows, invalid
