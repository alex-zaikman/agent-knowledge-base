"""Search and retrieval over the documents at the fetched commit, with filters, links, and pending publications.

Ranking is the index's: `index.build` refreshes it to the fetched commit, and `index.query` ranks with it.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from itertools import chain
from pathlib import Path
from typing import Annotated, Any

from pydantic import ConfigDict, Field, with_config
from typing_extensions import TypedDict

from agent_knowledge_base import document, pullrequests, sections
from agent_knowledge_base.collection import Collection, publication_branches
from agent_knowledge_base.config import KNOWLEDGE_DIRECTORY, Config
from agent_knowledge_base.connection import Knowledge, connect
from agent_knowledge_base.document import LABEL_MEANINGS, LINK_FIELDS, Document, Label
from agent_knowledge_base.errors import ClosedPublicationError, KnowledgeError, NoSearchTermsError
from agent_knowledge_base.index import build, chunking, distribution
from agent_knowledge_base.index.query import Catalog, Entry, Filters, Hit, catalog, listed, ranked

GUIDANCE_FILE = f"{KNOWLEDGE_DIRECTORY}/instructions/search.md"
WORD = re.compile(r"\w[\w'-]*")
SCOPE_COLLECTION = "collection"
MIN_WORD_LENGTH = 3
# A matched section shows one line of its text, cut here: enough to judge it, not to answer from.
EXCERPT_CHARS = 240
HAS_WORD = re.compile(r"\w")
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
    question: str | None = None
    type: str | None = None
    statuses: tuple[str, ...] = ()
    historical: bool = False
    path_prefix: str | None = None
    all_projects: bool = False
    limit: int | None = None

    @classmethod
    def asked(cls, question: str | None, phrases: list[str], **filters: Any) -> Query:
        """Return the query for a question and exact phrases. Stop when neither leaves a term to search for."""
        terms = terms_of(question, phrases)
        if not terms and question:
            ignored = ", ".join(dict.fromkeys(ignored_words(question)))
            raise KnowledgeError(
                f"Every word of the question is too short or too common to search for: {ignored}",
                suggestion="Add the subject, or pass the identifier you are looking for as a term",
            )
        if not terms:
            raise NoSearchTermsError("give a question or at least one term")
        return cls(terms=terms, question=question, **filters)


@dataclass(frozen=True)
class FoundSection:
    """A section that holds a term or a passage the index ranked, with one line of its text."""

    heading: str
    lines: tuple[int, int]
    # The fragment of the section's link: the document's link, `#`, and this.
    anchor: str
    excerpt: str


@dataclass(frozen=True)
class Found:
    """One document of a result at `revision`, with the sections that matched. A listed document is not read."""

    entry: Entry
    labels: tuple[str, ...]
    revision: str
    link: str | None
    matched_terms: tuple[str, ...]
    sections: tuple[FoundSection, ...]
    superseded_by: tuple[str, ...] = ()
    reached_through: str | None = None
    branch: str | None = None
    pull_request: str | None = None
    score: float | None = None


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
    index: build.Report | None = None


@dataclass(frozen=True)
class Retrieved:
    """One document as committed at `revision`, labelled as a search labels it."""

    document: Document
    labels: tuple[str, ...]
    revision: str
    text: str
    branch: str | None = None
    pull_request: str | None = None
    section: str | None = None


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
    """Answer from the index. Git is read only for the text of the documents a search returns."""
    if query.type is not None and query.type not in config.documents:
        raise KnowledgeError(
            f"`{query.type}` is not a configured document type", suggestion=f"Use one of: {', '.join(config.documents)}"
        )
    unknown = [status for status in query.statuses if status not in config.lifecycle.statuses]
    if unknown:
        raise KnowledgeError(
            f"`{unknown[0]}` is not a configured status",
            suggestion=f"Use one of: {', '.join(config.lifecycle.statuses)}",
        )
    index = distribution.refreshed(knowledge, config)
    filters = _filters(query, knowledge, config)
    known = catalog(index)
    hits = ranked(index, query.terms, query.question, filters) if query.terms else listed(index, filters)
    on_ref = {hit.path: hit for hit in hits if hit.branch is None}
    kept, unresolved = _with_related(known, [known.entries[(None, path)] for path in on_ref], query, config)
    direct = sum(1 for _, through in kept if through is None)
    pending, closed = _pending(knowledge, config, query, [hit for hit in hits if hit.branch], index.pending, known)
    texts = _read(knowledge, config, [entry for entry, _ in kept]) if query.terms else {}
    return SearchResult(
        revision=knowledge.base,
        ref=knowledge.ref,
        # Counted from the index, by path: a pending revision shares the path of the document it revises.
        total_matched=len(set(on_ref) | {found.entry.path for found in pending}),
        truncated=direct < len(on_ref),
        documents=tuple(
            _found(
                knowledge,
                config,
                entry,
                texts.get(entry.path),
                knowledge.base,
                query,
                None if through else on_ref[entry.path],
                superseded_by=_superseded_by(entry, known, pending),
                reached_through=through,
            )
            for entry, through in kept
        )
        + tuple(pending),
        invalid_documents=index.report.invalid,
        unresolved_links=tuple(unresolved),
        closed_publications=tuple(closed),
        instructions=knowledge.git.show(knowledge.base, GUIDANCE_FILE),
        unknown_keys=config.unknown_keys,
        ranked=bool(query.terms),
        index=index.report,
    )


def _filters(query: Query, knowledge: Knowledge, config: Config) -> Filters:
    """Return the query's filters. A document without a project belongs to the whole collection."""
    statuses = [*config.lifecycle.current, *query.statuses, *(config.lifecycle.historical if query.historical else ())]
    everywhere = query.all_projects or config.search.scope == SCOPE_COLLECTION
    return Filters(
        statuses=tuple(dict.fromkeys(statuses)),
        type=query.type,
        path_prefix=query.path_prefix,
        project=None if everywhere else knowledge.project,
    )


def _with_related(
    known: Catalog, matched: list[Entry], query: Query, config: Config
) -> tuple[list[tuple[Entry, str | None]], list[str]]:
    """Keep up to `max_results` documents, or the query's lower limit, each match followed by the documents it links to.

    Each match takes a place, so no more than that many of them are looked at.
    A query without terms lists the collection: every document, and no links followed.
    """
    if not query.terms:
        return [(match, None) for match in matched], []
    places = min(query.limit or config.search.max_results, config.search.max_results)
    kept: list[tuple[Entry, str | None]] = []
    unresolved: list[str] = []
    seen: set[str] = set()

    def keep(entry: Entry, through: str | None) -> None:
        if entry.path not in seen and len(kept) < places:
            seen.add(entry.path)
            kept.append((entry, through))

    for match in matched[:places]:
        if len(kept) >= places:
            break
        keep(match, None)
        if not config.search.include_related:
            continue
        for link_field in LINK_FIELDS:
            for name in match.links[link_field]:
                linked = known.resolve(name)
                if linked is None:
                    unresolved.append(f"{match.name}: {link_field}: {name}")
                elif _linkable(linked, query):
                    keep(linked, f"{link_field} of {match.name}")
    return kept, unresolved


def _linkable(linked: Entry, query: Query) -> bool:
    """A link crosses projects and statuses, but not a type or path the caller limited the search to."""
    return (query.type is None or linked.type == query.type) and (
        query.path_prefix is None or linked.path.startswith(query.path_prefix)
    )


def _read(knowledge: Knowledge, config: Config, entries: list[Entry]) -> dict[str, Document]:
    """Return the returned documents by path, read from Git in one process."""
    texts = knowledge.git.blobs([entry.blob for entry in entries])
    return {
        entry.path: document.parse(entry.path, entry.type, texts[entry.blob].decode("utf-8"), config)
        for entry in entries
    }


def _superseded_by(entry: Entry, known: Catalog, pending: list[Found]) -> tuple[str, ...]:
    """Return what replaces a document: what it names, then what names it, on the ref or awaiting review."""
    proposed = [found.entry.name for found in pending if entry.name in found.entry.links["supersedes"]]
    return tuple(dict.fromkeys([*entry.links["superseded_by"], *known.superseding(entry.name), *proposed]))


def _found(
    knowledge: Knowledge,
    config: Config,
    entry: Entry,
    read: Document | None,
    revision: str,
    query: Query,
    hit: Hit | None,
    **more: Any,
) -> Found:
    return Found(
        entry=entry,
        labels=tuple(entry.labels(config)),
        revision=revision,
        link=knowledge.link(revision, entry.path),
        matched_terms=_matched_terms(read, query.terms) if read else (),
        sections=_sections(read, query.terms, hit.lines if hit else ()) if read else (),
        score=hit.score if hit else None,
        **more,
    )


def _matched_terms(found: Document, terms: tuple[str, ...]) -> tuple[str, ...]:
    text = f"{chunking.metadata(found)}\n{found.body}"
    return tuple(term for term in terms if _holds(text, (term,)))


def _sections(
    found: Document, terms: tuple[str, ...], hit_lines: tuple[tuple[int, int], ...]
) -> tuple[FoundSection, ...]:
    """Return the sections that hold a term or overlap a passage the index ranked."""
    body = found.body.splitlines()
    result = []
    for section in sections.split(found.body):
        start, end = section.start + found.body_offset, section.end + found.body_offset
        text = list(enumerate(body[section.start - 1 : section.end], start=start))
        passages = [(first, last) for first, last in hit_lines if first <= end and start <= last]
        if not passages and not any(_holds(line, terms) for _, line in text):
            continue
        result.append(
            FoundSection(
                heading=section.heading,
                lines=(start, end),
                anchor=section.anchor,
                excerpt=_excerpt(text[1:], terms, passages),
            )
        )
    return tuple(result)


def _holds(text: str, terms: tuple[str, ...]) -> bool:
    """Say whether a word of the text starts with a term: `retry` is held by "retrying", `one` is not by "zone"."""
    return any(re.search(rf"(?<!\w){re.escape(term)}", text, re.IGNORECASE) for term in terms)


def _excerpt(text: list[tuple[int, str]], terms: tuple[str, ...], passages: list[tuple[int, int]]) -> str:
    """Return the first line under the heading that holds a term, else the first of a ranked passage, else the first."""
    worded = [(number, line) for number, line in text if HAS_WORD.search(line)]
    with_term = (line for _, line in worded if _holds(line, terms))
    ranked_text = (line for number, line in worded if any(first <= number <= last for first, last in passages))
    line = " ".join(next(chain(with_term, ranked_text, (line for _, line in worded)), "").split())
    return line if len(line) <= EXCERPT_CHARS else f"{line[:EXCERPT_CHARS].rstrip()}…"


def _pending(
    knowledge: Knowledge,
    config: Config,
    query: Query,
    hits: list[Hit],
    proposals: dict[str, build.Pending],
    known: Catalog,
) -> tuple[list[Found], list[str]]:
    """Return the ranked documents of unmerged publication branches, and the branches closed without a merge."""
    look_up = _can_look_up(knowledge)
    pending, closed = [], []
    for hit in hits:
        proposal = proposals[hit.branch or ""]
        branch, proposed = proposal.branch, proposal.document
        pull = _pull(knowledge, branch.name) if look_up else None
        if _closed(pull):
            closed.append(branch.name)
            continue
        found = _found(
            knowledge,
            config,
            known.entries[(branch.name, proposed.path)],
            proposed if query.terms else None,
            branch.commit,
            query,
            hit,
            branch=branch.name,
            pull_request=pull.url if pull else None,
        )
        pending.append(replace(found, labels=pending_labels(proposed, config)))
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


def retrieve(directory: Path, name: str, revision: str | None = None, section: str | None = None) -> Retrieved:
    """Return a document by ID or path at the latest fetched commit or a publication branch, labelled as search does.

    Without a revision, the latest commit is read first, then each publication branch. A document whose publication
    was closed without a merge is refused: it is not knowledge. With a section, the text is that section alone.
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
        part = _section(found, section) if section else None
        text = _text(knowledge.git.show(commit, found.path) or "", found, part)
        heading = part.heading if part else None
        branch = branches.get(commit)
        proposed = base.unmerged(branch) if branch else None
        if proposed is None or proposed.path != found.path:
            return Retrieved(found, tuple(found.labels(config)), commit, text, section=heading)
        pull = _pull(knowledge, branch.name) if _can_look_up(knowledge) else None
        if _closed(pull):
            closed = branch.name
            continue
        return Retrieved(
            found, pending_labels(found, config), commit, text, branch.name, pull.url if pull else None, heading
        )
    if closed:
        raise ClosedPublicationError(
            f"The publication of `{name}` on {closed} was closed without a merge",
            suggestion="It is not part of the knowledge. Search for the documents that are",
        )
    raise KnowledgeError(
        f"No document `{name}` exists on `{knowledge.ref}` or on a publication branch",
        suggestion="Name it by the ID or path a search result gives",
    )


def _section(found: Document, wanted: str) -> sections.Section:
    """Return the section a heading names, or the fragment of a section's link."""
    name = wanted.strip().lstrip("#").lower()
    parts = sections.split(found.body)
    for part in parts:
        if name in (part.anchor, part.heading.lower()):
            return part
    raise KnowledgeError(
        f"`{found.name}` has no section `{wanted}`",
        suggestion=f"Its sections: {', '.join(part.heading for part in parts) or 'none'}",
    )


def _text(whole: str, found: Document, part: sections.Section | None) -> str:
    """Return the file as committed, or the lines of one section of it."""
    if part is None:
        return whole
    lines = whole.splitlines(keepends=True)
    return "".join(lines[part.start + found.body_offset - 1 : part.end + found.body_offset])


# The plain-data shape of a result: the `--json` output, and the MCP tools' output schema, which the server checks
# every result against. An unknown key is refused so that this shape and the result cannot drift apart.
STRICT = ConfigDict(extra="forbid")
LABELS_FIELD = Field(
    description=" ".join(f"`{label}`: {meaning}." for label, meaning in LABEL_MEANINGS.items())
    + " Any other label is the document's own status, such as draft."
)


@with_config(STRICT)
class SectionData(TypedDict):
    """A section that holds a term or a passage the index ranked."""

    heading: str
    lines: Annotated[tuple[int, int], Field(description="first and last line in the file, from 1")]
    anchor: Annotated[str, Field(description="its link is the document's `link`, `#`, and this")]
    excerpt: Annotated[str, Field(description="one line of its text, to choose what to read; never cite it")]


@with_config(STRICT)
class IdentityData(TypedDict):
    path: str
    id: str | None
    title: str
    type: str
    project: str | None


@with_config(STRICT)
class DocumentData(IdentityData):
    labels: Annotated[list[str], LABELS_FIELD]
    revision: Annotated[str, Field(description="the commit it was read at; pass it to `get_document`")]
    link: Annotated[str | None, Field(description="its permanent link at that commit, to cite")]
    matched_terms: list[str]
    sections: list[SectionData]
    superseded_by: Annotated[list[str], Field(description="documents that replace it; read those")]
    reached_through: Annotated[str | None, Field(description="the link it was reached through; null for a match")]
    branch: Annotated[str | None, Field(description="for a document awaiting review, its publication branch")]
    pull_request: str | None
    score: float | None


@with_config(STRICT)
class IndexData(TypedDict):
    """What the search had to do to the local index first."""

    revision: str
    rebuilt: str | None
    embedded: int
    removed: int
    invalid: list[tuple[str, str]]
    published_index: str | None


@with_config(STRICT)
class ResultData(TypedDict):
    revision: Annotated[str, Field(description="the fetched commit that was searched")]
    ref: str
    total_matched: int
    truncated: Annotated[bool, Field(description="more documents matched than were returned")]
    documents: list[DocumentData]
    invalid_documents: Annotated[list[tuple[str, str]], Field(description="path and reason; not evidence")]
    unresolved_links: list[str]
    closed_publications: list[str]
    instructions: Annotated[str | None, Field(description="the team's guidance, for wording and emphasis only")]
    unknown_keys: list[str]
    ranked: bool
    index: IndexData | None


@with_config(STRICT)
class RetrievedData(IdentityData):
    metadata: Annotated[dict[str, Any], Field(description="the whole frontmatter")]
    labels: Annotated[list[str], LABELS_FIELD]
    revision: str
    text: Annotated[str, Field(description="the file as committed, or the one section asked for")]
    branch: str | None
    pull_request: str | None
    section: Annotated[str | None, Field(description="the heading of the section returned; null for the file")]


def document_data(found: Document | Entry) -> IdentityData:
    """Return a document's identity as plain data."""
    return {"path": found.path, "id": found.id, "title": found.title, "type": found.type, "project": found.project}


def result_data(result: SearchResult) -> ResultData:
    """Return a search result as plain data: the `--json` output and the MCP `search` result."""
    data = asdict(result)
    data["documents"] = [{**document_data(found.entry), **_without(found, "entry")} for found in result.documents]
    return data


def retrieved_data(retrieved: Retrieved) -> RetrievedData:
    """Return a retrieved document as plain data: the MCP `get_document` result."""
    found = retrieved.document
    return {**document_data(found), "metadata": found.meta, **_without(retrieved, "document")}


def _without(found: Found | Retrieved, field: str) -> dict[str, Any]:
    return {key: value for key, value in asdict(found).items() if key != field}
