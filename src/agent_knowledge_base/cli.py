"""The command line: parse arguments, call the engine, render results, and set the exit code."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from typing import Any

from agent_knowledge_base import approvedtext, document, publish, scaffold, search
from agent_knowledge_base.collection import Collection, publication_branches
from agent_knowledge_base.connection import connect
from agent_knowledge_base.document import State
from agent_knowledge_base.errors import KnowledgeError
from agent_knowledge_base.resources import PACKAGE

PROGRAM = "agent-knowledge-base"
NONE = "none"
TYPE_PLACEHOLDER = "TYPE"
SOURCE_PLACEHOLDER = "URL"
EXIT_STOPPED = 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROGRAM, description=__doc__)
    parser.add_argument("--version", action="version", version=version(PACKAGE.replace("_", "-")))
    parser.add_argument("-C", dest="directory", type=Path, default=Path.cwd(), help="run as if started in this directory")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create the knowledge layout, or connect a coding repository")
    init.add_argument("--repository", help="owner/name, a Git URL, or `.` for this repository")
    init.add_argument("--project")
    init.add_argument("--ref")

    find = commands.add_parser("search", help="search the published documents")
    find.add_argument("question", nargs="?")
    find.add_argument("--term", action="append", default=[], help="a literal word or phrase; repeatable")
    find.add_argument("--type")
    find.add_argument("--status", action="append", default=[], help="also return documents with this status")
    find.add_argument("--historical", action="store_true", help="also return superseded and deprecated documents")
    find.add_argument("--path-prefix")
    find.add_argument("--all-projects", action="store_true")
    find.add_argument("--json", action="store_true")

    show = commands.add_parser("show", help="print a document as committed")
    show.add_argument("name", help="the document's id or path")
    show.add_argument("--revision", help="a commit a search result named; the base commit by default")

    text = commands.add_parser("approved-text", help="put an approved text in a file and print its hash")
    sources = text.add_subparsers(dest="origin", required=True)
    sources.add_parser("file").add_argument("file", type=Path)
    issue = sources.add_parser("issue")
    issue.add_argument("repository")
    issue.add_argument("number")
    issue.add_argument("--output", type=Path, required=True)
    pull = sources.add_parser("pull", help="a file as a merged pull request left it")
    pull.add_argument("repository")
    pull.add_argument("number")
    pull.add_argument("path")
    pull.add_argument("--output", type=Path, required=True)

    send = commands.add_parser("publish", help="publish an approved text")
    send.add_argument("file", type=Path, nargs="?")
    send.add_argument("--type", required=True)
    send.add_argument("--guidance", action="store_true", help="print the template and the publishing guidance, write nothing")
    send.add_argument("--approved-hash")
    send.add_argument("--source")
    send.add_argument("--approved-by")
    send.add_argument("--approved-at")
    send.add_argument("--title")
    send.add_argument("--issue")
    send.add_argument("--tag", action="append", default=[])
    send.add_argument("--meta", action="append", default=[], metavar="KEY=VALUE")
    send.add_argument("--id")
    target = send.add_mutually_exclusive_group()
    target.add_argument("--revises", metavar="ID")
    target.add_argument("--supersedes", action="append", default=[], metavar="ID")
    send.add_argument("--json", action="store_true")
    return parser


def main(arguments: list[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(arguments)
    try:
        return COMMANDS[options.command](options, parser)
    except KnowledgeError as error:
        print(_error_text(error), file=sys.stderr)
        return EXIT_STOPPED


def _error_text(error: KnowledgeError) -> str:
    suggestion = f"\nSuggested correction: {error.suggestion}." if error.suggestion and "Suggested correction" not in str(error) else ""
    return f"{error}{suggestion}"


def _init(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if bool(options.repository) != bool(options.project):
        parser.error("--repository and --project go together")
    root = scaffold.root_of(options.directory)
    summary = scaffold.Summary()
    if options.repository is None or options.repository == ".":
        scaffold.scaffold(root, summary)
    if options.repository:
        scaffold.connect(root, options.repository, options.project, options.ref, summary)
    for path, action in summary.files:
        print(f"{action}: {path}")
    for note in summary.notes:
        print(note)
    if summary.documents is not None:
        print(f"Documents: {summary.documents}")
        print(f"Without an explicit status: {summary.without_status}")
        print(f"Without an approval record: {summary.without_approval}")
    for conflict in summary.conflicts:
        print(conflict, file=sys.stderr)
    print("Nothing was committed. Review the files and commit them through your usual review.")
    return EXIT_STOPPED if summary.conflicts else 0


def _search(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    terms = search.terms_of(options.question, options.term)
    if not terms:
        parser.error("give a question or at least one --term")
    knowledge = connect(options.directory)
    query = search.Query(
        terms=terms,
        type=options.type,
        statuses=tuple(options.status),
        historical=options.historical,
        path_prefix=options.path_prefix,
        all_projects=options.all_projects,
    )
    result = search.search(knowledge, knowledge.configuration(), query)
    print(json.dumps(_search_json(result), indent=2) if options.json else _search_text(result))
    return 0


def _search_json(result: search.SearchResult) -> dict[str, Any]:
    data = asdict(result)
    data["documents"] = [
        {
            "path": found.document.path,
            "id": found.document.id,
            "title": found.document.title,
            "type": found.document.type,
            "project": found.document.meta.get("project"),
            "metadata": found.document.meta,
            **{key: value for key, value in asdict(found).items() if key != "document"},
        }
        for found in result.documents
    ]
    return data


def _search_text(result: search.SearchResult) -> str:
    listed = sum(1 for found in result.documents if found.branch is None and found.reached_through is None)
    cut = "; the list was cut at search.max_results, so narrow the terms to see the rest" if result.truncated else ""
    lines = [
        f"Revision searched: {result.revision} ({result.ref})",
        f"Matched: {result.total_matched} documents, {listed} listed{cut}",
    ]
    for number, found in enumerate(result.documents, start=1):
        labels = ", ".join(found.labels)
        name = found.document.name
        lines += ["", f"{number}. [{labels}] {name} \"{found.document.title}\" ({found.document.path})"]
        if found.document.meta.get("project"):
            lines.append(f"   Project: {found.document.meta['project']}")
        if found.matched_terms:
            lines.append(f"   Matched terms: {', '.join(found.matched_terms)}")
        if found.reached_through:
            lines.append(f"   Reached through: {found.reached_through}")
        if found.superseded_by:
            lines.append(f"   Superseded by: {', '.join(found.superseded_by)}")
        if found.branch:
            lines.append(f"   Awaiting review on branch {found.branch}" + (f": {found.pull_request}" if found.pull_request else ""))
        lines.append(f"   Read it: {PROGRAM} show {found.document.path} --revision {found.revision}")
        lines.append("   Source lines, one per section; copy the ones you use:")
        for section in found.sections:
            mark = "  (matches)" if section.matched else ""
            lines.append(f"   - [{labels}] {name}, \"{section.heading}\": {section.link or found.document.path}{mark}")
        if not found.sections:
            lines.append(f"   - [{labels}] {name}, \"{found.document.title}\": {found.link or found.document.path}")
    for path, reason in result.invalid_documents:
        lines += ["", f"Invalid document, not used as evidence: {path}: {reason}"]
    for link in result.unresolved_links:
        lines += ["", f"Link not followed, it names no document of this repository: {link}"]
    for branch in result.closed_publications:
        lines += ["", f"Left out: the pull request of {branch} was closed without merging"]
    for key in result.unknown_keys:
        lines += ["", f"Unknown configuration key, ignored: {key}"]
    if result.instructions:
        lines += ["", "Customer guidance for answering (wording and emphasis only):", result.instructions.strip()]
    return "\n".join(lines)


def _show(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    knowledge = connect(options.directory)
    revision = options.revision or knowledge.base
    allowed = {knowledge.base, *(branch.commit for branch in publication_branches(knowledge.git))}
    if revision not in allowed:
        raise KnowledgeError(
            f"{revision} is neither the base commit nor a publication branch",
            suggestion="Use the revision a search result names",
        )
    found = Collection(knowledge.git, revision, knowledge.configuration()).resolve(options.name)
    if found is None:
        raise KnowledgeError(f"No valid document `{options.name}` exists at {revision}")
    print(f"Document: {found.name} ({found.path}) at {revision}\n")
    print(knowledge.git.show(revision, found.path), end="")
    return 0


def _approved_text(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if options.origin == "file":
        text = approvedtext.from_file(options.file)
    elif options.origin == "issue":
        text = approvedtext.from_issue(options.repository, options.number, options.output)
    else:
        text = approvedtext.from_merged_pull(
            options.directory, options.repository, options.number, options.path, options.output
        )
    print(f"File: {text.file}")
    print(f"Approved hash: {text.approved_hash}")
    for label, value in (("Source", text.source), ("Approved by", text.approved_by), ("Approved at", text.approved_at)):
        if value:
            print(f"{label}: {value}")
    print(f"Publish with: {_publish_command(text)}")
    return 0


def _publish_command(text: approvedtext.ApprovedText) -> str:
    """Return the command that publishes this text, so no value is carried over by hand."""
    known = (("--approved-by", text.approved_by), ("--approved-at", text.approved_at))
    record = [part for flag, value in known if value for part in (flag, value)]
    return shlex.join(
        [PROGRAM, "publish", str(text.file), "--type", TYPE_PLACEHOLDER, "--approved-hash", text.approved_hash]
        + ["--source", text.source or SOURCE_PLACEHOLDER, *record]
    )


def _publish(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if options.guidance:
        template, guidance = publish.guidance(options.directory, options.type)
        print(f"Template for `{options.type}`:\n\n{template or 'none'}")
        print(f"\nCustomer guidance for publishing:\n\n{guidance or 'none'}")
        return 0
    if not (options.file and options.approved_hash and options.source):
        parser.error("publish needs FILE, --approved-hash, and --source")
    try:
        text = options.file.read_text(encoding="utf-8")
    except OSError as error:
        parser.error(f"cannot read {options.file}: {error.strerror}")
    request = publish.Request(
        text=text,
        type=options.type,
        approved_hash=options.approved_hash,
        source=options.source,
        approved_by=options.approved_by,
        approved_at=options.approved_at,
        title=options.title,
        issue=options.issue,
        tags=tuple(options.tag),
        meta=tuple(_pair(entry, parser) for entry in options.meta),
        custom_id=options.id,
        revises=options.revises,
        supersedes=tuple(options.supersedes),
    )
    try:
        result = publish.publish(options.directory, request)
    except KnowledgeError as error:
        result = publish.Publication(
            State.NOT_PUBLISHED, approved_hash=document.approved_hash(text), reason=_error_text(error).replace("\n", " ")
        )
    print(json.dumps(asdict(result), indent=2) if options.json else _publication_text(result))
    return EXIT_STOPPED if result.state == State.NOT_PUBLISHED else 0


def _pair(entry: str, parser: argparse.ArgumentParser) -> tuple[str, str]:
    key, separator, value = entry.partition("=")
    if not (key and separator):
        parser.error(f"--meta takes KEY=VALUE, not `{entry}`")
    return key, value


def _publication_text(result: publish.Publication) -> str:
    """Render the result block. Callers relay it unchanged."""
    located = f"{result.id or NONE} ({result.path})" if result.path else result.id or NONE
    lines = [
        f"Publication: {result.state}",
        f"Document: {located}",
        f"Approved hash: {result.approved_hash}",
        f"Base revision: {f'{result.base} ({result.ref})' if result.base else NONE}",
        f"Commit: {result.commit or NONE}",
        f"Link: {result.link or NONE}",
    ]
    if result.reason:
        lines.append(f"{'Reason' if result.state == State.NOT_PUBLISHED else 'Note'}: {result.reason}")
    return "\n".join(lines)


COMMANDS = {
    "init": _init,
    "search": _search,
    "show": _show,
    "approved-text": _approved_text,
    "publish": _publish,
}
