"""Peer: an in-memory GitHub that keeps pull requests, issues, and workflow artifacts in a JSON file.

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
# The repository an artifact's run belongs to, and a fork's.
REPOSITORY_ID = 1
FORK_ID = 2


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
            json.dumps(
                {
                    "signed_in": True,
                    "stalled": False,
                    "login": DEFAULT_LOGIN,
                    "pulls": {},
                    "issues": {},
                    "artifacts": {},
                }
            )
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

    def stall(self) -> None:
        """Stop answering: every later request hangs."""
        with self._state() as state:
            state["stalled"] = True

    def stalled(self) -> bool:
        with self._state() as state:
            return state["stalled"]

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

    def default_branch(self, repository: str) -> str:
        bare = self.remotes_root / f"{repository}.git"
        found = subprocess.run(
            ["git", "--git-dir", str(bare), "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if found.returncode != 0:
            raise PeerError("gh: Not Found (HTTP 404)")
        return found.stdout.strip()

    def add_artifact(
        self,
        repository: str,
        name: str,
        archive: Path,
        branch: str | None = None,
        from_fork: bool = False,
        expired: bool = False,
    ) -> int:
        """Record an artifact a workflow run uploaded, newer than every earlier one, and return its ID.

        The run is on the default branch of the repository itself unless `branch` or `from_fork` says otherwise.
        """
        head_branch = branch or self.default_branch(repository)
        with self._state() as state:
            artifacts = state["artifacts"].setdefault(repository, [])
            number = len(artifacts) + 1
            artifacts.append(
                {
                    "id": number,
                    "name": name,
                    "created_at": f"2026-12-11T09:{number:02d}:00Z",
                    "expired": expired,
                    "workflow_run": {
                        "head_branch": head_branch,
                        "repository_id": REPOSITORY_ID,
                        "head_repository_id": FORK_ID if from_fork else REPOSITORY_ID,
                    },
                    "archive": str(archive),
                }
            )
            return number

    def artifacts(self, repository: str, name: str | None = None) -> list[dict[str, Any]]:
        """Return a repository's artifacts, oldest first: the service promises no order, so nothing may rely on one."""
        with self._state() as state:
            found = state["artifacts"].get(repository, [])
        return [artifact for artifact in found if name in (None, artifact["name"])]

    def artifact(self, repository: str, number: str) -> dict[str, Any]:
        for artifact in self.artifacts(repository):
            if str(artifact["id"]) == number:
                return artifact
        raise PeerError("gh: Not Found (HTTP 404)")

    def delete_artifact(self, repository: str, number: str) -> None:
        self.artifact(repository, number)
        with self._state() as state:
            state["artifacts"][repository] = [
                artifact for artifact in state["artifacts"][repository] if str(artifact["id"]) != number
            ]
