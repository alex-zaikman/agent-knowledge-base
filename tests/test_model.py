"""Search with the real embedding model: exact IDs, questions worded unlike the plan, and cold start."""

from __future__ import annotations

import dataclasses
import shutil
import time
from pathlib import Path

import pytest

from tests.kit import Workspace, build_workspace, sample_document
from tests.paths import SAMPLE_COLLECTION

pytestmark = pytest.mark.model

REAL_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
TOP = 5
CONCEPTUAL_SHARE = 0.8
# The plan's target is 2 s. On macOS arm64 a fresh process takes 2.0 to 2.7 s, about 1 s of it `import lancedb`,
# so this ceiling catches regressions while #4 measures the target on a hosted Linux runner.
COLD_START_SECONDS = 3.0
CORPUS_SIZE = 1000
DOCUMENTS = [
    sample_document(title)
    for title in (
        "Agent transport over NATS",
        "Best-effort delivery of status notifications",
        "Session timeout of thirty minutes",
        "Retry policy for upstream calls in the gateway",
        "Webhook signature verification",
        "Retry budget for tool calls",
        "Retry backoff for model requests",
        "Idempotent retries for file uploads",
        "Gateway rejects payloads over one megabyte",
    )
]
# Each question avoids the distinctive words of the title it should find.
QUESTIONS = {
    "What happens when a status update cannot be sent to the dashboard?": "Best-effort delivery of status notifications",
    "How long can a user stay idle before being logged out?": "Session timeout of thirty minutes",
    "How do we make sure an incoming callback really came from the provider?": "Webhook signature verification",
    "How often may an agent call a tool again after it fails?": "Retry budget for tool calls",
    "What should we do when the LLM provider is overloaded?": "Retry backoff for model requests",
    "Can sending the same file twice create a duplicate?": "Idempotent retries for file uploads",
    "Which message broker carries traffic between agents?": "Agent transport over NATS",
    "What is the largest request body we accept?": "Gateway rejects payloads over one megabyte",
    "How should the gateway handle a failing backend service?": "Retry policy for upstream calls in the gateway",
}


def real(workspace: Workspace) -> Workspace:
    return dataclasses.replace(workspace, env=workspace.env | {"AKB_EMBEDDING_MODEL": REAL_MODEL})


@pytest.fixture
def searcher(workspace: Workspace) -> Workspace:
    return real(workspace)


def test_every_id_ranks_its_own_document_first(searcher: Workspace) -> None:
    firsts = {
        document.id: searcher.search("--term", document.id, "--all-projects")["documents"][0]["id"]
        for document in DOCUMENTS
    }

    assert firsts == {document.id: document.id for document in DOCUMENTS}


def test_most_questions_find_their_plan_in_the_top_five(searcher: Workspace) -> None:
    found = {
        question: [entry["title"] for entry in searcher.search(question, "--all-projects")["documents"][:TOP]]
        for question in QUESTIONS
    }
    hits = [question for question, title in QUESTIONS.items() if title in found[question]]

    assert len(hits) >= CONCEPTUAL_SHARE * len(QUESTIONS), {q: found[q] for q in QUESTIONS if q not in hits}


def test_a_first_search_in_a_fresh_process_is_fast_on_a_thousand_documents(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_COLLECTION, corpus)
    for number in range(CORPUS_SIZE - len(list(corpus.rglob("*.md")))):
        (corpus / "plans" / f"PLAN-20250101-{number:06x}.md").write_text(
            f"---\ntitle: Generated plan {number}\nstatus: active\nproject: agent-mesh\n---\n"
            f"# Generated plan {number}\n\n## Context\n\nService {number % 37} handles queue {number % 11}.\n\n"
            f"## Decision\n\nKeep {number % 5} replicas behind load balancer {number % 3}.\n"
        )
    (tmp_path / "workspace").mkdir()
    workspace = real(build_workspace(tmp_path / "workspace", corpus))
    assert workspace.run("build").returncode == 0

    started = time.monotonic()
    completed = workspace.run("search", "How do we verify webhook signatures?")
    elapsed = time.monotonic() - started

    assert completed.returncode == 0, completed.stderr
    assert elapsed < COLD_START_SECONDS, f"{elapsed:.2f} s"
