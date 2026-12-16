"""Every Git call. Git runs as a subprocess, so the user's credentials, identity, signing, and hooks apply."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


class GitError(Exception):
    """A Git command failed. The message is Git's own."""


@dataclass(frozen=True)
class Git:
    """Git bound to one repository directory."""

    directory: Path

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run Git and return the finished process, whatever its exit code."""
        return subprocess.run(
            ["git", "-C", str(self.directory), *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def raw(self, *arguments: str) -> str:
        """Return a command's exact output, raising Git's message when it fails."""
        completed = self.run(*arguments)
        if completed.returncode != 0:
            raise GitError(completed.stderr.strip() or f"git {arguments[0]} failed")
        return completed.stdout

    def out(self, *arguments: str) -> str:
        """Return a command's output without surrounding whitespace."""
        return self.raw(*arguments).strip()

    def lines(self, *arguments: str) -> list[str]:
        return self.out(*arguments).splitlines()

    def succeeds(self, *arguments: str) -> bool:
        return self.run(*arguments).returncode == 0

    def blobs(self, objects: list[str]) -> dict[str, str]:
        """Return the text of each blob, read in one `git cat-file --batch` process."""
        if not objects:
            return {}
        completed = subprocess.run(
            ["git", "-C", str(self.directory), "cat-file", "--batch"],
            input="".join(f"{name}\n" for name in objects).encode(),
            capture_output=True,
            check=True,
        )
        texts, output, position = {}, completed.stdout, 0
        for name in objects:
            header_end = output.index(b"\n", position)
            size = int(output[position:header_end].split()[2])
            start = header_end + 1
            texts[name] = output[start : start + size].decode("utf-8")
            position = start + size + 1
        return texts

    def show(self, commit: str, path: str) -> str | None:
        """Return a file's text at a commit, or None when the commit has no such file."""
        if not self.succeeds("cat-file", "-e", f"{commit}:{path}"):
            return None
        return self.raw("show", f"{commit}:{path}")

    @contextmanager
    def worktree(self, directory: Path, commit: str) -> Iterator[Git]:
        """Check a commit out, detached, in a temporary worktree that is removed on every path."""
        self.run("worktree", "prune")
        directory.parent.mkdir(parents=True, exist_ok=True)
        self.raw("worktree", "add", "--quiet", "--detach", str(directory), commit)
        try:
            yield Git(directory)
        finally:
            self.run("worktree", "remove", "--force", str(directory))
