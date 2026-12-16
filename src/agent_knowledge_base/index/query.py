"""Rank documents with the index: BM25 and vector legs over the filtered chunks, fused by Reciprocal Rank Fusion."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from agent_knowledge_base.index.build import Index, literal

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


def ranked(index: Index, terms: tuple[str, ...], question: str | None, filters: Filters) -> list[Hit]:
    """Return the documents either leg found, best fused score first.

    Every term feeds the BM25 leg. Only a question in plain words feeds the vector leg: a `--term` is exact,
    and the embedding of an identifier is noise that would outrank the document that holds it.
    """
    where = filters.where()
    legs = [index.table.text_search(" ".join(terms), where)]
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
    keys = sorted({_key(row) for row in index.table.scan(filters.where())}, key=lambda key: (key[1], key[0] or ""))
    return [Hit(branch, path, None, ()) for branch, path in keys]


def _documents(rows: Iterable[dict[str, Any]]) -> list[tuple[str | None, str]]:
    """Return each document once, in the order of its best chunk."""
    return list(dict.fromkeys(map(_key, rows)))


def _key(row: dict[str, Any]) -> tuple[str | None, str]:
    return row["branch"], row["file_path"]
