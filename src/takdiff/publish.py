"""The publication sequence: find an earlier publication of the text, build the document, and deliver it."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from takdiff import approvals, document, pullrequests, sections, yamlio
from takdiff.collection import Collection, PublicationBranch, publication_branches
from takdiff.config import CONFIGURATION_FILE, KNOWLEDGE_DIRECTORY, Config, DocumentType
from takdiff.connection import Knowledge, connect, origin_of
from takdiff.document import BRANCH_HASH_LENGTH, CUSTOM_ID, Document, State
from takdiff.errors import (
    AmbiguousTargetError,
    ApprovalMismatchError,
    ConflictError,
    DocumentError,
    KnowledgeError,
    WriteAccessError,
)
from takdiff.git import Git, GitError

GUIDANCE_FILE = f"{KNOWLEDGE_DIRECTORY}/instructions/publish.md"
STRATEGY_DIRECT = "direct_commit"
MAX_PUSH_ATTEMPTS = 3
ISSUE_URL = re.compile(r"/issues/(\d+)/?$")
NOT_SLUG = re.compile(r"[^a-z0-9]+")
SECTION_LEVEL = 2
WRITE_ACCESS_HINT = "Check that your Git credentials can write to the knowledge repository"


@dataclass(frozen=True)
class Request:
    """An approved text and its approval record, as the caller states them."""

    text: str
    type: str
    approved_hash: str
    source: str
    approved_by: str | None = None
    approved_at: str | None = None
    title: str | None = None
    issue: str | None = None
    tags: tuple[str, ...] = ()
    meta: tuple[tuple[str, str], ...] = ()
    custom_id: str | None = None
    revises: str | None = None
    supersedes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Publication:
    """The outcome of a publication."""

    state: State
    approved_hash: str
    id: str | None = None
    path: str | None = None
    base: str | None = None
    ref: str | None = None
    branch: str | None = None
    commit: str | None = None
    link: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class Prepared:
    """A publication ready to commit: the document's type, and the files to write, by path."""

    id: str
    type: str
    path: str
    title: str
    files: dict[str, str]
    message: str

    def branch(self, text_hash: str) -> str:
        return f"knowledge/{self.id}/{text_hash[:BRANCH_HASH_LENGTH]}"


def guidance(directory: Path, document_type: str) -> tuple[str | None, str | None]:
    """Return the type's template and the customer's publishing guidance, both from the base commit."""
    knowledge = connect(directory)
    config = knowledge.configuration()
    template = _template(knowledge, config, document_type)
    return template, knowledge.git.show(knowledge.base, GUIDANCE_FILE)


def publish(directory: Path, request: Request) -> Publication:
    text_hash = document.approved_hash(request.text)
    if not request.text.strip():
        raise ApprovalMismatchError("The approved text is empty")
    if text_hash != request.approved_hash:
        raise ApprovalMismatchError(
            f"The file's hash is {text_hash}, but the approved hash is {request.approved_hash}: "
            "the text changed after it was approved",
            suggestion="Have the developer approve the text as it is now",
        )
    knowledge = connect(directory, publishing=True)
    config = knowledge.configuration()
    collection = Collection(knowledge.git, knowledge.base, config)
    config.require_type(request.type)
    if request.type == "decision" and not request.source.strip():
        raise ApprovalMismatchError("Missing decision source")
    if request.type == "decision" and config.publish.require_independent_approval:
        approvals.verify(knowledge.git, knowledge.base, request.source, request.text)
    if {"source", "approved_hash"} & dict(request.meta).keys():
        raise ApprovalMismatchError("Approval fields cannot be overridden with --meta")
    existing = _existing(knowledge, collection, text_hash, request.type)
    if existing is not None:
        return existing
    prepared = _prepare(knowledge, collection, request, text_hash, Git(directory))
    return _deliver(knowledge, config, prepared, text_hash)


def _existing(knowledge: Knowledge, collection: Collection, text_hash: str, document_type: str) -> Publication | None:
    """Return the earlier publication of this text as a document of this type, when there is one.

    A publication is keyed on the text's hash within its type, so the same text under another type is not it.
    """
    common = {"approved_hash": text_hash, "base": knowledge.base, "ref": knowledge.ref}
    published = collection.with_hash(text_hash, document_type)
    if published is not None:
        commit = knowledge.git.out("log", "-1", "--format=%H", knowledge.base, "--", published.path)
        return Publication(
            State.ALREADY_PUBLISHED,
            id=published.id,
            path=published.path,
            commit=commit,
            link=knowledge.link(knowledge.base, published.path),
            **common,
        )
    branch = _publication_branch(knowledge.git, collection.config, text_hash, document_type)
    landed = collection.landed(text_hash, document_type)
    if landed is not None:
        return Publication(
            State.ALREADY_PUBLISHED,
            id=branch.document_id if branch else None,
            commit=landed,
            reason="A later revision has replaced this text on the ref branch",
            **common,
        )
    if branch is None:
        return None
    proposed = collection.unmerged(branch)
    found = {
        "id": branch.document_id,
        "path": proposed.path if proposed else None,
        "branch": branch.name,
        "commit": branch.commit,
        **common,
    }
    if not (knowledge.on_github and pullrequests.available()):
        return Publication(State.BRANCH_ONLY, link=knowledge.compare_link(branch.name), **found)
    pull = pullrequests.find(knowledge.remote.slug, branch.name)
    if pull is None:
        title = proposed.title if proposed else branch.document_id
        return _open_pull(knowledge, branch.name, branch.document_id, title, text_hash, found)
    if pull.state == pullrequests.OPEN:
        return Publication(State.PENDING, link=pull.url, **found)
    if pull.state == pullrequests.CLOSED:
        return Publication(
            State.NOT_PUBLISHED,
            link=pull.url,
            reason=f"The pull request {pull.url} for this text was closed without merging. "
            f"Reopen it, or delete the branch {branch.name} to publish again",
            **found,
        )
    raise ConflictError(
        f"The pull request {pull.url} is merged, but `{knowledge.ref}` does not contain this text",
        suggestion=f"Check which branch the pull request was merged into; `.knowledge.yaml` reads `{knowledge.ref}`",
    )


def _publication_branch(git: Git, config: Config, text_hash: str, document_type: str) -> PublicationBranch | None:
    """Return the fetched branch that proposes this text as a document of this type."""
    for branch in publication_branches(git):
        if branch.hash_prefix != text_hash[:BRANCH_HASH_LENGTH]:
            continue
        proposed = Collection(git, branch.commit, config).with_hash(text_hash, document_type)
        if proposed is not None:
            return branch
    return None


def _open_pull(
    knowledge: Knowledge, branch: str, document_id: str, title: str, text_hash: str, found: dict[str, Any]
) -> Publication:
    body = f"Publishes the approved text unchanged.\n\nDocument: {document_id}\nApproved hash: {text_hash}\n"
    try:
        url = pullrequests.open_pull(
            knowledge.remote.slug, branch, knowledge.ref, f"knowledge: {document_id} {title}", body
        )
    except pullrequests.HostError as error:
        # A concurrent run of the same publication may have opened it between our lookup and our request.
        opened = _open_pull_of(knowledge, branch)
        if opened is not None:
            return Publication(State.PENDING, link=opened.url, **found)
        return Publication(
            State.BRANCH_ONLY,
            link=knowledge.compare_link(branch),
            reason=f"The pull request could not be opened: {error}",
            **found,
        )
    return Publication(State.PENDING, link=url, **found)


def _open_pull_of(knowledge: Knowledge, branch: str) -> pullrequests.PullRequest | None:
    try:
        pull = pullrequests.find(knowledge.remote.slug, branch)
    except pullrequests.HostError:
        return None
    return pull if pull is not None and pull.state == pullrequests.OPEN else None


def _template(knowledge: Knowledge, config: Config, document_type: str) -> str | None:
    config.require_type(document_type)
    template = config.documents[document_type].template_file
    return knowledge.git.show(knowledge.base, template) if template else None


def _prepare(knowledge: Knowledge, collection: Collection, request: Request, text_hash: str, working: Git) -> Prepared:
    config = collection.config
    _check_template(_template(knowledge, config, request.type), request.text)
    approval = _approval(request, working)
    if request.revises:
        return _revision(collection, request, text_hash, approval, _target(collection, request.revises))
    originals = [_target(collection, name) for name in request.supersedes]
    if not originals:
        _check_no_candidates(knowledge, collection, request)
    return _new_document(knowledge, collection, request, text_hash, approval, originals, working)


def _check_template(template: str | None, text: str) -> None:
    """The text must already have the template's sections. A publication never restructures a body."""
    if template is None:
        return
    present = {section.heading for section in sections.split(text) if section.level == SECTION_LEVEL}
    missing = [
        section.heading
        for section in sections.split(template)
        if section.level == SECTION_LEVEL and section.heading not in present
    ]
    if missing:
        raise DocumentError(
            f"The text lacks the template's sections: {', '.join(missing)}",
            suggestion=(
                "Show the developer the text with those sections added, `n/a` as the body of one that "
                "does not apply, and publish the text they confirm"
            ),
        )


def _approval(request: Request, working: Git) -> dict[str, Any]:
    """Return who approved the text and when. The approver is a recorded fact, taken from a fixed order of sources."""
    try:
        approved_at = datetime.date.fromisoformat(request.approved_at) if request.approved_at else _today()
    except ValueError as error:
        raise KnowledgeError(
            f"`{request.approved_at}` is not a date", field="approved_at", suggestion="Use YYYY-MM-DD"
        ) from error
    approved_by = request.approved_by or pullrequests.login() or working.run("config", "user.name").stdout.strip()
    if not approved_by:
        raise KnowledgeError("Nobody is named as the approver", field="approved_by", suggestion="Pass --approved-by")
    return {"approved_by": approved_by, "approved_at": approved_at}


def _new_path(document_type: DocumentType, new_id: str, title: str, approved: datetime.date, project: str) -> str:
    """Return where a new document goes: the type's `path` pattern, filled in, under its directory."""
    slug = NOT_SLUG.sub("-", title.lower()).strip("-") or new_id.lower()
    name = document_type.path.format(
        id=new_id, slug=slug, year=f"{approved:%Y}", month=f"{approved:%m}", project=project
    )
    return f"{document_type.directory}/{name}"


def _today() -> datetime.date:
    return datetime.datetime.now(datetime.UTC).date()


def _target(collection: Collection, name: str) -> Document:
    target = collection.resolve(name)
    if target is None:
        raise AmbiguousTargetError(
            f"No valid document `{name}` exists on the ref branch",
            suggestion="Name a document by its `id`, or by its path when it has no `id`",
        )
    return target


def _check_no_candidates(knowledge: Knowledge, collection: Collection, request: Request) -> None:
    """Stop when an existing document could be what this text revises or replaces."""
    if request.custom_id and collection.resolve(request.custom_id):
        raise AmbiguousTargetError(
            f"The ID `{request.custom_id}` belongs to an existing document",
            suggestion=f"Pass --revises {request.custom_id} to publish a new revision of it, or choose another ID",
        )
    candidates = [
        found
        for found in collection.valid(collection.containing(f"source: {request.source}"))
        if found.type == request.type
        and found.meta.get("source") == request.source
        and found.meta.get("project") == knowledge.project
    ]
    if candidates:
        listing = "; ".join(f'{found.name} "{found.title}" ({found.status(collection.config)})' for found in candidates)
        raise AmbiguousTargetError(
            f"The source {request.source} already has {len(candidates)} published `{request.type}` document(s): "
            f"{listing}",
            suggestion="Pass --revises ID when the text amends one of them and the outcome is the same, "
            "--supersedes ID when the outcome changed. With more than one candidate, ask the developer which is meant",
        )


def _revision(
    collection: Collection, request: Request, text_hash: str, approval: dict[str, Any], target: Document
) -> Prepared:
    if target.type != request.type:
        raise AmbiguousTargetError("A revision must keep the original document type")
    if target.id is None:
        raise AmbiguousTargetError(
            f"`{target.path}` has no `id`, so it cannot be revised",
            suggestion=f"Publish a replacement with --supersedes {target.path}",
        )
    block, _ = document.split(collection.git.show(collection.commit, target.path))
    frontmatter = yamlio.load(block)
    frontmatter.update(approval | {"approved_hash": text_hash, "source": request.source})
    if request.title:
        frontmatter["title"] = request.title
    if request.issue:
        frontmatter["issue"] = yamlio.quoted(request.issue)
    return Prepared(
        id=target.id,
        type=request.type,
        path=target.path,
        title=str(frontmatter.get("title", target.id)),
        files={target.path: document.join(frontmatter, document.canonical(request.text))},
        message=f"knowledge: revise {target.id}",
    )


def _new_document(
    knowledge: Knowledge,
    collection: Collection,
    request: Request,
    text_hash: str,
    approval: dict[str, Any],
    originals: list[Document],
    working: Git,
) -> Prepared:
    config = collection.config
    if request.custom_id and not CUSTOM_ID.fullmatch(request.custom_id):
        raise KnowledgeError("An ID may hold letters, digits, `.`, `_`, and `-`", field="id")
    title = request.title or document.first_heading(request.text)
    if not title:
        raise KnowledgeError(
            "The text has no level-one heading to take a title from", field="title", suggestion="Pass --title"
        )
    new_id = request.custom_id or document.document_id(request.type, approval["approved_at"].isoformat(), text_hash)
    path = _new_path(config.documents[request.type], new_id, title, approval["approved_at"], knowledge.project)
    if collection.read(path) is not None:
        raise ConflictError(
            f"`{path}` already exists with another text",
            suggestion="Pass --revises to amend it, or publish under another --id or title",
        )
    issue = request.issue or (found[1] if (found := ISSUE_URL.search(request.source)) else None)
    frontmatter = yamlio.mapping()
    frontmatter.update(
        {
            "id": new_id,
            "title": title,
            "status": config.lifecycle.default_status
            if config.lifecycle.default_status in config.lifecycle.current
            else config.lifecycle.current[0],
            "project": knowledge.project,
            "repository": _working_repository(working),
            "issue": yamlio.quoted(issue) if issue else None,
            "source": request.source,
            **approval,
            "approved_hash": text_hash,
            "created": _today(),
            "tags": yamlio.flow_list(list(request.tags)),
            "supersedes": yamlio.flow_list([original.name for original in originals]),
            "superseded_by": yamlio.flow_list([]),
            "related": yamlio.flow_list([]),
            **dict(request.meta),
        }
    )
    for key in [key for key, value in frontmatter.items() if value is None]:
        del frontmatter[key]
    _check_required(frontmatter, config.documents[request.type].required_metadata)
    files = {path: document.join(frontmatter, document.canonical(request.text))}
    for original in originals:
        files[original.path] = _superseded(collection, original, new_id)
    return Prepared(
        id=new_id, type=request.type, path=path, title=title, files=files, message=f"knowledge: publish {new_id}"
    )


def _working_repository(working: Git) -> str | None:
    """Return the `owner/name` of the repository the text was approved for."""
    origin = origin_of(working)
    return origin.slug if origin else None


def _check_required(frontmatter: Any, required: tuple[str, ...]) -> None:
    missing = [name for name in required if frontmatter.get(name) in (None, "", [])]
    if missing:
        raise KnowledgeError(
            f"The configuration requires `{missing[0]}` for this document type, and none was given",
            field=missing[0],
            suggestion=(
                f"Ask the developer for it and pass --{missing[0]} or --meta {missing[0]}=VALUE, "
                "or `n/a` if they say to record `n/a`; never invent one"
            ),
        )


def _superseded(collection: Collection, original: Document, new_id: str) -> str:
    """Return the original document marked historical and linked to its replacement, body untouched."""
    config = collection.config
    if not config.lifecycle.historical:
        raise KnowledgeError(
            "`lifecycle.historical` is empty, so no status marks a replaced document",
            field="lifecycle.historical",
            suggestion="List a status such as `superseded` under `lifecycle.historical`",
        )
    block, body = document.split(collection.git.show(collection.commit, original.path))
    frontmatter = yamlio.load(block) if block else yamlio.mapping()
    frontmatter["status"] = config.lifecycle.historical[0]
    links = frontmatter.get("superseded_by")
    if links:
        links.append(new_id)
    else:
        frontmatter["superseded_by"] = yamlio.flow_list([new_id])
    return document.join(frontmatter, body)


def _deliver(knowledge: Knowledge, config: Config, prepared: Prepared, text_hash: str) -> Publication:
    """Commit the prepared files in a temporary worktree and push them by the configured strategy."""
    current = knowledge.fetched()
    _check_concurrent_edits(knowledge, current, config, prepared, text_hash)
    with current.git.worktree(current.scratch(prepared.id), current.base) as tree:
        for path, content in prepared.files.items():
            file = tree.directory / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8", newline="")
        tree.raw("add", "--", *prepared.files)
        _, staged_body = document.split(tree.raw("show", f":{prepared.path}"))
        if document.approved_hash(staged_body) != text_hash:
            raise ApprovalMismatchError("The staged document's body does not have the approved hash")
        try:
            tree.raw("commit", "--quiet", "-m", prepared.message)
        except GitError as error:
            raise KnowledgeError(f"The commit failed: {error}") from error
        if config.publish.strategy == STRATEGY_DIRECT:
            return _push_to_ref(knowledge, current, config, prepared, text_hash, tree)
        return _push_branch(current, config, prepared, text_hash, tree)


def _check_concurrent_edits(
    read: Knowledge, current: Knowledge, config: Config, prepared: Prepared, text_hash: str
) -> None:
    """Stop when a target changed after it was read, or another open publication revises the same document."""
    git = current.git
    if read.base != current.base and not git.succeeds(
        "diff", "--quiet", read.base, current.base, "--", approvals.FILE, CONFIGURATION_FILE, *prepared.files
    ):
        raise ConflictError(
            f"A document of this publication changed on `{current.ref}` between {read.base} and {current.base}",
            suggestion="Run the publication again so it starts from the new revision",
        )
    collection = Collection(git, current.base, config)
    for branch in publication_branches(git):
        other = branch.document_id == prepared.id and branch.hash_prefix != text_hash[:BRANCH_HASH_LENGTH]
        if other and collection.unmerged(branch) is not None:
            raise ConflictError(
                f"The branch {branch.name} holds another unmerged revision of {prepared.id}",
                suggestion="Merge or close that publication first",
            )


def _push_branch(knowledge: Knowledge, config: Config, prepared: Prepared, text_hash: str, tree: Git) -> Publication:
    branch = prepared.branch(text_hash)
    # The empty lease makes Git refuse the push whenever the branch already exists.
    pushed = tree.run(
        "push", "--quiet", f"--force-with-lease=refs/heads/{branch}:", "origin", f"HEAD:refs/heads/{branch}"
    )
    if pushed.returncode != 0:
        current = knowledge.fetched()
        winner = _existing(current, Collection(current.git, current.base, config), text_hash, prepared.type)
        if winner is not None:
            return winner
        raise WriteAccessError(
            f"The push of {branch} was rejected: {pushed.stderr.strip()}", suggestion=WRITE_ACCESS_HINT
        )
    found = {
        "id": prepared.id,
        "path": prepared.path,
        "branch": branch,
        "commit": tree.out("rev-parse", "HEAD"),
        "approved_hash": text_hash,
        "base": knowledge.base,
        "ref": knowledge.ref,
    }
    if knowledge.on_github and pullrequests.available():
        return _open_pull(knowledge, branch, prepared.id, prepared.title, text_hash, found)
    reason = (
        None
        if knowledge.on_github
        else f"The remote {knowledge.remote.url} is not on GitHub, so no compare link is known"
    )
    return Publication(State.BRANCH_ONLY, link=knowledge.compare_link(branch), reason=reason, **found)


def _push_to_ref(
    read: Knowledge, current: Knowledge, config: Config, prepared: Prepared, text_hash: str, tree: Git
) -> Publication:
    for _ in range(MAX_PUSH_ATTEMPTS):
        pushed = tree.run("push", "--quiet", "origin", f"HEAD:refs/heads/{current.ref}")
        if pushed.returncode == 0:
            commit = tree.out("rev-parse", "HEAD")
            return Publication(
                State.PUBLISHED,
                approved_hash=text_hash,
                id=prepared.id,
                path=prepared.path,
                base=current.base,
                ref=current.ref,
                commit=commit,
                link=current.link(commit, prepared.path),
            )
        moved = current.fetched()
        if moved.base == current.base:
            raise WriteAccessError(
                f"The push to `{current.ref}` was rejected: {pushed.stderr.strip()}", suggestion=WRITE_ACCESS_HINT
            )
        _check_concurrent_edits(read, moved, config, prepared, text_hash)
        if not tree.succeeds("rebase", "--quiet", moved.base):
            tree.run("rebase", "--abort")
            raise ConflictError(f"The publication does not apply on top of {moved.base}")
        current = moved
    raise ConflictError(
        f"`{current.ref}` kept moving during {MAX_PUSH_ATTEMPTS} push attempts", suggestion="Run it again"
    )
