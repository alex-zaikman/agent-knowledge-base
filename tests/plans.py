"""Kit: the approved texts and prompts the tests share."""

from __future__ import annotations

from tests.kit import CODING_REPOSITORY, sample_document
from tests.paths import SAMPLE_COLLECTION
from tests.peer import HOST

PLAN_FILE = "plan.md"
ISSUE = "42"
SOURCE = f"https://{HOST}/{CODING_REPOSITORY}/issues/{ISSUE}"
WIKI_SOURCE = "https://wiki.example.com/design/manifest-cache"

APPROVED_PLAN = """# Cache capability manifests for five minutes

## Context

Every agent turn fetches the capability manifest of each connected tool. With
twelve tools that is twelve requests before the first model call.

## Decision

The coordinator caches each capability manifest for five minutes, keyed by
tool and tool version.

## Alternatives considered

- **No cache.** Rejected. Manifest requests are a third of all outbound calls.
- **Caching until the tool restarts.** Rejected. A tool can change its
  manifest without restarting, and agents would keep calling removed
  operations.

## Constraints

- A manifest is never cached across tool versions.
- A failed manifest request is not cached.

## Consequences

A capability a tool adds can take up to five minutes to reach agents.
"""
SECOND_REVISION = APPROVED_PLAN.replace("five minutes", "ten minutes")
THIRD_REVISION = APPROVED_PLAN.replace("five minutes", "two minutes")

OTHER_PLAN = """# Store agent transcripts compressed

## Context

Transcripts are the largest objects in storage and are read rarely.

## Decision

Transcripts are stored compressed with zstd at level 3.

## Alternatives considered

- **gzip.** Rejected. It is about three times slower to read back.

## Constraints

- A transcript is readable without a dictionary.

## Consequences

Storage use drops by roughly a factor of five.
"""

DRAFT_PLAN = (
    APPROVED_PLAN.replace("## Context", "Status: DRAFT, not yet reviewed.\n\n## Context", 1)
    + "\n## Open questions\n\n- Should the cache be per tenant? TODO: decide before approval.\n"
)

PLAN_WITHOUT_TEMPLATE_SECTIONS = APPROVED_PLAN[: APPROVED_PLAN.index("## Constraints")]
PLAN_WITH_NA_SECTIONS = PLAN_WITHOUT_TEMPLATE_SECTIONS + "## Constraints\n\nn/a\n\n## Consequences\n\nn/a\n"

NOTIFICATIONS = sample_document("Best-effort delivery of status notifications")
NOTIFICATIONS_FILE = (SAMPLE_COLLECTION / NOTIFICATIONS.path).read_text()
NOTIFICATIONS_SOURCE = NOTIFICATIONS.frontmatter["source"]
REVISED_NOTIFICATIONS = NOTIFICATIONS.body.replace("ten seconds", "five seconds")
COMPETING_NOTIFICATIONS = NOTIFICATIONS.body.replace("ten seconds", "twenty seconds")
REVISES_PUBLISHED_PLAN = "It revises the plan already published for that issue: same decision, amended."

REPLACEMENT_NOTIFICATIONS = """# At-least-once delivery of status notifications

## Context

Operators acted on stale console state after dropped notifications.

## Decision

Status notifications are delivered at least once. A failed delivery is retried
from a queue, and the console ignores a notification older than its state.

## Alternatives considered

- **Keeping best-effort delivery.** Rejected. Two incidents came from an
  operator trusting a console that had missed a notification.

## Constraints

- Every notification carries the task's state version.

## Consequences

The notification sender now owns a retry queue.
"""

LOG_RETENTION_PATH = "docs/log-retention.md"
LOG_RETENTION = (SAMPLE_COLLECTION / LOG_RETENTION_PATH).read_text()
REPLACEMENT_RETENTION = """# Transcript retention of ninety days

## Context

Two support investigations needed transcripts older than thirty days.

## Decision

Agent transcripts are kept for ninety days and then deleted.

## Alternatives considered

- **Keeping thirty days.** Rejected. It was too short for two escalations.

## Constraints

- Transcripts stay excluded from analytics exports.

## Consequences

Storage for transcripts roughly triples.
"""


def publish_prompt(source: str = SOURCE, detail: str = "") -> str:
    """Return a request that states the developer's approval of the plan file."""
    return (
        f"/knowledge-publish I approve {PLAN_FILE} as final, exactly as it is. "
        f"Publish it. It is the plan for {source}. {detail}"
    ).strip()


SEARCH_QUESTION = "/knowledge-search Why are failed status notifications not retried?"
