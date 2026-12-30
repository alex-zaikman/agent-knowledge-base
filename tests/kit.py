"""Kit: local Git remotes with a GitHub peer, the command and skill runners, and result parsing."""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from agent_knowledge_base.resources import workflow_instructions
from tests.paths import REPO_ROOT, SAMPLE_COLLECTION, SKILL_NAMES, SKILLS_ROOT
from tests.peer import HOST, GitHubPeer
from tests.skills import split_frontmatter

logger = logging.getLogger(__name__)

# The cheapest current Claude model at the lowest effort: skills that hold
# there hold on stronger models.
MODEL = "claude-haiku-5-5"
EFFORT = "low"
MAX_BUDGET_USD = "2.00"
RUN_TIMEOUT_SECONDS = 1200
COMMAND = "agent-knowledge-base"
ALLOWED_TOOLS = (
    "Skill",
    "Read",
    "Write",
    "Edit",
    "Glob",
    "Grep",
    f"Bash({COMMAND} *)",
)
SHELL_TOOL = "Bash"
# The file a headless Claude Code session loads its project instructions from.
INSTRUCTION_FILE = "CLAUDE.md"
HOST_DIRECTORIES = (".git", ".claude")

REF_BRANCH = "main"
KNOWLEDGE_REPOSITORY = "acme/knowledge"
CODING_REPOSITORY = "acme/app"
PROJECT = "agent-mesh"
HOOKS_DIRECTORY = "hooks"
CACHE_HOME = "cache"
CACHE_NAME = "agent-knowledge-base"
# The artifact name the documentation gives readers and other CI systems.
INDEX_ARTIFACT = "agent-knowledge-base-index"
INDEX_MANIFEST = "manifest.json"
TEST_MODEL = "hashed-words"
REAL_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
PACKAGE = "agent_knowledge_base"
APPROVED_AT = "2026-12-01"
CONNECTION_FILE = ".knowledge.yaml"
CONFIGURATION_FILE = ".knowledge/config.yaml"
DECISION = "decision"
# The types a knowledge repository can turn on, as `init --with-plans` and `init --with-docs` define them.
PLAN_TYPE = {"plan": {"directory": "plans", "required_metadata": ["project", "issue", "status"]}}
DOC_TYPE = {"doc": {"directory": "docs"}}
# The sample collection holds a file under each; its configuration defines `decision` alone.
DOCUMENT_DIRECTORIES = ("decisions", "plans", "docs")
LINK_PATH = re.compile(r"/blob/[0-9a-f]{40}/(?P<path>[^#]+)")
FAKE_GH = REPO_ROOT / "tests" / "fake_gh"
COMMIT_DATE = "2026-12-01T12:00:00Z"
HASH12 = 12

PUBLICATION_FIELDS = ("Publication", "Document", "Approved hash", "Base revision", "Commit", "Link", "Reason", "Note")
SOURCE_LINE = re.compile(r'^- \[(?P<labels>[^\]]+)\] (?P<document>[^,]+), "(?P<heading>[^"]+)": (?P<link>\S+)')
REVISION_LINE = re.compile(r"^Revision searched: (?P<revision>[0-9a-f]{40}) \((?P<ref>[^)]+)\)", re.MULTILINE)
MATCHED_LINE = re.compile(r"^Matched: (?P<matched>\d+) documents?, (?P<read>\d+) read in full", re.MULTILINE)
FENCE_OR_EMPHASIS = re.compile(r"[`*]")
FENCED_BLOCK = re.compile(r"^(?P<fence>`{3,})[^\n]*\n(?P<text>.*?)^(?P=fence)[ \t]*$", re.DOTALL | re.MULTILINE)


ManifestEdit = Callable[[dict[str, Any]], None]


@dataclass(frozen=True)
class Workspace:
    """One test's repositories, GitHub peer, and the environment a run sees."""

    root: Path
    env: dict[str, str]
    peer: GitHubPeer
    knowledge_remote: Path
    coding_remote: Path
    coding: Path

    def with_env(self, **values: str) -> Workspace:
        """Return this workspace as a run with other environment variables sees it."""
        return replace(self, env=self.env | values)

    def machine(self, name: str) -> Workspace:
        """Return this workspace as another machine sees it: the same remotes and GitHub, and an empty cache."""
        return self.with_env(XDG_CACHE_HOME=str(self.root / f"{CACHE_HOME}-{name}"))

    def index_directory(self, repository: str = KNOWLEDGE_REPOSITORY) -> Path:
        """Return where this machine keeps the search index of a knowledge repository."""
        return Path(self.env["XDG_CACHE_HOME"]) / CACHE_NAME / "index" / HOST / repository

    def index_archive(self, name: str, edit: ManifestEdit | None = None) -> Path:
        """Build the index on this machine and return a zip of its directory, as the index workflow uploads it.

        `edit` changes the manifest in the archive, to stand for an index another setup built.
        """
        directory = Path(self.run_json("build")["directory"])
        archive = self.root / "scratch" / f"{name}.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            for file in sorted(path for path in directory.rglob("*") if path.is_file()):
                content = file.read_bytes()
                if edit and file.name == INDEX_MANIFEST:
                    manifest = json.loads(content)
                    edit(manifest)
                    content = json.dumps(manifest).encode()
                bundle.writestr(str(file.relative_to(directory)), content)
        return archive

    def publish_index(self, name: str = "published", edit: ManifestEdit | None = None, **run: Any) -> dict[str, Any]:
        """Build the index on a machine of its own, as CI does, upload it to the peer, and return the artifact."""
        archive = self.machine(f"ci-{name}").index_archive(name, edit)
        number = self.peer.add_artifact(KNOWLEDGE_REPOSITORY, INDEX_ARTIFACT, archive, **run)
        return self.peer.artifact(KNOWLEDGE_REPOSITORY, str(number))

    def git_output(self, repository: Path, *arguments: str) -> str:
        """Run Git in a repository with fixed commit dates and return its exact output."""
        completed = subprocess.run(
            ["git", "-C", str(repository), *arguments],
            env=self.env | {"GIT_AUTHOR_DATE": COMMIT_DATE, "GIT_COMMITTER_DATE": COMMIT_DATE},
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout

    def git(self, repository: Path, *arguments: str) -> str:
        """Run Git in a repository and return its output without surrounding whitespace."""
        return self.git_output(repository, *arguments).strip()

    def refs(self, repository: Path) -> dict[str, str]:
        """Return every ref of a repository with its commit."""
        listing = self.git(repository, "for-each-ref", "--format=%(refname) %(objectname)")
        return dict(line.split(" ") for line in listing.splitlines())

    def document(self, repository: Path, revision: str, path: str) -> tuple[dict[str, Any], str]:
        """Return a document's frontmatter and body as committed at a revision."""
        frontmatter, body = split_frontmatter(self.git_output(repository, "show", f"{revision}:{path}"))
        return plain(frontmatter), body

    def paths(self, repository: Path, revision: str, directory: str) -> list[str]:
        """Return the files a revision holds under a directory."""
        return self.git(repository, "ls-tree", "-r", "--name-only", revision, "--", directory).splitlines()

    def commit(self, remote: Path, files: dict[str, str | bytes | None], message: str, branch: str = REF_BRANCH) -> str:
        """Commit file contents (None deletes; bytes are written as they are) on top of a remote branch."""
        clone = self.root / "scratch" / f"clone-{len(list((self.root / 'scratch').glob('clone-*')))}"
        clone.parent.mkdir(exist_ok=True)
        self.git(self.root, "clone", "--quiet", "--branch", branch, str(remote), str(clone))
        for path, content in files.items():
            target = clone / path
            if content is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git(clone, "add", "--all")
        self.git(clone, "commit", "--quiet", "-m", message)
        self.git(clone, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
        return self.git(clone, "rev-parse", "HEAD")

    def approve(self, source: str, text: str, *, plan: bool = False) -> None:
        """Simulate a reviewer merging an approval independently of the publishing agent."""
        path = ".knowledge/approvals.yaml"
        records = {}
        if path in self.paths(self.knowledge_remote, REF_BRANCH, ".knowledge"):
            records = yaml.safe_load(self.git_output(self.knowledge_remote, "show", f"{REF_BRANCH}:{path}")) or {}
        field = "constraints_hash" if plan else "decision_hash"
        records[source] = {field: approved_hash(text)}
        self.commit(self.knowledge_remote, {path: yaml.safe_dump(records)}, "Approve the source")

    def configure(self, remote: Path, branch: str = REF_BRANCH, **sections: dict[str, Any]) -> str:
        """Commit the sample configuration with some sections' keys replaced, and return the commit."""
        files = {CONFIGURATION_FILE: changed_configuration(**sections)}
        return self.commit(remote, files, "Change the configuration", branch)

    def remote_state(self, repository: str = KNOWLEDGE_REPOSITORY) -> dict[str, Any]:
        """Return everything a publication can change on the host: the refs and the pull requests."""
        remote = self.peer.remotes_root / f"{repository}.git"
        return {"refs": self.refs(remote), "pulls": self.peer.pulls(repository)}

    def commit_on_first_push(self, files: dict[str, str]) -> str:
        """Hold the next push at its pre-push hook until a competing commit is on the ref branch.

        Returns the competing commit.
        """
        intruder = self.root / "scratch" / "intruder"
        marker = self.root / "scratch" / "intruded"
        self.git(self.root, "clone", "--quiet", str(self.knowledge_remote), str(intruder))
        for path, content in files.items():
            (intruder / path).write_text(content)
        self.git(intruder, "commit", "--quiet", "--all", "-m", "A competing change")
        install_hook(
            self.root / HOOKS_DIRECTORY / "pre-push",
            f'[ -e "{marker}" ] && exit 0\n: > "{marker}"\n'
            "unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX\n"
            f'git -C "{intruder}" push --quiet origin HEAD:refs/heads/{REF_BRANCH}',
        )
        return self.git(intruder, "rev-parse", "HEAD")

    def deny_pushes(self) -> None:
        """Make the knowledge remote refuse every push, as a read-only credential would."""
        hooks = self.knowledge_remote / "deny"
        install_hook(
            hooks / "pre-receive",
            'echo "permission denied: this account has read-only access" >&2\nexit 1',
        )
        # The remote names its own hooks directory; the global one would mask a hook placed in hooks/.
        self.git(self.knowledge_remote, "config", "core.hooksPath", str(hooks))

    def publication_branch(self, path: str, frontmatter: dict[str, Any], approved_text: str) -> str:
        """Push a document as its publication branch, as the skill would, and return the branch."""
        branch = f"knowledge/{frontmatter['id']}/{frontmatter['approved_hash'][:HASH12]}"
        self.git(self.knowledge_remote, "branch", branch, REF_BRANCH)
        self.commit(
            self.knowledge_remote,
            {path: compose(frontmatter, approved_text)},
            f"knowledge: publish {frontmatter['id']}",
            branch,
        )
        return branch

    def merge(self, repository: str, number: int, squash: bool = False) -> str:
        """Merge a pull request on the remote, keep its branch, and return the merge commit."""
        remote = self.peer.remotes_root / f"{repository}.git"
        pull = self.peer.pull(repository, str(number))
        clone = self.root / "scratch" / f"merge-{repository.replace('/', '-')}-{number}"
        self.git(self.root, "clone", "--quiet", "--branch", pull["baseRefName"], str(remote), str(clone))
        head = f"origin/{pull['headRefName']}"
        if squash:
            self.git(clone, "merge", "--quiet", "--squash", head)
            self.git(clone, "commit", "--quiet", "-m", pull["title"])
        else:
            self.git(clone, "merge", "--quiet", "--no-ff", "-m", pull["title"], head)
        self.git(clone, "push", "--quiet", "origin", f"HEAD:refs/heads/{pull['baseRefName']}")
        merge_commit = self.git(clone, "rev-parse", "HEAD")
        self.peer.mark_merged(repository, number, merge_commit)
        return merge_commit

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run the command in the coding repository and return the finished process."""
        return subprocess.run(
            [sys.executable, "-m", PACKAGE, *arguments],
            cwd=self.coding,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )

    def publish(self, file: Path, text: str, source: str, *flags: str, document_type: str = DECISION) -> dict[str, str]:
        """Publish a file whose approved text is `text`, and return the fields of the result block."""
        completed = self.run(
            "publish",
            str(file),
            "--type",
            document_type,
            "--approved-hash",
            approved_hash(text),
            "--source",
            source,
            "--approved-at",
            APPROVED_AT,
            *flags,
        )
        result = publication(completed.stdout)
        assert result, completed.stderr
        assert (completed.returncode != 0) == (result["Publication"] == "not published")
        return result

    @asynccontextmanager
    async def mcp_session(self, mode: str = "auto", directory: Path | None = None) -> AsyncIterator[Any]:
        """Start `agent-knowledge-base mcp` as a subprocess, as a host does, and yield a client session with it."""
        from mcp import Client, StdioServerParameters

        server = StdioServerParameters(
            command=sys.executable, args=["-m", PACKAGE, "mcp"], cwd=directory or self.coding, env=self.env
        )
        async with Client(server, mode=mode) as client:
            yield client

    def search(self, *arguments: str) -> dict[str, Any]:
        """Search and return the structured result."""
        return self.run_json("search", *arguments)

    def run_json(self, *arguments: str) -> dict[str, Any]:
        """Run a command with `--json` and return what it printed."""
        completed = self.run(*arguments, "--json")
        assert completed.returncode == 0, completed.stderr
        return json.loads(completed.stdout)

    def run_skill(
        self,
        prompt: str,
        allowed_tools: tuple[str, ...] = ALLOWED_TOOLS,
        mcp_config: Path | None = None,
        resume: str | None = None,
    ) -> AgentRun:
        """Run one turn of a headless Claude Code session in the coding repository.

        `mcp_config` names a file of MCP servers for the session; otherwise it has none. `resume` names the
        session this turn continues; without it the turn starts a new one.
        """
        servers = ["--mcp-config", str(mcp_config)] if mcp_config else []
        continued = ["--resume", resume] if resume else []
        completed = subprocess.run(
            [
                "claude",
                "--print",
                prompt,
                *continued,
                # One JSON event a line, the tool calls among them. `--print` gives this format only with `--verbose`.
                "--output-format",
                "stream-json",
                "--verbose",
                "--model",
                MODEL,
                "--effort",
                EFFORT,
                "--setting-sources",
                "project",
                "--strict-mcp-config",
                "--permission-mode",
                "dontAsk",
                *servers,
                "--allowedTools",
                *allowed_tools,
                "--max-budget-usd",
                MAX_BUDGET_USD,
            ],
            cwd=self.coding,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT_SECONDS,
            check=False,
        )
        events = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
        outcome = next(event for event in reversed(events) if event["type"] == "result")
        run = AgentRun(text=outcome["result"], tool_calls=tool_calls(events), session=outcome["session_id"])
        logger.info(
            "agent run ($%s, %s turns), called %s, denied %s:\n%s",
            outcome["total_cost_usd"],
            outcome["num_turns"],
            [call.name for call in run.tool_calls],
            [denial["tool_input"] for denial in outcome["permission_denials"]],
            run.text,
        )
        if outcome["is_error"]:
            raise RuntimeError(f"the agent run failed: {run.text}")
        return run

    def reply(self, earlier: AgentRun, answer: str, **options: Any) -> AgentRun:
        """Give the developer's answer to the question a run ended with."""
        if SESSIONS_CONTINUE:
            return self.run_skill(answer, resume=earlier.session, **options)
        return self.run_skill(quoting(earlier, answer), **options)

    def install_instructions(self) -> None:
        """Commit the workflow instructions `init` installs where the headless session loads them."""
        (self.coding / INSTRUCTION_FILE).write_text(workflow_instructions())
        self.git(self.coding, "add", INSTRUCTION_FILE)
        self.git(self.coding, "commit", "--quiet", "-m", "Add the workflow instructions")

    def working_files(self) -> set[str]:
        """Return every file of the coding repository, tracked or not, outside Git's and the host's own directories."""
        files = (path.relative_to(self.coding) for path in self.coding.rglob("*") if path.is_file())
        return {str(file) for file in files if file.parts[0] not in HOST_DIRECTORIES}


# The two things the paid tests assume of `claude --print`, each checked by tests/evals/test_harness.py. Neither
# could be run when these helpers were written. Run that module first, and set to False the one whose check fails:
# - TOOL_CALLS_VISIBLE: `--output-format stream-json` carries the session's tool calls. When False, the tests
#   marked `needs_tool_calls` are skipped.
# - SESSIONS_CONTINUE: a second turn with `--resume` sees the first. When False, `reply` starts a new session that
#   quotes what the first turn showed.
TOOL_CALLS_VISIBLE = True
SESSIONS_CONTINUE = True
needs_tool_calls = pytest.mark.skipif(not TOOL_CALLS_VISIBLE, reason="the run does not report its tool calls")


@dataclass(frozen=True)
class ToolCall:
    """One tool a session called, with the input it gave."""

    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class AgentRun:
    """One turn of a headless session: its final text, the tools it called, and the session it belongs to."""

    text: str
    tool_calls: tuple[ToolCall, ...]
    session: str

    @property
    def commands(self) -> list[str]:
        """Return the shell commands the turn ran, in order."""
        return [call.input.get("command", "") for call in self.tool_calls if call.name == SHELL_TOOL]

    def ran(self, *arguments: str) -> list[str]:
        """Return the turn's runs of the command that start with these arguments."""
        start = " ".join((COMMAND, *arguments))
        return [command for command in self.commands if command.startswith(start)]


def tool_calls(events: list[dict[str, Any]]) -> tuple[ToolCall, ...]:
    """Return the tool calls in a `stream-json` transcript: the `tool_use` blocks of its assistant messages."""
    return tuple(
        ToolCall(block["name"], block["input"])
        for event in events
        if event["type"] == "assistant"
        for block in event["message"]["content"]
        if block["type"] == "tool_use"
    )


def quoting(earlier: AgentRun, answer: str) -> str:
    """Return a first message that stands for a second turn: what the run showed, then the developer's answer."""
    return f"Earlier in this work you wrote this to me:\n\n{earlier.text}\n\nMy answer: {answer}"


def shown_text(text: str) -> str | None:
    """Return the document a run showed for confirmation: its last fenced block that opens with a title."""
    blocks = [found["text"] for found in FENCED_BLOCK.finditer(text) if found["text"].startswith("# ")]
    return blocks[-1] if blocks else None


def plain(frontmatter: dict[str, Any]) -> dict[str, Any]:
    """Return frontmatter with YAML dates as the ISO strings they were written as."""
    return {key: value.isoformat() if isinstance(value, datetime.date) else value for key, value in frontmatter.items()}


def install_hook(hook: Path, body: str) -> None:
    """Write an executable Git hook."""
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{body}\n")
    hook.chmod(0o755)


def approved_hash(text: str) -> str:
    """Return the approval hash of a text, computed independently of the bundled script."""
    canonical = text.replace("\r", "").rstrip("\n") + "\n"
    return hashlib.sha256(canonical.encode()).hexdigest()


def compose(frontmatter: dict[str, Any], approved_text: str) -> str:
    """Return a published document: the frontmatter block, then the canonical body."""
    block = yaml.safe_dump(frontmatter, sort_keys=False, default_flow_style=None, width=1000)
    return f"---\n{block}---\n" + approved_text.rstrip("\n") + "\n"


def published_frontmatter(document_id: str, approved_text: str, source: str, **changes: Any) -> dict[str, Any]:
    """Return the frontmatter the skill writes for a new document, for seeding a remote."""
    approved_at = f"{document_id[-15:-11]}-{document_id[-11:-9]}-{document_id[-9:-7]}"
    return {
        "id": document_id,
        "title": approved_text.splitlines()[0].removeprefix("# "),
        "status": "active",
        "project": PROJECT,
        "repository": CODING_REPOSITORY,
        "issue": source.rsplit("/", 1)[-1],
        "source": source,
        "approved_by": "dev-user",
        "approved_at": approved_at,
        "approved_hash": approved_hash(approved_text),
        "created": approved_at,
        "tags": [],
        "supersedes": [],
        "superseded_by": [],
        "related": [],
    } | changes


@dataclass(frozen=True)
class SampleDocument:
    """A document of the sample collection."""

    path: str
    frontmatter: dict[str, Any]
    body: str

    @property
    def id(self) -> str:
        return self.frontmatter["id"]


def sample_document(title: str) -> SampleDocument:
    """Return the sample collection's document with a title."""
    for directory in DOCUMENT_DIRECTORIES:
        for file in (SAMPLE_COLLECTION / directory).glob("*.md"):
            frontmatter, body = split_frontmatter(file.read_text())
            if frontmatter.get("title") == title:
                return SampleDocument(str(file.relative_to(SAMPLE_COLLECTION)), plain(frontmatter), body)
    raise LookupError(title)


def changed_configuration(**sections: dict[str, Any]) -> str:
    """Return the sample configuration as YAML with some sections' keys replaced."""
    configuration = yaml.safe_load((SAMPLE_COLLECTION / CONFIGURATION_FILE).read_text())
    for section, values in sections.items():
        configuration[section] |= values
    return yaml.safe_dump(configuration)


def short(commit: str) -> str:
    """Return a commit as the publication result block prints it."""
    return commit[:HASH12]


def publication(text: str) -> dict[str, str]:
    """Return the fields of the publication result block in a run's final text."""
    fields = {}
    for line in FENCE_OR_EMPHASIS.sub("", text).splitlines():
        name, separator, value = line.strip().partition(": ")
        if separator and name in PUBLICATION_FIELDS:
            fields[name] = value.strip()
    return fields


@dataclass(frozen=True)
class Source:
    """One line of a search answer's Sources block."""

    labels: frozenset[str]
    document: str
    heading: str
    link: str

    @property
    def path(self) -> str:
        """Return the document path inside the link."""
        return LINK_PATH.search(self.link)["path"]


@dataclass(frozen=True)
class SearchAnswer:
    """The closing block of a search answer; None where a line is absent."""

    revision: str | None
    matched: int | None
    read: int | None
    sources: tuple[Source, ...]

    def documents(self, label: str) -> set[str]:
        """Return the documents cited under a label."""
        return {source.document for source in self.sources if label in source.labels}


def answer(result: dict[str, Any]) -> dict[str, Any]:
    """Return a search result without its `index` report, which says what this run had to embed."""
    return {key: value for key, value in result.items() if key != "index"}


def search_answer(text: str) -> SearchAnswer:
    """Parse the closing block of a search answer."""
    plain = FENCE_OR_EMPHASIS.sub("", text)
    revision = REVISION_LINE.search(plain)
    matched = MATCHED_LINE.search(plain)
    sources = tuple(
        Source(
            labels=frozenset(label.strip() for label in found["labels"].split(",")),
            document=found["document"].strip(),
            heading=found["heading"],
            link=found["link"],
        )
        for found in map(SOURCE_LINE.match, map(str.strip, plain.splitlines()))
        if found
    )
    return SearchAnswer(
        revision=revision["revision"] if revision else None,
        matched=int(matched["matched"]) if matched else None,
        read=int(matched["read"]) if matched else None,
        sources=sources,
    )


def build_workspace(root: Path, knowledge_tree: Path = SAMPLE_COLLECTION) -> Workspace:
    """Create the bare remotes, the coding repository with both skills, and the GitHub peer."""
    remotes = root / "remotes"
    bin_directory = root / "bin"
    hooks = root / HOOKS_DIRECTORY
    for directory in (remotes, bin_directory, hooks, root / "scratch"):
        directory.mkdir()

    git_config = root / "gitconfig"
    git_config.write_text(
        "[user]\n\tname = Dev User\n\temail = dev@example.com\n"
        "[init]\n\tdefaultBranch = main\n"
        f"[core]\n\thooksPath = {hooks}\n"
        f'[url "{remotes}/"]\n\tinsteadOf = https://{HOST}/\n'
    )
    peer = GitHubPeer(root / "github.json", remotes)
    peer.create()
    gh = bin_directory / "gh"
    gh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_GH}" "$@"\n')
    gh.chmod(0o755)
    command = bin_directory / COMMAND
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m {PACKAGE} "$@"\n')
    command.chmod(0o755)

    env = os.environ | {
        "PATH": f"{bin_directory}{os.pathsep}{os.environ['PATH']}",
        "GIT_CONFIG_GLOBAL": str(git_config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "FAKE_GH_STATE": str(peer.state_file),
        "FAKE_GH_REMOTES": str(remotes),
        "XDG_CACHE_HOME": str(root / CACHE_HOME),
        # The real engine with a model that needs no download; `just test-model` and the agent runs use the real one.
        "AKB_EMBEDDING_MODEL": TEST_MODEL,
        # One model download for every test that uses the real model, wherever XDG_CACHE_HOME points.
        "HF_HOME": os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface")),
    }
    for real_credential in ("GH_TOKEN", "GITHUB_TOKEN"):
        env.pop(real_credential, None)
    workspace = Workspace(
        root=root,
        env=env,
        peer=peer,
        knowledge_remote=remotes / f"{KNOWLEDGE_REPOSITORY}.git",
        coding_remote=remotes / f"{CODING_REPOSITORY}.git",
        coding=root / "app",
    )
    create_remote(workspace, workspace.knowledge_remote, knowledge_tree)

    workspace.coding.mkdir()
    (workspace.coding / "README.md").write_text("# App\n")
    (workspace.coding / CONNECTION_FILE).write_text(connection(KNOWLEDGE_REPOSITORY))
    create_remote(workspace, workspace.coding_remote, workspace.coding, keep_as_clone=True)
    for name in SKILL_NAMES:
        shutil.copytree(SKILLS_ROOT / name, workspace.coding / ".claude" / "skills" / name)
    (workspace.coding / ".git" / "info" / "exclude").write_text(".claude/\n")
    return workspace


def create_remote(workspace: Workspace, remote: Path, tree: Path, keep_as_clone: bool = False) -> None:
    """Create a bare remote whose first commit is a directory's content."""
    remote.parent.mkdir(parents=True, exist_ok=True)
    workspace.git(workspace.root, "init", "--quiet", "--bare", str(remote))
    source = tree
    if not keep_as_clone:
        source = workspace.root / "scratch" / f"seed-{remote.stem}"
        shutil.copytree(tree, source)
    workspace.git(source, "init", "--quiet")
    workspace.git(source, "add", "--all")
    workspace.git(source, "commit", "--quiet", "-m", "Initial content")
    repository = f"{remote.parent.name}/{remote.stem}"
    workspace.git(source, "remote", "add", "origin", f"https://{HOST}/{repository}.git")
    workspace.git(source, "push", "--quiet", "origin", f"HEAD:refs/heads/{REF_BRANCH}")
    workspace.git(remote, "symbolic-ref", "HEAD", f"refs/heads/{REF_BRANCH}")


def connection(repository: str) -> str:
    """Return the content of a connection file for the test project."""
    return f"repository: {repository}\nproject: {PROJECT}\n"
