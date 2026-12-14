"""The pull request boundary: GitHub through `gh`. Nothing else in the package calls a host."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any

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


def gh(*arguments: str) -> str:
    """Run `gh` and return its output, raising its message when it fails."""
    completed = subprocess.run(
        [GH, *arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if completed.returncode != 0:
        raise HostError(completed.stderr.strip() or f"gh {arguments[0]} failed")
    return completed.stdout.strip()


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
