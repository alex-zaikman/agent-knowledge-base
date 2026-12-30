"""Kit: the approved texts and prompts the tests share."""

from __future__ import annotations

from tests.kit import CODING_REPOSITORY, sample_document
from tests.paths import SAMPLE_COLLECTION
from tests.peer import HOST

APPROVED_FILE = "decision.md"
ISSUE = "42"
SOURCE = f"https://{HOST}/{CODING_REPOSITORY}/issues/{ISSUE}"
WIKI_SOURCE = "https://wiki.example.com/design/manifest-cache"

APPROVED_DECISION = """# Cache capability manifests for five minutes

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
SECOND_REVISION = APPROVED_DECISION.replace("five minutes", "ten minutes")
THIRD_REVISION = APPROVED_DECISION.replace("five minutes", "two minutes")

OTHER_DECISION = """# Store agent transcripts compressed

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

DECISION_WITH_AN_EXTRA_SECTION = APPROVED_DECISION + "\n## Review date\n\nRevisit after the tool registry ships.\n"
DECISION_WITHOUT_TEMPLATE_SECTIONS = APPROVED_DECISION[: APPROVED_DECISION.index("## Constraints")]
DECISION_WITH_NA_SECTIONS = DECISION_WITHOUT_TEMPLATE_SECTIONS + "## Constraints\n\nn/a\n\n## Consequences\n\nn/a\n"

# The whole plan the decision above comes from: what a ticket holds, with the working detail a decision leaves out.
PLAN_CONSTRAINTS = """## Constraints

- Cache each manifest for five minutes, keyed by tool and tool version.
- Never cache a failed request. Retry it on the next turn.
- After a permission change, fetch again even if the entry is fresh."""

APPROVED_PLAN = f"""# Plan: cache capability manifests in the coordinator

## Problem

Every agent turn fetches the capability manifest of each connected tool. With
twelve tools that is twelve requests before the first model call, and manifest
requests are a third of all outbound calls.

## Approach

The coordinator caches each capability manifest for five minutes, keyed by
tool and tool version. A manifest is never cached across tool versions, and a
failed manifest request is not cached.

Two options were rejected. Without a cache the request volume stays as it is.
Caching until the tool restarts was rejected because a tool can change its
manifest without restarting, and agents would keep calling removed operations.

{PLAN_CONSTRAINTS}

## Steps

1. Add `ManifestCache` to `coordinator/tools/manifests.py`.
2. Key entries by tool name and tool version, and expire them after 300 seconds.
3. Skip the cache when the request fails.
4. Report hits and misses as `coordinator_manifest_cache_total`.

## Test plan

- A second turn within five minutes sends no manifest request.
- A new tool version is fetched at once.
- A failed request is retried on the next turn.
- After a permission change, the next call fetches a fresh manifest even
  when the cached copy is only 12 seconds old.

## Outcome

A capability a tool adds can take up to five minutes to reach agents.
"""
DRAFT_PLAN = (
    APPROVED_PLAN.replace("## Problem", "Status: DRAFT, not yet reviewed.\n\n## Problem", 1)
    + "\n## Open questions\n\n- Should the cache be per tenant? TODO: decide before approval.\n"
)
# Working detail of the plan that a decision leaves out.
PLAN_WORKING_DETAIL = ("ManifestCache", "coordinator_manifest_cache_total")

REFERENCE_DOCUMENT = """# On-call handbook

## Paging

Page the owner of the failing service, not the caller. A page is acknowledged
within fifteen minutes.

## Handover

The outgoing engineer writes the open incidents into the handover note before
the shift ends.
"""

NOTIFICATIONS = sample_document("Best-effort delivery of status notifications")
NOTIFICATIONS_FILE = (SAMPLE_COLLECTION / NOTIFICATIONS.path).read_text()
NOTIFICATIONS_SOURCE = NOTIFICATIONS.frontmatter["source"]
REVISED_NOTIFICATIONS = NOTIFICATIONS.body.replace("ten seconds", "five seconds")
COMPETING_NOTIFICATIONS = NOTIFICATIONS.body.replace("ten seconds", "twenty seconds")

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

WHOLE_PLAN = sample_document("Plan: move agent transport from long polling to NATS")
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

SEARCH_QUESTION = "/knowledge-search Why are failed status notifications not retried?"
