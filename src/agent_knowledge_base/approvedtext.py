"""Bring an approved text into a file without it passing through a model."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agent_knowledge_base import document, pullrequests
from agent_knowledge_base.errors import ApprovedTextError
from agent_knowledge_base.git import Git, GitError


@dataclass(frozen=True)
class ApprovedText:
    """A text written to a file, its hash, and what its origin says about the approval."""

    file: Path
    approved_hash: str
    source: str | None = None
    approved_by: str | None = None
    approved_at: str | None = None


def from_file(file: Path) -> ApprovedText:
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise ApprovedTextError(f"Could not read {file}: {error.strerror}") from error
    if not text.strip():
        raise ApprovedTextError(f"{file} is empty")
    return ApprovedText(file=file, approved_hash=document.approved_hash(text))


def from_issue(repository: str, number: str, output: Path) -> ApprovedText:
    """Write an issue's body to a file."""
    try:
        body = pullrequests.issue_body(repository, number)
    except pullrequests.HostError as error:
        raise ApprovedTextError(f"Could not read issue {number} of {repository}: {error}") from error
    return _written(output, body, source=f"https://github.com/{repository}/issues/{number}")


def from_merged_pull(directory: Path, repository: str, number: str, path: str, output: Path) -> ApprovedText:
    """Write a file as a merged pull request left it. The merge is the approval, so an unmerged one is refused."""
    try:
        pull = pullrequests.view(repository, number, "state,mergedAt,mergedBy,mergeCommit,baseRefName,url")
    except pullrequests.HostError as error:
        raise ApprovedTextError(f"Could not read pull request {number} of {repository}: {error}") from error
    if pull["state"] != pullrequests.MERGED:
        raise ApprovedTextError(
            f"Pull request {number} of {repository} is {pull['state'].lower()}, not merged, so its text is not approved"
        )
    git = Git(directory)
    commit = pull["mergeCommit"]["oid"]
    try:
        git.raw(
            "fetch", "--quiet", "origin", f"+refs/heads/{pull['baseRefName']}:refs/remotes/origin/{pull['baseRefName']}"
        )
    except GitError as error:
        raise ApprovedTextError(f"Could not fetch the merge commit: {error}") from error
    text = git.show(commit, path)
    if text is None:
        raise ApprovedTextError(f"The merge commit {commit} has no file `{path}`")
    written = _written(output, text, source=pull["url"])
    return ApprovedText(
        file=written.file,
        approved_hash=written.approved_hash,
        source=written.source,
        approved_by=pull["mergedBy"]["login"],
        approved_at=pull["mergedAt"][:10],
    )


def _written(output: Path, text: str, source: str) -> ApprovedText:
    if not text.strip():
        raise ApprovedTextError("The text is empty")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8", newline="")
    return ApprovedText(file=output, approved_hash=document.approved_hash(text), source=source)
