"""Read the documents of a knowledge repository at one commit."""

from __future__ import annotations

from dataclasses import dataclass

from agent_knowledge_base import document
from agent_knowledge_base.config import DOCUMENT_SUFFIX, Config
from agent_knowledge_base.connection import PUBLICATION_NAMESPACE
from agent_knowledge_base.document import BRANCH_HASH_LENGTH, Document
from agent_knowledge_base.errors import DocumentError
from agent_knowledge_base.git import Git

HASH_FIELD = "approved_hash: "
TRACKING_PREFIX = f"refs/remotes/origin/{PUBLICATION_NAMESPACE}/"


@dataclass(frozen=True)
class PublicationBranch:
    """A fetched `knowledge/<id>/<hash12>` branch."""

    name: str
    commit: str

    @property
    def document_id(self) -> str:
        return self.name.split("/", 2)[1]

    @property
    def hash_prefix(self) -> str:
        return self.name.rsplit("/", 1)[-1]


def publication_branches(git: Git) -> list[PublicationBranch]:
    listing = git.lines("for-each-ref", "--format=%(refname) %(objectname)", TRACKING_PREFIX)
    branches = []
    for line in listing:
        ref, commit = line.split(" ")
        name = f"{PUBLICATION_NAMESPACE}/{ref.removeprefix(TRACKING_PREFIX)}"
        if name.count("/") == 2:
            branches.append(PublicationBranch(name=name, commit=commit))
    return branches


@dataclass(frozen=True)
class Collection:
    """The documents under the configured directories at a commit."""

    git: Git
    commit: str
    config: Config

    def paths(self) -> list[str]:
        listing = self.git.lines("ls-tree", "-r", "--name-only", self.commit, "--", *self.config.directories)
        return [path for path in listing if path.endswith(DOCUMENT_SUFFIX)]

    def read(self, path: str) -> Document | None:
        """Return the document at a path, or None when the commit has no document there."""
        document_type = self.config.type_of(path)
        if document_type is None or not path.endswith(DOCUMENT_SUFFIX):
            return None
        text = self.git.show(self.commit, path)
        if text is None:
            return None
        return document.parse(path, document_type, text, self.config)

    def containing(self, text: str) -> list[str]:
        """Return the document paths that contain a literal text."""
        listing = self.git.run("grep", "-l", "-F", "-e", text, self.commit, "--", *self.config.directories)
        prefix = f"{self.commit}:"
        return [line.removeprefix(prefix) for line in listing.stdout.splitlines() if line.endswith(DOCUMENT_SUFFIX)]

    def valid(self, paths: list[str]) -> list[Document]:
        """Return the valid documents among some paths."""
        documents = []
        for path in paths:
            try:
                found = self.read(path)
            except DocumentError:
                continue
            if found is not None:
                documents.append(found)
        return documents

    def resolve(self, name: str) -> Document | None:
        """Return the document with an ID, or at a path. A name of any other kind resolves to nothing."""
        by_path = self.valid([name]) if self.config.type_of(name) else []
        if by_path:
            return by_path[0]
        return next((found for found in self.valid(self.containing(f"id: {name}")) if found.id == name), None)

    def with_hash(self, text_hash: str, document_type: str) -> Document | None:
        """Return the document of a type whose approved text has a hash."""
        candidates = self.valid(self.containing(f"{HASH_FIELD}{text_hash}"))
        return next(
            (found for found in candidates if found.approved_hash == text_hash and found.type == document_type), None
        )

    def landed(self, text_hash: str, document_type: str | None = None) -> str | None:
        """Return the newest commit in this commit's history that added or removed a hash, if any.

        With a type, only that type's documents count; without one, every configured type's.
        """
        needle = f"{HASH_FIELD}{text_hash[:BRANCH_HASH_LENGTH]}"
        directories = [self.config.documents[document_type].directory] if document_type else self.config.directories
        return self.git.out("log", "-1", "--format=%H", f"-S{needle}", self.commit, "--", *directories) or None

    def unmerged(self, branch: PublicationBranch) -> Document | None:
        """Return the document a publication branch proposes, or None when the branch has landed."""
        if self.landed(branch.hash_prefix):
            return None
        changed = self.git.lines(
            "diff", "--name-only", f"{self.commit}...{branch.commit}", "--", *self.config.directories
        )
        proposed = Collection(self.git, branch.commit, self.config).valid(changed)
        return next((found for found in proposed if (found.approved_hash or "").startswith(branch.hash_prefix)), None)
