"""A knowledge repository of any size: the sample collection plus generated decisions, for timing and size checks."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from tests.paths import SAMPLE_COLLECTION

DEFAULT_SIZE = 1000
# Six sections a decision, so a generated document splits into about as many chunks as a real one.
DECISION = """---
title: Generated decision {number}
status: active
project: agent-mesh
---
# Generated decision {number}

## Context

Service {service} handles queue {queue} for tenant group {group}.

## Decision

Keep {replicas} replicas behind load balancer {balancer}.

## Alternatives considered

One replica per zone was rejected: zone {zone} drains too slowly.

## Constraints

Ring {ring} takes every change first, and the rest follow after {days} quiet days.

## Consequences

Queue {queue} can back up when service {service} restarts.

## Review

Revisit the replica count after week {week}.
"""


def write_corpus(directory: Path, size: int = DEFAULT_SIZE) -> None:
    """Create a knowledge repository's content with `size` documents in a directory that does not exist yet."""
    shutil.copytree(SAMPLE_COLLECTION, directory)
    for number in range(size - len(list(directory.rglob("*.md")))):
        (directory / "decisions" / f"DECISION-20250101-{number:06x}.md").write_text(
            DECISION.format(
                number=number,
                service=number % 37,
                queue=number % 11,
                group=number % 7,
                replicas=number % 5,
                balancer=number % 3,
                zone=number % 4,
                ring=number % 6,
                days=number % 9,
                week=number % 52,
            )
        )


if __name__ == "__main__":
    write_corpus(Path(sys.argv[1]), *map(int, sys.argv[2:]))
