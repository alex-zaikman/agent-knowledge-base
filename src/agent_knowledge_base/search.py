"""Text search and retrieval over the documents at the fetched commit, with filters, links, and pending publications."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from agent_knowledge_base import pullrequests, sections
from agent_knowledge_base.collection import Collection, publication_branches
from agent_knowledge_base.config import DOCUMENT_SUFFIX, KNOWLEDGE_DIRECTORY, Config
from agent_knowledge_base.connection import Knowledge, connect
from agent_knowledge_base.document import LINK_FIELDS, Document, Label
from agent_knowledge_base.errors import ClosedPublicationError, DocumentError, KnowledgeError, NoSearchTermsError
from agent_knowledge_base.resources import PROGRAM

GUIDANCE_FILE = f"{KNOWLEDGE_DIRECTORY}/instructions/search.md"
WORD = re.compile(r"\w[\w'-]*")
SCOPE_COLLECTION = "collection"
MIN_WORD_LENGTH = 3
# Words of a question that say nothing about its subject. A `--term` is always kept as given.
STOP_WORDS = frozenset(
    [
        "about",
        "after",
        "all",
        "also",
        "and",
        "any",
        "are",
        "because",
        "been",
        "before",
        "but",
        "can",
        "did",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "into",
        "its",
        "not",
        "our",
        "out",
        "over",
        "should",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)


@dataclass(frozen=True)
class Query:
    """What to look for and which documents may answer."""

    terms: tuple[str, ...]
    type: str | None = None
    statuses: tuple[str, ...] = ()
    historical: bool = False
    path_prefix: str | None = None
    all_projects: bool = False

    @classmethod
    def asked(cls, question: str | None, phrases: list[str], **filters: Any) -> Query:
        """Return the query for a question and exact phrases. Stop when neither leaves a term to search for."""
        terms = terms_of(question, phrases)
        if not terms and question:
            ignored = ", ".join(dict.fromkeys(ignored_words(question)))
            raise KnowledgeError(
                f"Every word of the question is too short or too common to search for: {ignored}",
                suggestion=f"Add the subject, or pass it exactly with --term. `{PROGRAM} list` shows every document",
            )
        if not terms:
            raise NoSearchTermsError("give a question or at least one --term")
        return cls(terms=terms, **filters)


@dataclass(frozen=True)
class FoundSection:
    heading: str
    ancestry: tuple[str, ...]
    lines: tuple[int, int]
    matched: bool
    link: str | None


@dataclass(frozen=True)
class Found:
    """One document of a result, read at `revision`."""

    document: Document
    labels: tuple[str, ...]
    revision: str
    link: str | None
    matched_terms: tuple[str, ...]
    sections: tuple[FoundSection, ...]
    superseded_by: tuple[str, ...] = ()
    reached_through: str | None = None
    branch: str | None = None
    pull_request: str | None = None


@dataclass(frozen=True)
class SearchResult:
    revision: str
    ref: str
    total_matched: int
    truncated: bool
    documents: tuple[Found, ...]
    invalid_documents: tuple[tuple[str, str], ...]
    unresolved_links: tuple[str, ...]
    closed_publications: tuple[str, ...]
    instructions: str | None
    unknown_keys: tuple[str, ...] = ()
    ranked: bool = False


@dataclass(frozen=True)
class Retrieved:
    """One document as committed at `revision`, labelled as a search labels it."""

    document: Document
    labels: tuple[str, ...]
    revision: str
    text: str
    branch: str | None = None
    pull_request: str | None = None


def terms_of(question: str | None, phrases: list[str]) -> tuple[str, ...]:
    """Return the search terms: each word of the question, and each phrase as given."""
    words = [
        word
        for word in map(str.lower, WORD.findall(question or ""))
        if len(word) >= MIN_WORD_LENGTH and word not in STOP_WORDS
    ]
    return tuple(dict.fromkeys([*words, *(phrase.lower() for phrase in phrases if phrase.strip())]))


def ignored_words(question: str | None) -> list[str]:
    """Return the words of a question that are too short or too common to search for."""
    words = map(str.lower, WORD.findall(question or ""))
    return [word for word in words if len(word) < MIN_WORD_LENGTH or word in STOP_WORDS]


def run(directory: Path, query: Query) -> SearchResult:
    """Connect, fetch, and search the fetched commit."""
    knowledge = connect(directory)
    return search(knowledge, knowledge.configuration(), query)


def search(knowledge: Knowledge, config: Config, query: Query) -> SearchResult:
    if query.type is not None and query.type not in config.documents:
        raise KnowledgeError(
            f"`{query.type}` is not a configured document type", suggestion=f"Use one of: {', '.join(config.documents)}"
        )
    collection = Collection(knowledge.git, knowledge.base, config)
    matches, invalid = _matches(knowledge, collection, query)
    kept, unresolved = _with_related(collection, matches, query)
    direct = sum(1 for _, through in kept if through is None)
    pending, closed = _pending(knowledge, collection, query)
    superseding = [found.document for found in pending]
    return SearchResult(
        revision=knowledge.base,
        ref=knowledge.ref,
        total_matched=len({found.name for found in matches} | {found.document.name for found in pending}),
        truncated=direct < len(matches),
        documents=tuple(_found(knowledge, collection, found, query, through, superseding) for found, through in kept)
        + tuple(pending),
        invalid_documents=tuple(invalid),
        unresolved_links=tuple(unresolved),
        closed_publications=tuple(closed),
        instructions=knowledge.git.show(knowledge.base, GUIDANCE_FILE),
        unknown_keys=config.unknown_keys,
    )


def _matches(
    knowledge: Knowledge, collection: Collection, query: Query
) -> tuple[list[Document], list[tuple[str, str]]]:
    """Return the in-scope documents that contain a term, most matching lines first, and the invalid ones."""
    counts = _matching_lines(collection, query.terms) if query.terms else dict.fromkeys(collection.paths(), 0)
    matches, invalid = [], []
    for path in sorted(counts, key=lambda path: (-counts[path], path)):
        try:
            found = collection.read(path)
        except DocumentError as error:
            invalid.append((path, str(error)))
            continue
        if (
            found
            and _allowed(found, query, collection.config)
            and _in_project(found, query, knowledge, collection.config)
        ):
            matches.append(found)
    return matches, invalid


def _matching_lines(collection: Collection, terms: tuple[str, ...]) -> dict[str, int]:
    patterns = [argument for term in terms for argument in ("-e", term)]
    listing = collection.git.run(
        "grep", "-c", "-i", "-F", *patterns, collection.commit, "--", *collection.config.directories
    )
    counts = {}
    for line in listing.stdout.splitlines():
        path, _, count = line.removeprefix(f"{collection.commit}:").rpartition(":")
        if path.endswith(DOCUMENT_SUFFIX):
            counts[path] = int(count)
    return counts


def _allowed(found: Document, query: Query, config: Config) -> bool:
    """Apply the type, path, and status filters."""
    statuses = {*config.lifecycle.current, *query.statuses, *(config.lifecycle.historical if query.historical else ())}
    return (
        (query.type is None or found.type == query.type)
        and (query.path_prefix is None or found.path.startswith(query.path_prefix))
        and found.status(config) in statuses
    )


def _in_project(found: Document, query: Query, knowledge: Knowledge, config: Config) -> bool:
    """A document without a project belongs to the whole collection."""
    everywhere = query.all_projects or config.search.scope == SCOPE_COLLECTION
    return everywhere or found.meta.get("project") in (None, knowledge.project)


def _with_related(
    collection: Collection, matches: list[Document], query: Query
) -> tuple[list[tuple[Document, str | None]], list[str]]:
    """Keep up to `max_results` documents, each match followed by the documents it links to.

    A query without terms lists the collection: every document, and no links followed.
    """
    config = collection.config
    if not query.terms:
        return [(match, None) for match in matches], []
    kept: list[tuple[Document, str | None]] = []
    unresolved: list[str] = []
    seen: set[str] = set()

    def keep(found: Document, through: str | None) -> None:
        if found.path not in seen and len(kept) < config.search.max_results:
            seen.add(found.path)
            kept.append((found, through))

    for match in matches:
        if len(kept) >= config.search.max_results:
            break
        keep(match, None)
        if not config.search.include_related:
            continue
        for link_field in LINK_FIELDS:
            for name in match.links(link_field):
                linked = collection.resolve(name)
                if linked is None:
                    unresolved.append(f"{match.name}: {link_field}: {name}")
                elif _linkable(linked, query):
                    keep(linked, f"{link_field} of {match.name}")
    return kept, unresolved


def _linkable(linked: Document, query: Query) -> bool:
    """A link crosses projects and statuses, but not a type or path the caller limited the search to."""
    return (query.type is None or linked.type == query.type) and (
        query.path_prefix is None or linked.path.startswith(query.path_prefix)
    )


def _found(
    knowledge: Knowledge,
    collection: Collection,
    found: Document,
    query: Query,
    through: str | None,
    pending: list[Document],
) -> Found:
    superseded_by = dict.fromkeys(found.links("superseded_by"))
    for other in [*collection.valid(collection.containing(found.name)), *pending]:
        if found.name in other.links("supersedes"):
            superseded_by[other.name] = None
    return Found(
        document=found,
        labels=tuple(found.labels(collection.config)),
        revision=collection.commit,
        link=knowledge.link(collection.commit, found.path),
        matched_terms=_matched_terms(found, query.terms),
        sections=_sections(knowledge, collection.commit, found, query.terms),
        superseded_by=tuple(superseded_by),
        reached_through=through,
    )


def _matched_terms(found: Document, terms: tuple[str, ...]) -> tuple[str, ...]:
    text = f"{found.meta}\n{found.body}".lower()
    return tuple(term for term in terms if term in text)


def _sections(knowledge: Knowledge, commit: str, found: Document, terms: tuple[str, ...]) -> tuple[FoundSection, ...]:
    lines = found.body.lower().splitlines()
    link = knowledge.link(commit, found.path)
    return tuple(
        FoundSection(
            heading=section.heading,
            ancestry=section.ancestry,
            lines=(section.start + found.body_offset, section.end + found.body_offset),
            matched=any(term in line for line in lines[section.start - 1 : section.end] for term in terms),
            link=f"{link}#{section.anchor}" if link else None,
        )
        for section in sections.split(found.body)
    )


def _pending(knowledge: Knowledge, collection: Collection, query: Query) -> tuple[list[Found], list[str]]:
    """Return the matching documents on unmerged publication branches, and the branches closed without a merge."""
    config = collection.config
    look_up = _can_look_up(knowledge)
    pending, closed = [], []
    for branch in publication_branches(knowledge.git):
        proposed = collection.unmerged(branch)
        if proposed is None or (query.terms and not _matched_terms(proposed, query.terms)):
            continue
        if not (_linkable(proposed, query) and _in_project(proposed, query, knowledge, config)):
            continue
        pull = _pull(knowledge, branch.name) if look_up else None
        if _closed(pull):
            closed.append(branch.name)
            continue
        pending.append(
            Found(
                document=proposed,
                labels=pending_labels(proposed, config),
                revision=branch.commit,
                link=knowledge.link(branch.commit, proposed.path),
                matched_terms=_matched_terms(proposed, query.terms),
                sections=_sections(knowledge, branch.commit, proposed, query.terms),
                branch=branch.name,
                pull_request=pull.url if pull else None,
            )
        )
    return pending, closed


def pending_labels(proposed: Document, config: Config) -> tuple[str, ...]:
    """Return the labels of a document an unmerged publication branch proposes: pending review, never current."""
    return (str(Label.PENDING), *proposed.labels(config)[1:])


def _can_look_up(knowledge: Knowledge) -> bool:
    return knowledge.on_github and pullrequests.available()


def _closed(pull: pullrequests.PullRequest | None) -> bool:
    return pull is not None and pull.state == pullrequests.CLOSED


def _pull(knowledge: Knowledge, branch: str) -> pullrequests.PullRequest | None:
    try:
        return pullrequests.find(knowledge.remote.slug, branch)
    except pullrequests.HostError:
        return None


def retrieve(directory: Path, name: str, revision: str | None = None) -> Retrieved:
    """Return a document by ID or path at the latest fetched commit or a publication branch, labelled as search does.

    Without a revision, the latest commit is read first, then each publication branch. A plan whose publication
    was closed without a merge is refused: it is not knowledge.
    """
    knowledge = connect(directory)
    config = knowledge.configuration()
    branches = {branch.commit: branch for branch in publication_branches(knowledge.git)}
    if revision not in (None, knowledge.base, *branches):
        raise KnowledgeError(
            f"{revision} is neither the latest fetched commit nor a publication branch",
            suggestion="Search again and use the revision it names, or leave the revision out to read the latest commit",
        )
    base = Collection(knowledge.git, knowledge.base, config)
    closed = None
    for commit in [revision] if revision else [knowledge.base, *branches]:
        found = Collection(knowledge.git, commit, config).resolve(name)
        if found is None:
            continue
        text = knowledge.git.show(commit, found.path) or ""
        branch = branches.get(commit)
        proposed = base.unmerged(branch) if branch else None
        if proposed is None or proposed.path != found.path:
            return Retrieved(found, tuple(found.labels(config)), commit, text)
        pull = _pull(knowledge, branch.name) if _can_look_up(knowledge) else None
        if _closed(pull):
            closed = branch.name
            continue
        return Retrieved(found, pending_labels(found, config), commit, text, branch.name, pull.url if pull else None)
    if closed:
        raise ClosedPublicationError(
            f"The publication of `{name}` on {closed} was closed without a merge",
            suggestion="It is not part of the knowledge. Search for the documents that are",
        )
    raise KnowledgeError(
        f"No document `{name}` exists on `{knowledge.ref}` or on a publication branch",
        suggestion=f"Name it by its ID or path. `{PROGRAM} list` shows every document",
    )


def document_data(found: Document) -> dict[str, Any]:
    """Return a document's identity and metadata as plain data."""
    return {
        "path": found.path,
        "id": found.id,
        "title": found.title,
        "type": found.type,
        "project": found.meta.get("project"),
        "metadata": found.meta,
    }


def result_data(result: SearchResult) -> dict[str, Any]:
    """Return a search result as plain data: the `--json` output and the MCP `search` result."""
    data = asdict(result)
    data["documents"] = [_with_document(found) for found in result.documents]
    return data


def retrieved_data(retrieved: Retrieved) -> dict[str, Any]:
    """Return a retrieved document as plain data: the MCP `get_document` result."""
    return _with_document(retrieved)


def _with_document(found: Found | Retrieved) -> dict[str, Any]:
    return {
        **document_data(found.document),
        **{key: value for key, value in asdict(found).items() if key != "document"},
    }
