"""Search with the real embedding model: exact IDs, questions worded unlike the plan, cold start, and warm-up."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import pytest

from tests.corpus import write_corpus
from tests.kit import REAL_MODEL, Workspace, build_workspace, sample_document

pytestmark = pytest.mark.model

TOP = 5
CONCEPTUAL_SHARE = 0.8
# The plan's target is 2 s. On macOS arm64 a fresh process takes 2.0 to 2.7 s, about 1 s of it `import lancedb`,
# so this ceiling catches regressions while #4 measures the target on a hosted Linux runner.
COLD_START_SECONDS = 3.0
LOGGER = logging.getLogger(__name__)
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
    return workspace.with_env(AKB_EMBEDDING_MODEL=REAL_MODEL)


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
    write_corpus(corpus)
    (tmp_path / "workspace").mkdir()
    workspace = real(build_workspace(tmp_path / "workspace", corpus))
    assert workspace.run("build").returncode == 0

    started = time.monotonic()
    completed = workspace.run("search", "How do we verify webhook signatures?")
    elapsed = time.monotonic() - started
    LOGGER.info("First search in a fresh process: %.2f s", elapsed)

    assert completed.returncode == 0, completed.stderr
    assert elapsed < COLD_START_SECONDS, f"{elapsed:.2f} s"


def test_build_readies_the_index_and_the_model_so_the_next_search_needs_no_network(
    workspace: Workspace, tmp_path: Path
) -> None:
    real(workspace).publish_index()
    fresh = real(workspace).machine("fresh").with_env(HF_HOME=str(tmp_path / "models"))

    built = fresh.run_json("build")
    result = fresh.with_env(HF_HUB_OFFLINE="1").search("How do we verify webhook signatures?", "--all-projects")

    assert (built["embedded"], built["published_index"][:7]) == (0, "Started")
    assert result["index"]["embedded"] == 0 and result["documents"]
