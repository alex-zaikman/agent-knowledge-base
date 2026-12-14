"""The one place that reads environment variables."""

from __future__ import annotations

import os
from pathlib import Path

CACHE_NAME = "agent-knowledge-base"


def cache_root() -> Path:
    """Return the directory that holds the knowledge clones and the scratch worktrees."""
    home = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(home) / CACHE_NAME
