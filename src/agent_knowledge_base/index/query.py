"""Rank documents with the index: BM25 and vector legs over the filtered chunks, fused by Reciprocal Rank Fusion."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from agent_knowledge_base import document
from agent_knowledge_base.config import Config
from agent_knowledge_base.document import LINK_FIELDS
from agent_knowledge_base.index.build import Index, Key, literal

# The constant of Reciprocal Rank Fusion (Cormack, Clarke, and Büttcher, 2009): score = sum of 1 / (k + rank).
RRF_K = 60


@dataclass(frozen=True)
class Filters:
    """Which rows may answer. Rows on the ref are filtered by status; a pending proposal is not."""

    statuses: tuple[str, ...]
    type: str | None
    path_prefix: str | None
    project: str | None

    def where(self) -> str:
        """Return the SQL filter applied before any scoring."""
        common = []
        if self.type is not None:
            common.append(f"doc_type = {literal(self.type)}")
        if self.path_prefix is not None:
            common.append(f"starts_with(file_path, {literal(self.path_prefix)})")
        if self.project is not None:
            common.append(f"(project IS NULL OR project = {literal(self.project)})")
        statuses = ", ".join(map(literal, self.statuses))
        common.append(f"((branch IS NULL AND status IN ({statuses})) OR branch IS NOT NULL)")
        return " AND ".join(common)


@dataclass(frozen=True)
class Hit:
    """A document that answers, with its fused score and the lines of the chunks that matched."""

    branch: str | None
    path: str
    score: float | None
    lines: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Entry:
    """What the index holds about a document: enough to list it, label it, and follow its links without Git."""

    branch: str | None
    path: str
    blob: str
    type: str
    status: str
    project: str | None
    id: str | None
    title: str
    approved_hash: str | None
    links: dict[str, tuple[str, ...]]

    @property
    def name(self) -> str:
        """Return what a link to this document uses: its ID, or its path when it has none."""
        return self.id or self.path

    def labels(self, config: Config) -> list[str]:
        return document.labels(self.status, self.approved_hash, config)


@dataclass(frozen=True)
class Catalog:
    """Every indexed document, whatever its status or project: a link crosses both."""

    entries: dict[Key, Entry]

    def on_ref(self) -> list[Entry]:
        return [entry for entry in self.entries.values() if entry.branch is None]

    def resolve(self, name: str) -> Entry | None:
        """Return the document on the ref at a path, or with an ID."""
        return self.entries.get((None, name)) or self._by_id.get(name)

    def superseding(self, name: str) -> list[str]:
        """Return the documents on the ref that say they supersede one."""
        return self._superseding.get(name, [])

    @cached_property
    def _by_id(self) -> dict[str, Entry]:
        return {entry.id: entry for entry in reversed(self.on_ref()) if entry.id}

    @cached_property
    def _superseding(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for entry in self.on_ref():
            for name in entry.links["supersedes"]:
                found.setdefault(name, []).append(entry.name)
        return found


def catalog(index: Index) -> Catalog:
    entries = sorted(map(_entry, index.table.documents()), key=_order)
    return Catalog({(entry.branch, entry.path): entry for entry in entries})


def ranked(index: Index, terms: tuple[str, ...], question: str | None, filters: Filters) -> list[Hit]:
    """Return the documents either leg found, best fused score first.

    Every term feeds the BM25 leg. Only a question in plain words feeds the vector leg: a `--term` is matched
    by its words, and the embedding of an identifier is noise that would outrank the document that holds it.
    """
    where = filters.where()
    legs = [index.table.text_search(terms, where)]
    if question:
        vector = index.embed([question])[0]
        legs.append(index.table.vector_search(vector, where, index.model.min_similarity))
    scores: dict[tuple[str | None, str], float] = {}
    lines: dict[tuple[str | None, str], set[tuple[int, int]]] = {}
    for leg in legs:
        for rank, key in enumerate(_documents(leg), start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (RRF_K + rank)
        for row in leg:
            lines.setdefault(_key(row), set()).add((row["line_start"], row["line_end"]))
    order = sorted(scores, key=lambda key: (-scores[key], key[1], key[0] or ""))
    return [Hit(branch, path, scores[(branch, path)], tuple(sorted(lines[(branch, path)]))) for branch, path in order]


def listed(index: Index, filters: Filters) -> list[Hit]:
    """Return every document the filters allow, by path."""
    entries = sorted(map(_entry, index.table.documents(filters.where())), key=_order)
    return [Hit(entry.branch, entry.path, None, ()) for entry in entries]


def _documents(rows: Iterable[dict[str, Any]]) -> list[tuple[str | None, str]]:
    """Return each document once, in the order of its best chunk."""
    return list(dict.fromkeys(map(_key, rows)))


def _key(row: dict[str, Any]) -> Key:
    return row["branch"], row["file_path"]


def _entry(row: dict[str, Any]) -> Entry:
    return Entry(
        branch=row["branch"],
        path=row["file_path"],
        blob=row["blob"],
        type=row["doc_type"],
        status=row["status"],
        project=row["project"],
        id=row["doc_id"],
        title=row["title"],
        approved_hash=row["approved_hash"],
        links={field: tuple(row[field] or ()) for field in LINK_FIELDS},
    )


def _order(entry: Entry) -> tuple[str, str]:
    return entry.path, entry.branch or ""
