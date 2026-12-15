"""Text search over the documents at the fetched commit, with filters, links, and pending publications."""

from __future__ import annotations

import re
from dataclasses import dataclass

from agent_knowledge_base import pullrequests, sections
from agent_knowledge_base.collection import Collection, publication_branches
from agent_knowledge_base.config import DOCUMENT_SUFFIX, KNOWLEDGE_DIRECTORY, Config
from agent_knowledge_base.connection import Knowledge
from agent_knowledge_base.document import LINK_FIELDS, Document, Label
from agent_knowledge_base.errors import DocumentError, KnowledgeError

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
    look_up_pulls = knowledge.on_github and pullrequests.available()
    pending, closed = [], []
    for branch in publication_branches(knowledge.git):
        proposed = collection.unmerged(branch)
        if proposed is None or (query.terms and not _matched_terms(proposed, query.terms)):
            continue
        if not (_linkable(proposed, query) and _in_project(proposed, query, knowledge, config)):
            continue
        pull = _pull(knowledge, branch.name) if look_up_pulls else None
        if pull is not None and pull.state == pullrequests.CLOSED:
            closed.append(branch.name)
            continue
        labels = [str(Label.PENDING), *proposed.labels(config)[1:]]
        pending.append(
            Found(
                document=proposed,
                labels=tuple(labels),
                revision=branch.commit,
                link=knowledge.link(branch.commit, proposed.path),
                matched_terms=_matched_terms(proposed, query.terms),
                sections=_sections(knowledge, branch.commit, proposed, query.terms),
                branch=branch.name,
                pull_request=pull.url if pull else None,
            )
        )
    return pending, closed


def _pull(knowledge: Knowledge, branch: str) -> pullrequests.PullRequest | None:
    try:
        return pullrequests.find(knowledge.remote.slug, branch)
    except pullrequests.HostError:
        return None
