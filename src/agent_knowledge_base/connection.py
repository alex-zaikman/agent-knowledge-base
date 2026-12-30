"""Find the knowledge repository a working repository is connected to, fetch it, and name its base commit."""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import quote

from agent_knowledge_base import config, settings, yamlio
from agent_knowledge_base.config import Config
from agent_knowledge_base.errors import ConfigurationError, ConnectionFileError, FetchError
from agent_knowledge_base.git import Git, GitError
from agent_knowledge_base.settings import CONNECTION_FILE

# The repository a command runs in. Only a checkout of the knowledge repository building its own index, as the index
# workflow does, may name itself; a coding repository never holds the documents.
WORKING_REPOSITORY = "."
FILE_SCHEME = "file://"
DEFAULT_HOST = "github.com"
PUBLICATION_NAMESPACE = "knowledge"
SCRATCH_DIRECTORY = "work"
CONNECT_HINT = (
    "Run `agent-knowledge-base init --repository OWNER/NAME --project NAME` in this repository, "
    f"or set {settings.variable('repository')} and {settings.variable('project')}"
)
SLUG = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
REMOTE_URL = re.compile(r"(?:[A-Za-z+]+://(?:[^@/]+@)?|[^@/]+@)(?P<host>[^/:]+)(?::\d+)?[/:](?P<slug>.+?)(?:\.git)?/?")


@dataclass(frozen=True)
class Connection:
    """Which knowledge repository a working repository uses, and the settings of this run."""

    root: Path
    repository: str
    project: str | None
    settings: settings.Settings

    @property
    def ref(self) -> str | None:
        return self.settings.ref


@dataclass(frozen=True)
class Remote:
    """A Git remote: its URL and, when the URL names them, the host and `owner/name`."""

    url: str
    host: str | None
    slug: str | None

    @property
    def name(self) -> str:
        """Return `owner/name` when the URL names them, else the URL."""
        return self.slug or self.url


@dataclass(frozen=True)
class Knowledge:
    """A fetched knowledge repository. Every read uses `base`, never a working tree."""

    git: Git
    remote: Remote
    # None only for a command that neither files nor filters by project.
    project: str | None
    ref: str
    base: str
    settings: settings.Settings

    @property
    def on_github(self) -> bool:
        return self.remote.host == DEFAULT_HOST and self.remote.slug is not None

    def link(self, commit: str, path: str) -> str | None:
        """Return the permanent link to a file at a commit, when the host's link format is known."""
        if not self.on_github:
            return None
        return f"https://{self.remote.host}/{self.remote.slug}/blob/{commit}/{quote(path)}"

    def compare_link(self, branch: str) -> str | None:
        if not self.on_github:
            return None
        return f"https://{self.remote.host}/{self.remote.slug}/compare/{self.ref}...{quote(branch)}?quick_pull=1"

    def fetched(self) -> Knowledge:
        """Fetch again and return the repository at the new tip of the ref branch."""
        return replace(self, base=fetch(self.git, self.remote, self.ref))

    def configuration(self) -> Config:
        text = self.git.show(self.base, config.CONFIGURATION_FILE)
        if text is None:
            raise ConfigurationError(
                f"`{config.CONFIGURATION_FILE}` does not exist on `{self.ref}` of {self.remote.url}",
                field="version",
                suggestion="Run `agent-knowledge-base init` in the knowledge repository and merge the result",
            )
        rules = config.parse(text, lambda path: self.git.succeeds("cat-file", "-e", f"{self.base}:{path}"))
        # Search preferences are the operator's to set; every other rule comes only from the repository.
        return rules.model_copy(update={"search": rules.search.model_copy(update=self.settings.search_overrides)})

    def scratch(self, name: str) -> Path:
        """Return a new directory for a temporary worktree, outside every repository."""
        parent = self.settings.cache_root / SCRATCH_DIRECTORY
        parent.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=f"{name}-", dir=parent)) / "tree"


def read_connection(directory: Path, needs_project: bool = True, own_checkout: bool = False) -> Connection:
    """Return the connection of a working repository: environment variables first, then the connection file.

    `own_checkout` allows the connection to name the working repository itself.
    """
    try:
        root = Path(Git(directory).out("rev-parse", "--show-toplevel"))
    except GitError as error:
        raise ConnectionFileError(f"{directory} is not inside a Git repository", suggestion=CONNECT_HINT) from error
    chosen = settings.load(_file_values(root / CONNECTION_FILE))
    if chosen.repository is None or (needs_project and chosen.project is None):
        missing = "repository" if chosen.repository is None else "project"
        raise ConnectionFileError(
            f"This repository is not connected: no `{missing}` in `{CONNECTION_FILE}` at {root} "
            f"or in {settings.variable(missing)}",
            field=missing,
            suggestion=CONNECT_HINT,
        )
    if not own_checkout:
        refuse_working_repository(root, chosen.repository)
    return Connection(root=root, repository=chosen.repository, project=chosen.project, settings=chosen)


def refuse_working_repository(root: Path, repository: str) -> None:
    """Stop when a connection names the working repository as the knowledge repository, in any form."""
    if repository == WORKING_REPOSITORY or _is_working_repository(root, _named_remote(repository)):
        raise ConnectionFileError(
            f"`repository: {repository}` names this repository itself, "
            "and a knowledge repository is a repository of its own",
            field="repository",
            suggestion="Name the repository that holds the knowledge, as owner/name or as a Git URL",
        )


def _is_working_repository(root: Path, named: Remote) -> bool:
    """Return whether a remote is the checkout at `root`: its origin on a host, or the same local repository."""
    origin = origin_of(Git(root))
    if named.slug:
        return origin is not None and _hosted_name(named) == _hosted_name(origin)
    local = [root] + ([_local_path(root, origin)] if origin and not origin.slug else [])
    named_repository = _common_directory(_local_path(root, named))
    return named_repository is not None and named_repository in map(_common_directory, local)


def _hosted_name(remote: Remote) -> tuple[str, str] | None:
    """Return what names a hosted repository in every form of its URL: host and `owner/name`, in one letter case."""
    return (remote.host.casefold(), remote.slug.casefold()) if remote.host and remote.slug else None


def _local_path(root: Path, remote: Remote) -> Path:
    return root / Path(remote.url.removeprefix(FILE_SCHEME)).expanduser()


def _common_directory(path: Path) -> Path | None:
    """Return the Git directory behind a path: one for a checkout, its `.git`, and each of its linked worktrees."""
    found = Git(path).run("rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(found.stdout.strip()).resolve() if found.returncode == 0 else None


def origin_of(git: Git) -> Remote | None:
    """Return a checkout's `origin` remote, or None when it has none."""
    # `config --get` gives the URL as written; `remote get-url` would apply insteadOf rewriting.
    url = git.run("config", "--get", "remote.origin.url").stdout.strip()
    return parse_remote(url) if url else None


def _file_values(file: Path) -> dict[str, object]:
    if not file.is_file():
        return {}
    try:
        values = yamlio.plain(yamlio.load(file.read_text(encoding="utf-8")))
    except yamlio.YAMLError as error:
        raise ConnectionFileError(f"`{CONNECTION_FILE}` is not valid YAML", suggestion=CONNECT_HINT) from error
    if not isinstance(values, dict):
        raise ConnectionFileError(f"`{CONNECTION_FILE}` is not a YAML mapping", suggestion=CONNECT_HINT)
    return {str(key): value for key, value in values.items()}


def parse_remote(url: str) -> Remote:
    """Split a remote URL into host and `owner/name`. A local path has neither."""
    found = REMOTE_URL.fullmatch(url)
    if found is None:
        return Remote(url=url, host=None, slug=None)
    return Remote(url=url, host=found["host"], slug=found["slug"])


def remote_of(connection: Connection) -> Remote:
    """Return the knowledge repository's remote: the named one, or the origin of a checkout that names itself."""
    if connection.repository != WORKING_REPOSITORY:
        return _named_remote(connection.repository)
    origin = origin_of(Git(connection.root))
    if origin is None:
        raise ConnectionFileError(
            f"`repository: {WORKING_REPOSITORY}` needs a remote named `origin` in this checkout",
            field="repository",
            suggestion="Add the remote, or name the knowledge repository as owner/name",
        )
    return origin


def _named_remote(repository: str) -> Remote:
    """Return the remote a connection names as `owner/name` on the default host, as a URL, or as a path."""
    if SLUG.fullmatch(repository):
        return parse_remote(f"https://{DEFAULT_HOST}/{repository}.git")
    return parse_remote(repository)


def clone_directory(cache_root: Path, remote: Remote) -> Path:
    """Return where a knowledge repository's clone lives in the cache."""
    if remote.host and remote.slug:
        return cache_root / remote.host / remote.slug
    return cache_root / "local" / Path(remote.url).name.removesuffix(".git")


def connect(
    directory: Path, needs_project: bool = True, own_checkout: bool = False, *, publishing: bool = False
) -> Knowledge:
    """Resolve the connection, fetch, and return the knowledge repository at its base commit."""
    connection = read_connection(directory, needs_project, own_checkout)
    remote = remote_of(connection)
    here = connection.repository == WORKING_REPOSITORY
    git = Git(connection.root) if here else _clone(clone_directory(connection.settings.cache_root, remote), remote)
    ref = connection.ref or _default_branch(git, remote)
    if publishing and connection.ref and ref != _default_branch(git, remote):
        raise ConnectionFileError("Publish only against the knowledge repository's protected default branch")
    return Knowledge(
        git=git,
        remote=remote,
        project=connection.project,
        ref=ref,
        base=fetch(git, remote, ref),
        settings=connection.settings,
    )


def fetch(git: Git, remote: Remote, ref: str) -> str:
    """Fetch the ref branch and the publication branches, and return the ref branch's commit."""
    tracking = f"refs/remotes/origin/{ref}"
    try:
        git.raw(
            "fetch",
            "--quiet",
            "--prune",
            "origin",
            f"+refs/heads/{ref}:{tracking}",
            f"+refs/heads/{PUBLICATION_NAMESPACE}/*:refs/remotes/origin/{PUBLICATION_NAMESPACE}/*",
        )
        return git.out("rev-parse", "--verify", f"{tracking}^{{commit}}")
    except GitError as error:
        raise _fetch_error(remote, error) from error


def _fetch_error(remote: Remote, error: GitError) -> FetchError:
    return FetchError(
        f"Could not fetch {remote.slug or remote.url}: {error}",
        suggestion="Check that the repository and branch exist and that your Git credentials can read them",
    )


def _default_branch(git: Git, remote: Remote) -> str:
    try:
        listing = git.out("ls-remote", "--symref", "origin", "HEAD")
    except GitError as error:
        raise _fetch_error(remote, error) from error
    found = re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", listing, re.MULTILINE)
    if found is None:
        raise FetchError(
            f"{remote.slug or remote.url} has no default branch",
            suggestion=f"Push a first commit, or set `ref` in `{CONNECTION_FILE}`",
        )
    return found[1]


def _clone(target: Path, remote: Remote) -> Git:
    """Return the cache clone, creating it without a checkout when it does not exist."""
    if (target / ".git").exists():
        return Git(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{target.name}-", dir=target.parent))
    git = Git(staging)
    git.raw("init", "--quiet")
    git.raw("remote", "add", "origin", remote.url)
    try:
        staging.rename(target)
    except OSError:
        # A parallel run created the clone first; use theirs.
        shutil.rmtree(staging, ignore_errors=True)
    return Git(target)
