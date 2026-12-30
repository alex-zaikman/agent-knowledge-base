"""A document: frontmatter, body, the approval hash, the ID, and the fixed words of results."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from agent_knowledge_base import yamlio
from agent_knowledge_base.config import Config, problems_of
from agent_knowledge_base.errors import DocumentError

DELIMITER = "---"
ID_HASH_LENGTH = 6
BRANCH_HASH_LENGTH = 12
LINK_FIELDS = ("supersedes", "superseded_by", "related")
HASH_PATTERN = r"^[0-9a-f]{64}$"
CUSTOM_ID = re.compile(r"[A-Za-z0-9._-]+")

Date = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class Frontmatter(BaseModel):
    """The fields the engine reads. Any other field is the customer's and is kept as written."""

    model_config = ConfigDict(strict=True, extra="allow")

    id: Annotated[str, StringConstraints(pattern=f"^{CUSTOM_ID.pattern}$")] | None = None
    status: str | None = None
    approved_hash: Annotated[str, StringConstraints(pattern=HASH_PATTERN)] | None = None
    approved_at: Date | None = None
    created: Date | None = None
    supersedes: list[str] | None = None
    superseded_by: list[str] | None = None
    related: list[str] | None = None


class Label(StrEnum):
    CURRENT = "current"
    HISTORICAL = "historical"
    PENDING = "pending review"
    NO_APPROVAL_RECORD = "no approval record"


# What each label tells an agent to do with a document. Any other label is the document's own status, such as draft.
LABEL_MEANINGS = {
    Label.CURRENT: "the decision in force",
    Label.HISTORICAL: "superseded or deprecated; answer from what replaced it",
    Label.PENDING: "approved, but its publication pull request is not merged yet; say so",
    Label.NO_APPROVAL_RECORD: "no approval is recorded; never present it as approved",
}


class State(StrEnum):
    PENDING = "pending review"
    PUBLISHED = "published"
    ALREADY_PUBLISHED = "already published"
    BRANCH_ONLY = "branch pushed, no pull request"
    NOT_PUBLISHED = "not published"


def canonical(text: str) -> str:
    """Return a text without carriage returns, ending in exactly one line feed."""
    return text.replace("\r", "").rstrip("\n") + "\n"


def approved_hash(text: str) -> str:
    """Return the SHA-256 of a text's canonical form."""
    return hashlib.sha256(canonical(text).encode("utf-8")).hexdigest()


def document_id(document_type: str, approved_at: str, text_hash: str) -> str:
    return f"{document_type.upper()}-{approved_at.replace('-', '')}-{text_hash[:ID_HASH_LENGTH]}"


def split(text: str) -> tuple[str | None, str]:
    """Return a file's frontmatter YAML (None when it has none) and its body."""
    lines = text.replace("\r", "").split("\n")
    if lines[0] != DELIMITER:
        return None, text
    try:
        end = lines.index(DELIMITER, 1)
    except ValueError as error:
        raise DocumentError("the frontmatter block is not closed") from error
    return "\n".join(lines[1:end]) + "\n", "\n".join(lines[end + 1 :])


def join(frontmatter: Any, body: str) -> str:
    """Return a file: the frontmatter block, then the body exactly as given."""
    return f"{DELIMITER}\n{yamlio.dump(frontmatter)}{DELIMITER}\n{body}"


@dataclass(frozen=True)
class Document:
    """A document as read from a commit."""

    path: str
    type: str
    meta: dict[str, Any]
    body: str
    has_frontmatter: bool
    body_offset: int

    @property
    def id(self) -> str | None:
        return self.meta.get("id")

    @property
    def name(self) -> str:
        """Return what a link to this document uses: its ID, or its path when it has none."""
        return self.id or self.path

    @property
    def approved_hash(self) -> str | None:
        return self.meta.get("approved_hash")

    @property
    def project(self) -> str | None:
        """Return the project as text: a number in the frontmatter names the same project as its digits."""
        return None if self.meta.get("project") is None else str(self.meta["project"])

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or first_heading(self.body) or self.path)

    def status(self, config: Config) -> str:
        return self.meta.get("status", config.lifecycle.default_status)

    def links(self, field: str) -> list[str]:
        return list(self.meta.get(field) or [])

    def labels(self, config: Config) -> list[str]:
        return labels(self.status(config), self.approved_hash, config)


def labels(status: str, approved_hash: str | None, config: Config) -> list[str]:
    """Return the status label, then `no approval record` when there is none."""
    if status in config.lifecycle.current:
        result = [str(Label.CURRENT)]
    elif status in config.lifecycle.historical:
        result = [str(Label.HISTORICAL)]
    else:
        result = [status]
    if not approved_hash:
        result.append(str(Label.NO_APPROVAL_RECORD))
    return result


def parse(path: str, document_type: str, text: str, config: Config) -> Document:
    """Parse a document, raising when an explicit value is invalid."""
    block, body = split(text)
    meta: dict[str, Any] = {}
    if block is not None:
        try:
            meta = yamlio.plain(yamlio.load(block)) or {}
        except yamlio.YAMLError as error:
            raise DocumentError("the frontmatter is not valid YAML") from error
        if not isinstance(meta, dict):
            raise DocumentError("the frontmatter is not a mapping")
    try:
        Frontmatter.model_validate(meta)
    except ValidationError as error:
        problem = problems_of(error)[0]
        raise DocumentError(f"`{problem.field}` is invalid: {problem.message}", field=problem.field) from error
    if "status" in meta and meta["status"] not in config.lifecycle.statuses:
        raise DocumentError(f"`status` is `{meta['status']}`, which `lifecycle.statuses` does not list", field="status")
    offset = 0 if block is None else block.count("\n") + 2
    return Document(
        path=path, type=document_type, meta=meta, body=body, has_frontmatter=block is not None, body_offset=offset
    )


def first_heading(body: str) -> str | None:
    """Return the text of a body's first level-one heading."""
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None
