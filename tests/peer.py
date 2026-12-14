"""Peer: an in-memory GitHub that keeps pull requests and issues in a JSON file.

The fake `gh` executable and the test fixtures both act on this state, so a
pull request a skill opens is the one a fixture later merges.
"""

from __future__ import annotations

import fcntl
import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

HOST = "github.com"
DEFAULT_LOGIN = "dev-user"
MERGED_AT = "2026-12-10T09:30:00Z"


class PullState(StrEnum):
    OPEN = "OPEN"
    MERGED = "MERGED"
    CLOSED = "CLOSED"


class PeerError(Exception):
    """A request the real service would refuse."""


@dataclass(frozen=True)
class GitHubPeer:
    """The service's state file and the directory that holds its bare repositories."""

    state_file: Path
    remotes_root: Path

    def create(self) -> None:
        self.state_file.write_text(
            json.dumps({"signed_in": True, "login": DEFAULT_LOGIN, "pulls": {}, "issues": {}})
        )

    @contextmanager
    def _state(self) -> Iterator[dict[str, Any]]:
        with self.state_file.open("r+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            state = json.load(handle)
            yield state
            handle.seek(0)
            handle.truncate()
            json.dump(state, handle, indent=2)

    def _has_branch(self, repository: str, branch: str) -> bool:
        bare = self.remotes_root / f"{repository}.git"
        found = subprocess.run(
            ["git", "--git-dir", str(bare), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
            check=False,
        )
        return found.returncode == 0

    def sign_out(self) -> None:
        with self._state() as state:
            state["signed_in"] = False

    def login(self) -> str:
        with self._state() as state:
            if not state["signed_in"]:
                raise PeerError("You are not logged into any GitHub hosts. To log in, run: gh auth login")
            return state["login"]

    def add_issue(self, repository: str, number: int, body: str) -> None:
        with self._state() as state:
            state["issues"].setdefault(repository, {})[str(number)] = {"body": body}

    def issue(self, repository: str, number: str) -> dict[str, Any]:
        with self._state() as state:
            try:
                return state["issues"][repository][number]
            except KeyError:
                raise PeerError("gh: Not Found (HTTP 404)") from None

    def open_pull(self, repository: str, head: str, base: str, title: str, body: str) -> dict[str, Any]:
        for branch in (head, base):
            if not self._has_branch(repository, branch):
                raise PeerError(f"pull request create failed: branch {branch} does not exist in {repository}")
        with self._state() as state:
            pulls = state["pulls"].setdefault(repository, [])
            for pull in pulls:
                if pull["headRefName"] == head and pull["state"] == PullState.OPEN:
                    raise PeerError(
                        f'a pull request for branch "{head}" into branch "{base}" already exists:\n{pull["url"]}'
                    )
            number = len(pulls) + 1
            pull = {
                "number": number,
                "url": f"https://{HOST}/{repository}/pull/{number}",
                "state": PullState.OPEN,
                "title": title,
                "body": body,
                "headRefName": head,
                "baseRefName": base,
                "mergedAt": None,
                "mergedBy": None,
                "mergeCommit": None,
            }
            pulls.append(pull)
            return pull

    def pulls(self, repository: str) -> list[dict[str, Any]]:
        with self._state() as state:
            return state["pulls"].get(repository, [])

    def pull(self, repository: str, selector: str) -> dict[str, Any]:
        """Find a pull request by number, URL, or head branch."""
        for pull in self.pulls(repository):
            if selector in (str(pull["number"]), pull["url"], pull["headRefName"]):
                return pull
        raise PeerError(f"no pull requests found for {selector!r} in {repository}")

    def close_pull(self, repository: str, number: int) -> None:
        with self._state() as state:
            state["pulls"][repository][number - 1]["state"] = PullState.CLOSED

    def mark_merged(self, repository: str, number: int, merge_commit: str) -> None:
        with self._state() as state:
            state["pulls"][repository][number - 1].update(
                state=PullState.MERGED,
                mergedAt=MERGED_AT,
                mergedBy={"login": state["login"]},
                mergeCommit={"oid": merge_commit},
            )
