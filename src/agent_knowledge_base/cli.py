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

from agent_knowledge_base import approvals, approvedtext, document, publish, scaffold, search, settings, yamlio
from agent_knowledge_base.config import CONFIGURATION_FILE
from agent_knowledge_base.connection import connect
from agent_knowledge_base.document import State
from agent_knowledge_base.errors import (
    KnowledgeError,
    MissingExtraError,
    NoSearchTermsError,
    error_text,
)
from agent_knowledge_base.git import Git, GitError
from agent_knowledge_base.index import build, distribution, engine
from agent_knowledge_base.pullrequests import HostError
from agent_knowledge_base.resources import DISTRIBUTION, PROGRAM

MCP_EXTRA = "mcp"
NONE = "none"
TYPE_PLACEHOLDER = "TYPE"
SOURCE_PLACEHOLDER = "URL"
EXIT_STOPPED = 1
SHORT_COMMIT_LENGTH = 12
PUBLISH_NEEDS = {"FILE": "file", "--approved-hash": "approved_hash", "--source": "source"}
NO_MATCH_HINT = "Nothing matched. Try other words, --all-projects, or --historical."


DESCRIPTION = "Keep a team's approved decisions in a Git knowledge repository and find them again, with the reasons."
EPILOG = "Run it in a repository that has a .knowledge.yaml file. `init` creates one."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROGRAM, description=DESCRIPTION, epilog=EPILOG)
    parser.add_argument("--version", action="version", version=version(DISTRIBUTION))
    parser.add_argument(
        "-C", dest="directory", type=Path, default=Path.cwd(), help="run as if started in this directory"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    _add_init(commands)
    _add_search(commands)
    _add_list(commands)
    _add_show(commands)
    _add_approved_text(commands)
    _add_publish(commands)
    verify = _command(commands, "verify-approvals", "check changed decisions against the trusted base")
    verify.add_argument("--base", required=True, help="the trusted base commit")
    _add_build(commands)
    _add_prune(commands)
    _command(commands, "config", "show the settings in effect and where each one comes from")
    _command(commands, "mcp", f"serve search and retrieval to an MCP client over stdio; needs the [{MCP_EXTRA}] extra")
    return parser


def _command(commands: Any, name: str, summary: str) -> argparse.ArgumentParser:
    command = commands.add_parser(name, help=summary, description=summary[0].upper() + summary[1:] + ".")
    # A handler reports a usage error with the usage of its own command.
    command.set_defaults(parser=command)
    return command


def _add_init(commands: Any) -> None:
    init = _command(commands, "init", "set up a knowledge repository, or connect a coding repository to one")
    init.add_argument("--repository", help="the knowledge repository to connect to: owner/name or a Git URL")
    init.add_argument("--project", help="the name this coding repository's documents are filed under")
    init.add_argument("--ref", help="the branch to read; the knowledge repository's default branch when omitted")
    for name, optional in scaffold.OPTIONAL_TYPES.items():
        init.add_argument(
            optional.flag,
            dest="optional_types",
            action="append_const",
            const=name,
            default=[],
            help=f"in a new knowledge repository, also define the `{name}` type, which keeps {optional.keeps}",
        )


def _add_search(commands: Any) -> None:
    find = _command(commands, "search", "search the published documents")
    find.add_argument("question", nargs="?", help="a question in plain words; short and common words are dropped")
    find.add_argument(
        "--term", action="append", default=[], help="a word, or a phrase to match in that order; repeatable"
    )
    find.add_argument("--limit", type=_at_least_one, help="return this many documents at most, best first")
    find.add_argument("--brief", action="store_true", help="print one line per document, without what an agent cites")
    _add_filters(find)


def _at_least_one(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _add_list(commands: Any) -> None:
    _add_filters(_command(commands, "list", "list the published documents, one line each"))


def _add_filters(command: argparse.ArgumentParser) -> None:
    command.add_argument("--type", help="only documents of this type, such as decision")
    command.add_argument(
        "--status", action="append", default=[], help="also return documents with this status; repeatable"
    )
    command.add_argument("--historical", action="store_true", help="also return superseded and deprecated documents")
    command.add_argument("--path-prefix", help="only documents under this path")
    command.add_argument("--all-projects", action="store_true", help="every project, not only this one")
    command.add_argument("--json", action="store_true", help="print the result as JSON")


def _add_show(commands: Any) -> None:
    show = _command(commands, "show", "print a document exactly as it was committed")
    show.add_argument("name", help="the document's ID or path")
    show.add_argument("--revision", help="a commit from a search result; the latest fetched commit when omitted")
    show.add_argument("--section", help="print this section only: its heading as a search result names it")


def _add_approved_text(commands: Any) -> None:
    text = _command(commands, "approved-text", "print the hash that identifies an approved text")
    origins = text.add_subparsers(dest="origin", required=True, metavar="origin")
    _command(origins, "new", "reserve a temporary path for the confirmed text")
    constraints = _command(origins, "constraints", "extract the approved Constraints section")
    constraints.add_argument("file", type=Path, help="the approved source")
    constraints.add_argument("--hash-only", action="store_true", help="print only the section hash for review")
    constraints.add_argument("--temporary", action="store_true", help="consume a reserved input after reading")
    file = _command(origins, "file", "a file that holds the text")
    file.add_argument("file", type=Path, help="the file")
    file.add_argument("--json", action="store_true", help="print the result as JSON")


def _add_publish(commands: Any) -> None:
    send = _command(commands, "publish", "publish an approved text, unchanged, through the configured review")
    send.add_argument("file", type=Path, nargs="?", help="the approved text")
    send.add_argument("--type", required=True, help="the document type, such as decision")
    send.add_argument("--temporary", action="store_true", help="consume the input reserved by approved-text new")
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


def _add_build(commands: Any) -> None:
    index = _command(
        commands, "build", "get the search index and the model ready, so the next search has nothing left to do"
    )
    index.add_argument(
        "--from",
        dest="archive",
        type=Path,
        metavar="FILE",
        help="a zip of an index directory another build made; start from it, not from the one published on GitHub",
    )
    index.add_argument("--json", action="store_true", help="print the report as JSON")


def _add_prune(commands: Any) -> None:
    prune = _command(
        commands,
        "prune",
        f"delete all but the newest {distribution.KEPT_ARTIFACTS} published indexes; for the workflow",
    )
    prune.add_argument("repository", help="owner/name of the knowledge repository on GitHub")


def main(arguments: list[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(arguments)
    try:
        return COMMANDS[options.command](options, options.parser)
    except KnowledgeError as error:
        print(error_text(error), file=sys.stderr)
        return EXIT_STOPPED


def _init(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if bool(options.repository) != bool(options.project):
        parser.error("--repository and --project go together")
    root = scaffold.root_of(options.directory)
    summary = scaffold.Summary()
    if options.repository and options.optional_types:
        flags = " and ".join(optional.flag for optional in scaffold.OPTIONAL_TYPES.values())
        parser.error(f"{flags} set up a knowledge repository; they do not go with --repository")
    if options.repository is None:
        scaffold.scaffold(root, summary, options.optional_types)
    else:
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
    try:
        query = search.Query.asked(options.question, options.term, limit=options.limit, **_filters(options))
    except NoSearchTermsError as error:
        parser.error(str(error))
    result = search.run(options.directory, query)
    if options.json:
        print(json.dumps(search.result_data(result), indent=2))
    else:
        print(_listing_text(result) if options.brief else _search_text(result))
    return 0


def _list(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    result = search.run(options.directory, search.Query(terms=(), **_filters(options)))
    print(json.dumps(search.result_data(result), indent=2) if options.json else _listing_text(result))
    return 0


def _filters(options: argparse.Namespace) -> dict[str, Any]:
    return {
        "type": options.type,
        "statuses": tuple(options.status),
        "historical": options.historical,
        "path_prefix": options.path_prefix,
        "all_projects": options.all_projects,
    }


def _listing_text(result: search.SearchResult) -> str:
    """Render one line per document, for a person."""
    lines = [f"Revision: {result.revision} ({result.ref})", _count(len(result.documents))]
    for found in result.documents:
        review = f"  {found.pull_request or found.branch}" if found.branch else ""
        lines.append(
            f"[{', '.join(found.labels)}] {found.entry.name}  {found.entry.title}  ({found.entry.path}){review}"
        )
    lines += _notices(result)
    if not result.documents:
        lines.append(NO_MATCH_HINT)
    return "\n".join(lines)


def _count(number: int) -> str:
    return f"{number} document" if number == 1 else f"{number} documents"


def _search_text(result: search.SearchResult) -> str:
    listed = len({found.entry.name for found in result.documents if found.reached_through is None})
    cut = f"; the list was cut at {listed}, so narrow the terms to see the rest" if result.truncated else ""
    lines = [
        f"Revision searched: {result.revision} ({result.ref})",
        f"Matched: {_count(result.total_matched)}, {listed} listed{cut}",
    ]
    for number, found in enumerate(result.documents, start=1):
        labels = ", ".join(found.labels)
        name = found.entry.name
        lines += ["", f'{number}. [{labels}] {name} "{found.entry.title}" ({found.entry.path})']
        lines.append(f"   Type: {found.entry.type}")
        if found.entry.project:
            lines.append(f"   Project: {found.entry.project}")
        if found.matched_terms:
            lines.append(f"   Matched terms: {', '.join(found.matched_terms)}")
        if found.reached_through:
            lines.append(f"   Reached through: {found.reached_through}")
        if found.superseded_by:
            lines.append(f"   Superseded by: {', '.join(found.superseded_by)}")
        if found.branch:
            lines.append(
                f"   Awaiting review on branch {found.branch}"
                + (f": {found.pull_request}" if found.pull_request else "")
            )
        lines.append(f"   Read it: {PROGRAM} show {found.entry.path} --revision {found.revision}")
        lines.append("   Source lines, the document then each section that matched; copy the ones you use:")
        lines.append(f'   - [{labels}] {name}, "{found.entry.title}": {found.link or found.entry.path}')
        for section in found.sections:
            if section.heading == found.entry.title and not section.excerpt:
                # The document's own line already cites its title.
                continue
            link = f"{found.link}#{section.anchor}" if found.link else found.entry.path
            lines.append(f'   - [{labels}] {name}, "{section.heading}": {link}')
            if section.excerpt:
                lines.append(f"     > {section.excerpt}")
    lines += _notices(result)
    if not result.documents:
        lines += ["", NO_MATCH_HINT]
    elif result.instructions:
        lines += ["", "The team's guidance for answering (wording and emphasis only):", result.instructions.strip()]
    return "\n".join(lines)


def _notices(result: search.SearchResult) -> list[str]:
    """Return what was left out of a result and why."""
    lines = [f"Invalid document, not used as evidence: {path}: {reason}" for path, reason in result.invalid_documents]
    lines += [f"Link not followed, it names no document of this repository: {link}" for link in result.unresolved_links]
    lines += [
        f"Left out: the pull request of {branch} was closed without merging" for branch in result.closed_publications
    ]
    lines += [f"Unknown configuration key, ignored: {key}" for key in result.unknown_keys]
    if result.index and (result.index.rebuilt or result.index.embedded or result.index.published_index):
        lines.append(f"Search index updated first: {_index_line(result.index)}")
    return [line for notice in lines for line in ("", notice)]


def _build(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    # The index workflow builds in a checkout of the knowledge repository, which names itself.
    knowledge = connect(options.directory, needs_project=False, own_checkout=True)
    index = distribution.refreshed(knowledge, knowledge.configuration(), options.archive, build.LATEST_ONLY)
    engine.provision(index.model)
    report = index.report
    if options.json:
        # What a workflow uploads, and under which name.
        upload = {"directory": str(build.directory_of(knowledge)), "artifact_name": distribution.INDEX_ARTIFACT}
        print(json.dumps(asdict(report) | upload, indent=2))
        return 0
    print(f"Index of {report.revision} ({knowledge.ref}): {_index_line(report)}")
    for path, reason in report.invalid:
        print(f"Invalid document, not indexed: {path}: {reason}")
    return 0


def _index_line(report: build.Report) -> str:
    rebuilt = f"built from empty ({report.rebuilt}), " if report.rebuilt else ""
    published = f". {report.published_index}" if report.published_index else ""
    return f"{rebuilt}{_count(report.embedded)} embedded, {_count(report.removed)} removed{published}"


def _prune(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    try:
        deleted = distribution.prune(options.repository)
    except HostError as error:
        raise KnowledgeError(f"Could not prune the published indexes of {options.repository}: {error}") from error
    print(f"Deleted {deleted} older published {'index' if deleted == 1 else 'indexes'} of {options.repository}.")
    return 0


def _show(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    found = search.retrieve(options.directory, options.name, options.revision, options.section)
    pending = f", pending review on {found.branch}" if found.branch else ""
    section = f', section "{found.section}"' if found.section else ""
    print(f"Document: {found.document.name} ({found.document.path}) at {found.revision}{pending}{section}\n")
    print(found.text, end="")
    return 0


def _approved_text(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if options.origin == "new":
        print(approvedtext.new_input())
        return 0
    if options.origin == "constraints":
        body = approvedtext.constraints(approvedtext.read_input(options.file, temporary=options.temporary))
        if options.hash_only:
            print(document.approved_hash(body))
        else:
            print(body, end="")
        return 0
    text = approvedtext.from_file(options.file)
    if options.json:
        print(json.dumps(asdict(text) | {"file": str(text.file)}, indent=2))
        return 0
    print(f"File: {text.file}")
    print(f"Approved hash: {text.approved_hash}")
    print(f"Publish with: {_publish_command(text)}")
    return 0


def _publish_command(text: approvedtext.ApprovedText) -> str:
    """Return the command that publishes this text, so no value is carried over by hand."""
    return shlex.join(
        [PROGRAM, "publish", str(text.file), "--type", TYPE_PLACEHOLDER, "--approved-hash", text.approved_hash]
        + ["--source", SOURCE_PLACEHOLDER]
    )


def _publish(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if options.guidance:
        template, guidance = publish.guidance(options.directory, options.type)
        print(f"Template for `{options.type}`:\n\n{template or 'none'}")
        print(f"\nThe team's guidance for publishing:\n\n{guidance or 'none'}")
        return 0
    missing = [name for name, value in PUBLISH_NEEDS.items() if not getattr(options, value)]
    if missing:
        parser.error(
            f"the following arguments are required: {', '.join(missing)}. "
            f"`{PROGRAM} approved-text file FILE` prints the hash and this command, filled in"
        )
    try:
        result = publish.publish(options.directory, _publication_request(options, parser))
    except KnowledgeError as error:
        result = publish.Publication(
            State.NOT_PUBLISHED, approved_hash=options.approved_hash, reason=error_text(error).replace("\n", " ")
        )
    print(json.dumps(asdict(result), indent=2) if options.json else _publication_text(result))
    return EXIT_STOPPED if result.state == State.NOT_PUBLISHED else 0


def _publication_request(options: argparse.Namespace, parser: argparse.ArgumentParser) -> publish.Request:
    return publish.Request(
        text=approvedtext.read_input(options.file, temporary=options.temporary),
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
        f"Base revision: {f'{_short(result.base)} ({result.ref})' if result.base else NONE}",
        f"Commit: {_short(result.commit) if result.commit else NONE}",
        f"Link: {result.link or NONE}",
    ]
    if result.reason:
        lines.append(f"{'Reason' if result.state == State.NOT_PUBLISHED else 'Note'}: {result.reason}")
    return "\n".join(lines)


def _short(commit: str) -> str:
    # A person or an agent relays this block; a full commit ID is easy to miscopy. --json carries it whole.
    return commit[:SHORT_COMMIT_LENGTH]


def _config(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    knowledge = connect(options.directory)
    chosen = knowledge.settings
    rules = knowledge.configuration()
    print("Connection")
    print(f"  repository: {knowledge.remote.name}  ({settings.source_of('repository')})")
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


def _mcp(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    try:
        from agent_knowledge_base import mcpserver
    except ImportError as error:
        if error.name != MCP_EXTRA:
            raise
        raise MissingExtraError(
            f"`{PROGRAM} mcp` needs the optional [{MCP_EXTRA}] dependencies, which are not installed",
            suggestion=f"Install them with: {scaffold.package_install_command(MCP_EXTRA)}",
        ) from error
    mcpserver.serve(options.directory)
    return 0


def _verify_approvals(options: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    git = Git(options.directory)
    try:
        base = git.out("rev-parse", "--verify", "--end-of-options", options.base + "^{commit}")
        approvals.check_changes(git, base, "HEAD")
    except GitError as error:
        raise KnowledgeError(str(error)) from error
    return 0


COMMANDS = {
    "verify-approvals": _verify_approvals,
    "config": _config,
    "init": _init,
    "search": _search,
    "list": _list,
    "show": _show,
    "approved-text": _approved_text,
    "publish": _publish,
    "build": _build,
    "prune": _prune,
    "mcp": _mcp,
}
