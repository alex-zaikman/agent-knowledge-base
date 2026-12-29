"""A search returns the right documents, labels them, and pins every link to the revision it read."""

from __future__ import annotations

import re
import time
from typing import Any

import pytest

from tests.corpus import DEFAULT_SIZE
from tests.decisions import (
    APPROVED_DECISION,
    LOG_RETENTION_PATH,
    NOTIFICATIONS,
    SECOND_REVISION,
    SOURCE,
    WHOLE_PLAN,
)
from tests.kit import (
    DOC_TYPE,
    HASH12,
    KNOWLEDGE_REPOSITORY,
    PLAN_TYPE,
    REF_BRANCH,
    Workspace,
    approved_hash,
    published_frontmatter,
    sample_document,
)
from tests.peer import HOST

CURRENT, HISTORICAL, PENDING, NO_APPROVAL_RECORD = "current", "historical", "pending review", "no approval record"
POLLING = sample_document("Agent transport over HTTP long polling")
NATS = sample_document("Agent transport over NATS")
PAYLOAD_LIMIT = sample_document("Gateway rejects payloads over one megabyte")
GATEWAY_RETRIES = sample_document("Retry policy for upstream calls in the gateway")
RATE_LIMIT_DRAFT = sample_document("Rate limiting per tenant")
WEBHOOKS = sample_document("Webhook signature verification")
PENDING_ID = f"DECISION-20261201-{approved_hash(APPROVED_DECISION)[:6]}"
PENDING_PATH = f"decisions/{PENDING_ID}.md"
BLOB = f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/blob"
RETRY = ("--term", "retry", "--term", "retries")
# Every generated decision rejects one replica per zone, so the first question matches nearly the whole corpus and
# the second a few.
MOST_MATCH = "Why was one replica per zone rejected?"
FEW_MATCH = "How do we verify webhook signatures?"
# Both searches read from Git only the documents they return, so they take about as long. On a thousand
# documents the first took 14 times the second while every match was read; the ceiling allows for a loaded runner.
MOST_MATCH_SLOWDOWN = 4
# A list is answered from the index alone. On a thousand documents it took 22 times a search while it read each
# document from Git; the ceiling allows for a loaded runner and for printing a thousand entries.
LIST_SLOWDOWN = 4


def by_name(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return a result's documents by ID, or by path for a document without one."""
    return {found["id"] or found["path"]: found for found in result["documents"]}


def search(workspace: Workspace, *arguments: str) -> dict[str, Any]:
    """Search, proving the knowledge repository is left unchanged."""
    before = workspace.remote_state()
    result = workspace.search(*arguments)
    assert workspace.remote_state() == before
    return result


def timed_search(workspace: Workspace, *arguments: str) -> tuple[dict[str, Any], float]:
    """Search in a fresh process and return the result with the seconds it took."""
    started = time.monotonic()
    result = workspace.search(*arguments)
    return result, time.monotonic() - started


def pending_decision(workspace: Workspace, text: str = APPROVED_DECISION) -> dict[str, Any]:
    """Publish a decision as a branch with an open pull request and return the pull request."""
    frontmatter = published_frontmatter(PENDING_ID, text, SOURCE)
    branch = workspace.publication_branch(PENDING_PATH, frontmatter, text)
    return workspace.peer.open_pull(
        KNOWLEDGE_REPOSITORY, branch, REF_BRANCH, "knowledge: the decision", "Publishes it."
    )


class TestSearch:
    def test_a_match_carries_its_label_sections_and_a_link_pinned_to_the_revision(self, workspace: Workspace) -> None:
        revision = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"]

        result = search(workspace, "Why are failed status notifications not retried?")

        found = by_name(result)[NOTIFICATIONS.id]
        decision = next(section for section in found["sections"] if section["heading"] == "Decision")
        cited = workspace.run("search", "Why are failed status notifications not retried?").stdout
        assert (result["revision"], result["ref"], result["ranked"]) == (revision, REF_BRANCH, True)
        assert (found["labels"], found["link"]) == ([CURRENT], f"{BLOB}/{revision}/{NOTIFICATIONS.path}")
        assert decision["anchor"] == "decision"
        assert f'{NOTIFICATIONS.id}, "Decision": {found["link"]}#decision' in cited
        assert set(found["matched_terms"]) >= {"notifications", "retried"}

    def test_only_the_sections_that_matched_come_back_each_with_a_line_of_its_text(self, workspace: Workspace) -> None:
        result = search(workspace, "--term", "transactional outbox")

        found = by_name(result)[NOTIFICATIONS.id]
        assert [section["heading"] for section in found["sections"]] == ["Alternatives considered"]
        assert found["sections"][0]["excerpt"].startswith("- **A transactional outbox table.** Rejected.")
        assert "metadata" not in found and "text" not in found

    def test_a_limit_returns_fewer_documents_and_the_result_says_more_matched(self, workspace: Workspace) -> None:
        everything = search(workspace, *RETRY)
        limited = search(workspace, *RETRY, "--limit", "1")

        assert len(everything["documents"]) > 1
        assert [found["id"] for found in limited["documents"]] == [everything["documents"][0]["id"]]
        assert (limited["truncated"], limited["total_matched"]) == (True, everything["total_matched"])

    def test_a_section_s_lines_are_those_of_the_file_as_committed(self, workspace: Workspace) -> None:
        result = search(workspace, "--term", "best effort")

        found = by_name(result)[NOTIFICATIONS.id]
        file = workspace.git_output(
            workspace.knowledge_remote, "show", f"{REF_BRANCH}:{NOTIFICATIONS.path}"
        ).splitlines()
        assert {file[section["lines"][0] - 1].lstrip("# ") for section in found["sections"]} == {
            section["heading"] for section in found["sections"]
        }

    def test_a_decision_on_an_open_publication_branch_is_labelled_pending_and_cites_the_branch_commit(
        self, workspace: Workspace
    ) -> None:
        pull = pending_decision(workspace)
        branch_commit = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{pull['headRefName']}"]

        found = by_name(search(workspace, "--term", "capability manifest"))[PENDING_ID]

        assert (found["labels"], found["revision"], found["pull_request"]) == ([PENDING], branch_commit, pull["url"])
        assert found["link"] == f"{BLOB}/{branch_commit}/{PENDING_PATH}"

    def test_a_decision_that_exists_only_on_a_publication_branch_counts_as_a_match(self, workspace: Workspace) -> None:
        pending_decision(workspace)

        text = workspace.run("search", "--term", "capability manifest").stdout

        assert "Matched: 1 document, 1 listed" in text

    def test_a_publication_whose_pull_request_was_closed_is_left_out_and_mentioned(self, workspace: Workspace) -> None:
        pull = pending_decision(workspace)
        workspace.peer.close_pull(KNOWLEDGE_REPOSITORY, pull["number"])

        result = search(workspace, "--term", "capability manifest")

        assert (by_name(result), result["closed_publications"]) == ({}, [pull["headRefName"]])

    def test_a_kept_branch_of_a_squash_merged_revision_is_not_reported_as_pending(self, workspace: Workspace) -> None:
        for revision in (APPROVED_DECISION, SECOND_REVISION):
            pull = pending_decision(workspace, revision)
            workspace.merge(KNOWLEDGE_REPOSITORY, pull["number"], squash=True)
        assert f"refs/heads/knowledge/{PENDING_ID}/{approved_hash(APPROVED_DECISION)[:HASH12]}" in workspace.refs(
            workspace.knowledge_remote
        )

        result = search(workspace, "--term", "capability manifest")

        assert [(found["id"], found["labels"]) for found in result["documents"]] == [(PENDING_ID, [CURRENT])]

    def test_a_superseded_decision_is_left_out_and_its_replacement_names_it(self, workspace: Workspace) -> None:
        found = by_name(search(workspace, "--term", "coordinator", "--term", "polling"))

        assert NATS.id in found and found[NATS.id]["labels"] == [CURRENT]
        assert found[POLLING.id]["labels"] == [HISTORICAL]
        assert found[POLLING.id]["reached_through"] == f"supersedes of {NATS.id}"
        assert found[POLLING.id]["superseded_by"] == [NATS.id]

    def test_historical_documents_match_directly_only_when_asked_for(self, workspace: Workspace) -> None:
        without = search(workspace, "--term", "long polling", "--type", "decision")
        direct = [found["id"] for found in without["documents"] if found["reached_through"] is None]

        asked = by_name(search(workspace, "--term", "long polling", "--historical"))

        assert POLLING.id not in direct
        assert (asked[POLLING.id]["labels"], asked[POLLING.id]["reached_through"]) == ([HISTORICAL], None)

    def test_project_scope_leaves_out_other_projects(self, workspace: Workspace) -> None:
        found = by_name(search(workspace, *RETRY))

        assert found and GATEWAY_RETRIES.id not in found

    def test_collection_scope_and_the_all_projects_flag_include_other_projects(self, workspace: Workspace) -> None:
        flagged = by_name(search(workspace, *RETRY, "--all-projects"))
        workspace.configure(workspace.knowledge_remote, search={"scope": "collection"})

        configured = by_name(search(workspace, *RETRY))

        assert GATEWAY_RETRIES.id in flagged and GATEWAY_RETRIES.id in configured

    def test_a_document_without_frontmatter_is_current_and_has_no_approval_record(self, workspace: Workspace) -> None:
        workspace.configure(workspace.knowledge_remote, documents=DOC_TYPE)

        found = by_name(search(workspace, "--term", "transcripts"))[LOG_RETENTION_PATH]

        assert found["labels"] == [CURRENT, NO_APPROVAL_RECORD]

    def test_a_frontmatter_value_is_found_and_a_field_name_or_a_status_is_not(self, workspace: Workspace) -> None:
        by_value = search(workspace, "--term", NOTIFICATIONS.frontmatter["approved_by"])
        by_field = search(workspace, "--term", "approved_hash")
        by_status = search(workspace, "--term", NOTIFICATIONS.frontmatter["status"])

        assert NOTIFICATIONS.id in by_name(by_value)
        assert (by_field["total_matched"], NOTIFICATIONS.id in by_name(by_status)) == (0, False)

    def test_no_more_than_max_results_documents_are_returned_and_the_result_says_more_matched(
        self, workspace: Workspace
    ) -> None:
        max_results = 2
        workspace.configure(workspace.knowledge_remote, search={"max_results": max_results})

        result = search(workspace, *RETRY)

        assert (len(result["documents"]), result["truncated"], result["total_matched"] > max_results) == (
            max_results,
            True,
            True,
        )

    def test_a_question_most_documents_match_is_answered_about_as_fast_as_one_few_match(
        self, corpus_workspace: Workspace
    ) -> None:
        few, few_seconds = timed_search(corpus_workspace, FEW_MATCH)
        most, most_seconds = timed_search(corpus_workspace, MOST_MATCH)

        assert few["total_matched"] < DEFAULT_SIZE // 2 < most["total_matched"]
        assert most_seconds < MOST_MATCH_SLOWDOWN * few_seconds, f"{most_seconds:.2f} s against {few_seconds:.2f} s"

    def test_a_list_of_every_document_takes_about_as_long_as_a_search(self, corpus_workspace: Workspace) -> None:
        _, search_seconds = timed_search(corpus_workspace, FEW_MATCH)
        started = time.monotonic()
        listed = corpus_workspace.run_json("list")
        list_seconds = time.monotonic() - started

        assert len(listed["documents"]) > DEFAULT_SIZE // 2
        assert list_seconds < LIST_SLOWDOWN * search_seconds, f"{list_seconds:.2f} s against {search_seconds:.2f} s"

    def test_a_pending_revision_and_the_document_it_revises_count_as_one_match(self, workspace: Workspace) -> None:
        workspace.merge(KNOWLEDGE_REPOSITORY, pending_decision(workspace)["number"])
        pending_decision(workspace, SECOND_REVISION)

        result = search(workspace, "--term", "capability manifest")

        assert [found["labels"] for found in result["documents"]] == [[CURRENT], [PENDING]]
        assert (result["total_matched"], result["truncated"]) == (1, False)

    def test_a_draft_is_returned_only_when_its_status_is_asked_for(self, workspace: Workspace) -> None:
        normal = by_name(search(workspace, "--term", "rate limit"))

        asked = by_name(search(workspace, "--term", "rate limit", "--status", "draft"))

        assert RATE_LIMIT_DRAFT.id not in normal
        assert asked[RATE_LIMIT_DRAFT.id]["labels"] == ["draft", NO_APPROVAL_RECORD]

    def test_a_related_decision_of_another_project_is_included_and_an_outside_link_is_not_followed(
        self, workspace: Workspace
    ) -> None:
        result = search(workspace, "--term", "NATS")

        found = by_name(result)
        assert found[PAYLOAD_LIMIT.id]["reached_through"] == f"related of {NATS.id}"
        assert [link for link in result["unresolved_links"] if "example.com" in link]
        assert all("example.com" not in (entry["link"] or "") for entry in result["documents"])

    def test_a_type_or_a_path_prefix_limits_the_search_also_for_linked_documents(self, workspace: Workspace) -> None:
        workspace.configure(workspace.knowledge_remote, documents=DOC_TYPE)

        by_type = search(workspace, "--term", "thirty", "--type", "doc")
        by_prefix = search(workspace, "--term", "thirty", "--path-prefix", "decisions/")

        assert {found["path"].split("/")[0] for found in by_type["documents"]} == {"docs"}
        assert {found["path"].split("/")[0] for found in by_prefix["documents"]} == {"decisions"}

    def test_an_invalid_document_is_reported_and_never_used_as_evidence(self, workspace: Workspace) -> None:
        broken = (
            "---\nid: DECISION-1\nstatus: active\napproved_hash: not-a-hash\n---\n# Retry forever\n\nAlways retry.\n"
        )
        workspace.commit(workspace.knowledge_remote, {"decisions/DECISION-1.md": broken}, "Add a broken document")

        result = search(workspace, *RETRY)

        assert "DECISION-1" not in by_name(result)
        assert [path for path, _ in result["invalid_documents"]] == ["decisions/DECISION-1.md"]

    def test_show_finds_a_pending_decision_by_its_id(self, workspace: Workspace) -> None:
        pull = pending_decision(workspace)

        shown = workspace.run("show", PENDING_ID)

        assert (shown.returncode, shown.stdout.endswith(APPROVED_DECISION)) == (0, True)
        assert f"pending review on {pull['headRefName']}" in shown.stdout.splitlines()[0]

    def test_show_prints_a_document_only_at_the_base_commit_or_a_publication_branch(self, workspace: Workspace) -> None:
        workspace.git(workspace.knowledge_remote, "branch", "private", REF_BRANCH)
        private = workspace.commit(
            workspace.knowledge_remote, {"decisions/secret.md": "# Secret\n"}, "Private", "private"
        )
        base = workspace.refs(workspace.knowledge_remote)[f"refs/heads/{REF_BRANCH}"]

        shown = workspace.run("show", NOTIFICATIONS.id, "--revision", base)
        refused = workspace.run("show", "decisions/secret.md", "--revision", private)

        assert (shown.returncode, shown.stdout.endswith(NOTIFICATIONS.body)) == (0, True)
        assert (refused.returncode, refused.stdout) == (1, "")

    def test_show_prints_one_section_as_committed_and_names_the_sections_when_there_is_no_such_one(
        self, workspace: Workspace
    ) -> None:
        decision = NOTIFICATIONS.body[
            NOTIFICATIONS.body.index("## Decision") : NOTIFICATIONS.body.index("## Alternatives considered")
        ]

        by_heading = workspace.run("show", NOTIFICATIONS.id, "--section", "Decision")
        by_fragment = workspace.run("show", NOTIFICATIONS.id, "--section", "#decision")
        unknown = workspace.run("show", NOTIFICATIONS.id, "--section", "Rollout")

        assert (by_heading.returncode, by_heading.stdout.endswith(decision)) == (0, True)
        assert 'section "Decision"' in by_heading.stdout.splitlines()[0] and "## Context" not in by_heading.stdout
        assert by_fragment.stdout == by_heading.stdout
        assert (unknown.returncode, unknown.stdout) == (1, "")
        assert "Alternatives considered" in unknown.stderr


OPTIONAL_TYPES = pytest.mark.parametrize(
    ("rules", "path", "term"),
    [(PLAN_TYPE, WHOLE_PLAN.path, "sticky sessions"), (DOC_TYPE, LOG_RETENTION_PATH, "transcripts")],
    ids=["plan", "doc"],
)
EVERYTHING = ("--all-projects", "--historical")


class TestOptionalTypes:
    """The sample collection holds a whole plan and a reference document; only a configured type is read."""

    @OPTIONAL_TYPES
    def test_a_file_of_a_type_that_is_off_is_not_listed_and_cannot_be_shown(
        self, workspace: Workspace, rules: dict[str, Any], path: str, term: str
    ) -> None:
        searched = search(workspace, "--term", term, *EVERYTHING)
        listed = workspace.run_json("list", *EVERYTHING)
        shown = workspace.run("show", path)

        assert path not in {found["path"] for found in searched["documents"] + listed["documents"]}
        assert path not in [invalid for invalid, _ in searched["invalid_documents"]]
        assert (shown.returncode, shown.stdout) == (1, "")
        assert "No document" in shown.stderr

    @OPTIONAL_TYPES
    def test_a_file_of_a_type_that_is_on_is_listed_and_shown(
        self, workspace: Workspace, rules: dict[str, Any], path: str, term: str
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=rules)

        searched = search(workspace, "--term", term, *EVERYTHING)
        listed = workspace.run_json("list", *EVERYTHING)
        shown = workspace.run("show", path)

        document_type = next(iter(rules))
        assert {found["type"] for found in searched["documents"] if found["path"] == path} == {document_type}
        assert path in {found["path"] for found in listed["documents"]}
        assert shown.returncode == 0, shown.stderr

    def test_a_search_names_each_document_s_type_for_the_reader(self, workspace: Workspace) -> None:
        workspace.configure(workspace.knowledge_remote, documents=PLAN_TYPE)

        text = workspace.run("search", "--term", "sticky sessions").stdout

        assert "   Type: plan\n" in text and "   Type: decision\n" in text


class TestForPeople:
    """A person at the command line browses, and is told what went wrong in plain words."""

    def test_each_source_line_of_a_document_is_printed_once(self, workspace: Workspace) -> None:
        text = workspace.run("search", "--term", "notifications", "--term", "retried").stdout

        cited = re.findall(rf'^   - \[[^\]]+\] {NOTIFICATIONS.id}, "([^"]+)"', text, re.MULTILINE)
        assert cited.count(NOTIFICATIONS.frontmatter["title"]) == 1
        assert len(cited) == len(set(cited)) > 1

    def test_list_shows_every_document_in_scope_one_line_each(self, workspace: Workspace) -> None:
        pending_decision(workspace)

        listed = workspace.run("list").stdout.splitlines()

        assert any(line.startswith(f"[{PENDING}] {PENDING_ID}") for line in listed)
        assert any(line.startswith(f"[{CURRENT}] {NOTIFICATIONS.id}") for line in listed)

    def test_a_listed_document_is_labelled_and_linked_without_being_read(self, workspace: Workspace) -> None:
        listed = by_name(workspace.run_json("list", "--historical"))
        found = by_name(search(workspace, "--term", "long polling", "--historical"))

        assert {key: listed[POLLING.id][key] for key in ("title", "labels", "superseded_by", "link")} == {
            key: found[POLLING.id][key] for key in ("title", "labels", "superseded_by", "link")
        }
        assert (listed[POLLING.id]["labels"], listed[POLLING.id]["superseded_by"]) == ([HISTORICAL], [NATS.id])
        assert listed[POLLING.id]["sections"] == []

    def test_a_term_of_several_words_matches_them_in_that_order_and_a_quote_is_not_syntax(
        self, workspace: Workspace
    ) -> None:
        in_order = search(workspace, "--term", "webhook signature")
        reversed_order = search(workspace, "--term", "signature webhook")
        quoted = search(workspace, "--term", '"webhook signature"')

        assert [found["id"] for found in in_order["documents"] if not found["reached_through"]] == [WEBHOOKS.id]
        assert reversed_order["total_matched"] == 0
        assert [found["id"] for found in quoted["documents"]] == [found["id"] for found in in_order["documents"]]

    def test_a_brief_search_leaves_out_what_only_an_agent_needs(self, workspace: Workspace) -> None:
        brief = workspace.run("search", "--term", "retry", "--brief").stdout

        assert NOTIFICATIONS.id in brief and "Source lines" not in brief and "guidance" not in brief

    def test_a_question_of_only_common_words_says_which_words_were_ignored(self, workspace: Workspace) -> None:
        asked = workspace.run("search", "why is it so")

        assert (asked.returncode, asked.stdout) == (1, "")
        assert "why, is, it, so" in asked.stderr and "as a term" in asked.stderr

    def test_a_search_with_no_match_says_what_to_try(self, workspace: Workspace) -> None:
        searched = workspace.run("search", "--term", "zeppelin").stdout

        assert "Nothing matched" in searched and "guidance" not in searched

    def test_a_search_with_neither_a_question_nor_a_usable_term_is_a_usage_error(self, workspace: Workspace) -> None:
        asked = workspace.run("search", "--term", " ")

        assert (asked.returncode, asked.stdout) == (2, "")
        assert "give a question or at least one term" in asked.stderr and "--term TERM" in asked.stderr
