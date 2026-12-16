"""The GitHub boundary: pull requests, and the `gh` runner every other call to the host goes through."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

GH = "gh"
OPEN, MERGED, CLOSED = "OPEN", "MERGED", "CLOSED"
STATE_ORDER = (OPEN, MERGED, CLOSED)


class HostError(Exception):
    """`gh` failed. The message is its own."""


@dataclass(frozen=True)
class PullRequest:
    number: int
    url: str
    state: str


def gh(*arguments: str, timeout: float | None = None) -> str:
    """Run `gh` and return its output, raising its message when it fails or outlasts `timeout` seconds."""
    return _run(arguments, subprocess.PIPE, timeout).decode("utf-8").strip()


def download(*arguments: str, target: Path, timeout: float) -> None:
    """Run `gh` and write the body it prints, unchanged, to a file."""
    with target.open("wb") as file:
        _run(arguments, file, timeout)


def _run(arguments: tuple[str, ...], stdout: int | IO[bytes], timeout: float | None) -> bytes:
    try:
        completed = subprocess.run(
            [GH, *arguments],
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.PIPE,
            check=False,
            timeout=timeout,
        )
    except OSError as error:
        raise HostError(f"`{GH}` is not installed or cannot be run") from error
    except subprocess.TimeoutExpired as error:
        raise HostError(f"`{GH} {arguments[0]}` gave no answer within {timeout:g} seconds") from error
    if completed.returncode != 0:
        raise HostError(completed.stderr.decode("utf-8", "replace").strip() or f"gh {arguments[0]} failed")
    return completed.stdout or b""


def available() -> bool:
    """Return whether `gh` is installed and signed in."""
    if shutil.which(GH) is None:
        return False
    try:
        gh("auth", "status")
    except HostError:
        return False
    return True


def login() -> str | None:
    try:
        return gh("api", "user", "--jq", ".login") if shutil.which(GH) else None
    except HostError:
        return None


def find(repository: str, branch: str) -> PullRequest | None:
    """Return the branch's pull request: the open one, else a merged one, else a closed one."""
    listing = gh("pr", "list", "--repo", repository, "--head", branch, "--state", "all", "--json", "number,url,state")
    pulls = [PullRequest(**entry) for entry in json.loads(listing)]
    return min(pulls, key=lambda pull: STATE_ORDER.index(pull.state), default=None)


def open_pull(repository: str, branch: str, base: str, title: str, body: str) -> str:
    """Open a pull request and return its URL."""
    return gh(
        "pr", "create", "--repo", repository, "--head", branch, "--base", base, "--title", title, "--body", body
    ).splitlines()[-1]


def view(repository: str, number: str, fields: str) -> dict[str, Any]:
    return json.loads(gh("pr", "view", number, "--repo", repository, "--json", fields))


def issue_body(repository: str, number: str) -> str:
    return gh("api", f"repos/{repository}/issues/{number}", "--jq", ".body")
