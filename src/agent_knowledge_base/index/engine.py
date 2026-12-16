"""The search engine: one LanceDB table of chunks, and the embedding models. The only importer of either library.

The imports are deferred to the calls, so commands that never search start without loading them.
"""

from __future__ import annotations

import functools
import hashlib
import math
import re
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from importlib.metadata import version as installed_version
from pathlib import Path
from typing import Any

from agent_knowledge_base.errors import ModelUnavailableError
from agent_knowledge_base.resources import PROGRAM

INDEX_FORMAT = 2
TABLE = "chunks"
# Where LanceDB keeps the table inside the index directory.
TABLE_DIRECTORY = f"{TABLE}.lance"
EMBEDDING_RUNTIME = "fastembed"
TEXT_COLUMN = "text"
DIMENSIONS = 384
WORD = re.compile(r"\w+")

Embed = Callable[[list[str]], list[list[float]]]


@dataclass(frozen=True)
class ModelSpec:
    """An embedding model. A vector match counts only from `min_similarity` (cosine) up."""

    name: str
    repository: str | None
    revision: str
    min_similarity: float
    size: str


# Measured on the sample collection: related passages scored 0.34 to 0.57, unrelated ones below 0.05.
MINILM = ModelSpec(
    name="sentence-transformers/all-MiniLM-L6-v2",
    repository="Qdrant/all-MiniLM-L6-v2-onnx",
    revision="d13954661f83248295ba75c1ed411eef3b7b936e",
    min_similarity=0.3,
    size="90 MB",
)
# A word-hashing embedder: no download, so the deterministic tests and offline checks can run the real engine.
HASHED_WORDS = ModelSpec(name="hashed-words", repository=None, revision="1", min_similarity=0.25, size="none")
MODELS = {spec.name: spec for spec in (MINILM, HASHED_WORDS)}
DEFAULT_MODEL = MINILM.name


def version() -> str:
    import lancedb

    return lancedb.__version__


def embedding_version() -> str:
    """Return the version of the code that pools and normalizes the model's output into vectors."""
    return installed_version(EMBEDDING_RUNTIME)


def provision(spec: ModelSpec) -> None:
    """Download the model now, so no later search has to."""
    if spec.repository is not None:
        _model_files(spec)


def embedder(spec: ModelSpec) -> Embed:
    """Return the model's embedding function. The model loads, and downloads if need be, on the first call."""
    if spec.repository is None:
        return _hashed_words

    @functools.cache
    def model() -> Any:
        from fastembed import TextEmbedding

        return TextEmbedding(spec.name, specific_model_path=_model_files(spec))

    return lambda texts: [vector.tolist() for vector in model().embed(texts)]


def _model_files(spec: ModelSpec) -> str:
    """Return the directory of the pinned revision, downloading it when it is not in the Hugging Face cache."""
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        return snapshot_download(spec.repository, revision=spec.revision, local_files_only=True)
    except LocalEntryNotFoundError:
        return _downloaded(spec)


def _downloaded(spec: ModelSpec) -> str:
    from huggingface_hub import snapshot_download

    try:
        return snapshot_download(spec.repository, revision=spec.revision)
    except OSError as error:  # every Hugging Face network and offline error is an OSError
        raise ModelUnavailableError(
            f"The embedding model {spec.name} ({spec.size}) is not downloaded and could not be fetched: {error}",
            suggestion=f"Connect to the network and run `{PROGRAM} build` once",
        ) from error


def _hashed_words(texts: list[str]) -> list[list[float]]:
    return [_hashed(text) for text in texts]


def _hashed(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for word in WORD.findall(text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _schema() -> Any:
    import pyarrow as pa

    return pa.schema(
        [
            ("branch", pa.string()),
            ("file_path", pa.string()),
            ("blob", pa.string()),
            ("doc_type", pa.string()),
            ("status", pa.string()),
            ("project", pa.string()),
            ("header", pa.string()),
            ("line_start", pa.int32()),
            ("line_end", pa.int32()),
            (TEXT_COLUMN, pa.string()),
            ("vector", pa.list_(pa.float32(), DIMENSIONS)),
        ]
    )


@dataclass(frozen=True)
class Table:
    """The chunk table of one knowledge repository."""

    handle: Any

    @classmethod
    def open(cls, directory: Path, fresh: bool) -> Table:
        """Open the table, creating it empty when it is missing or `fresh` is asked for."""
        import lancedb

        database = lancedb.connect(directory)
        if fresh or TABLE not in database.table_names():
            return cls(database.create_table(TABLE, schema=_schema(), mode="overwrite"))
        return cls(database.open_table(TABLE))

    def keys(self) -> dict[tuple[str | None, str], str]:
        """Return the blob of each indexed (branch, path)."""
        rows = self.handle.search().select(["branch", "file_path", "blob"]).limit(None).to_list()
        return {(row["branch"], row["file_path"]): row["blob"] for row in rows}

    def delete(self, where: str) -> None:
        self.handle.delete(where)

    def add(self, rows: list[dict[str, Any]]) -> None:
        if rows:
            self.handle.add(rows)

    def reindex_text(self) -> None:
        from lancedb.index import FTS

        if self.handle.count_rows():
            self.handle.create_index(TEXT_COLUMN, config=FTS(), replace=True)

    def optimize(self, keep: timedelta) -> None:
        """Compact the table and delete the files of versions older than `keep`."""
        with warnings.catch_warnings():
            # LanceDB warns that keeping nothing breaks a concurrent reader. The caller who asks for that knows.
            warnings.simplefilter("ignore", UserWarning)
            self.handle.optimize(cleanup_older_than=keep)

    def text_search(self, text: str, where: str) -> list[dict[str, Any]]:
        """Return the matching chunks, best BM25 score first."""
        size = self.handle.count_rows()
        if not size:
            return []
        return self.handle.search(text, query_type="fts").where(where, prefilter=True).limit(size).to_list()

    def vector_search(self, vector: list[float], where: str, min_similarity: float) -> list[dict[str, Any]]:
        """Return the chunks at least `min_similarity` from the vector, nearest first."""
        size = self.handle.count_rows()
        if not size:
            return []
        rows = self.handle.search(vector).distance_type("cosine").where(where, prefilter=True).limit(size).to_list()
        return [row for row in rows if 1 - row["_distance"] >= min_similarity]

    def scan(self, where: str) -> list[dict[str, Any]]:
        return self.handle.search().where(where).select(["branch", "file_path"]).limit(None).to_list()
