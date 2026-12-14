"""The command line: parse arguments, call the engine, render results, and set the exit code."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import textwrap
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from typing import Any

from agent_knowledge_base import approvedtext, document, publish, scaffold, search, settings, yamlio
from agent_knowledge_base.config import CONFIGURATION_FILE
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


DESCRIPTION = "Save approved plans in a Git knowledge repository and find them again, with the reasons."
EPILOG = "Run it in a repository that has a .knowledge.yaml file. `init` creates one."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROGRAM, description=DESCRIPTION, epilog=EPILOG)
    parser.add_argument("--version", action="version", version=version(PACKAGE.replace("_", "-")))
    parser.add_argument("-C", dest="directory", type=Path, default=Path.cwd(), help="run as if started in this directory")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    _add_init(commands)
    _add_search(commands)
    _add_show(commands)
    _add_approved_text(commands)
    _add_publish(commands)
    _command(commands, "config", "show the settings in effect and where each one comes from")
    return parser


def _command(commands: Any, name: str, summary: str) -> argparse.ArgumentParser:
    return commands.add_parser(name, help=summary, description=summary[0].upper() + summary[1:] + ".")


def _add_init(commands: Any) -> None:
    init = _command(commands, "init", "set up a knowledge repository, or connect a coding repository to one")
    init.add_argument("--repository", help="the knowledge repository: owner/name, a Git URL, or `.` for this repository")
    init.add_argument("--project", help="the name this coding repository's documents are filed under")
    init.add_argument("--ref", help="the branch to read; the knowledge repository's default branch when omitted")


def _add_search(commands: Any) -> None:
    find = _command(commands, "search", "search the published documents")
    find.add_argument("question", nargs="?", help="a question in plain words; short and common words are dropped")
    find.add_argument("--term", action="append", default=[], help="a word or phrase to match exactly; repeatable")
    find.add_argument("--type", help="only documents of this type, such as plan")
    find.add_argument("--status", action="append", default=[], help="also return documents with this status; repeatable")
    find.add_argument("--historical", action="store_true", help="also return superseded and deprecated documents")
    find.add_argument("--path-prefix", help="only documents under this path")
    find.add_argument("--all-projects", action="store_true", help="search every project, not only this one")
    find.add_argument("--json", action="store_true", help="print the result as JSON")


def _add_show(commands: Any) -> None:
    show = _command(commands, "show", "print a document exactly as it was committed")
    show.add_argument("name", help="the document's ID or path")
    show.add_argument("--revision", help="a commit from a search result; the latest fetched commit when omitted")


def _add_approved_text(commands: Any) -> None:
    text = _command(commands, "approved-text", "fetch an approved text and print the hash that identifies it")
    sources = text.add_subparsers(dest="origin", required=True, metavar="origin")
    _command(sources, "file", "a file you already have").add_argument("file", type=Path, help="the file")
    issue = _command(sources, "issue", "the description of a GitHub issue")
    pull = _command(sources, "pull", "a file as a merged pull request left it")
    for origin in (issue, pull):
        origin.add_argument("repository", help="owner/name")
        origin.add_argument("number", help="the issue or pull request number")
    pull.add_argument("path", help="the file's path in that repository")
    for origin in (issue, pull):
        origin.add_argument("--output", type=Path, required=True, help="where to write the text")


def _add_publish(commands: Any) -> None:
    send = _command(commands, "publish", "publish an approved text, unchanged, through the configured review")
    send.add_argument("file", type=Path, nargs="?", help="the approved text")
    send.add_argument("--type", required=True, help="the document type, such as plan")
    send.add_argument("--guidance", action="store_true", help="print the type's template and guidance; publish nothing")
    send.add_argument("--approved-hash", help="the hash `approved-text` printed; the file must still match it")
    send.add_argument("--source", help="the URL of the approved text or of its tracker issue")
    send.add_argument("--approved-by", help="who approved it; the signed-in GitHub account when omitted")
    send.add_argument("--approved-at", help="the approval date, YYYY-MM-DD; today when omitted")
    send.add_argument("--title", help="a title, for a text with no level-one heading")
    send.add_argument("--issue", help="the tracker identifier, when the source is not an issue URL")
    send.add_argument("--tag", action="append", default=[], help="a tag; repeatable")
    send.add_argument("--meta", action="append", default=[], metavar="KEY=VALUE", help="another field; repeatable")
    send.add_argument("--id", help="an ID of your own, in place of the generated one")
    target = send.add_mutually_exclusive_group()
    target.add_argument("--revises", metavar="ID", help="the published document this text amends")
    target.add_argument("--supersedes", action="append", default=[], metavar="ID", help="a document this text replaces")
    send.add_argument("--json", action="store_true", help="print the result as JSON")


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
    listed = len({found.document.name for found in result.documents if found.reached_through is None})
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


def _config(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    knowledge = connect(options.directory)
    chosen = knowledge.settings
    rules = knowledge.configuration()
    print("Connection")
    print(f"  repository: {knowledge.remote.slug or knowledge.remote.url}  ({settings.source_of('repository')})")
    print(f"  project: {knowledge.project}  ({settings.source_of('project')})")
    print(f"  ref: {knowledge.ref}  ({settings.source_of('ref') if chosen.ref else 'the default branch'})")
    print(f"  cache: {chosen.cache_root}")
    print(f"Rules from {CONFIGURATION_FILE} at {knowledge.base}")
    print(textwrap.indent(yamlio.dump(rules.model_dump()), "  "), end="")
    for name in chosen.search_overrides:
        print(f"  search.{name} is set by {settings.variable(settings.SEARCH_PREFIX + name)}")
    print("Environment variables")
    for field in settings.Settings.model_fields:
        print(f"  {settings.variable(field)}")
    return 0


COMMANDS = {
    "config": _config,
    "init": _init,
    "search": _search,
    "show": _show,
    "approved-text": _approved_text,
    "publish": _publish,
}
