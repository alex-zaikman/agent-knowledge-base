"""A publication writes exactly the approved text, once, by the configured strategy, or stops and writes nothing."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pytest

from tests.decisions import (
    APPROVED_DECISION,
    APPROVED_PLAN,
    COMPETING_NOTIFICATIONS,
    DECISION_WITH_AN_EXTRA_SECTION,
    DECISION_WITH_NA_SECTIONS,
    DECISION_WITHOUT_TEMPLATE_SECTIONS,
    LOG_RETENTION,
    LOG_RETENTION_PATH,
    NOTIFICATIONS,
    NOTIFICATIONS_FILE,
    NOTIFICATIONS_SOURCE,
    OTHER_DECISION,
    REFERENCE_DOCUMENT,
    REPLACEMENT_NOTIFICATIONS,
    REPLACEMENT_RETENTION,
    REVISED_NOTIFICATIONS,
    SECOND_REVISION,
    SOURCE,
    THIRD_REVISION,
    WIKI_SOURCE,
)
from tests.kit import (
    APPROVED_AT,
    CONFIGURATION_FILE,
    DECISION,
    DOC_TYPE,
    HASH12,
    KNOWLEDGE_REPOSITORY,
    PLAN_TYPE,
    PROJECT,
    REF_BRANCH,
    Workspace,
    approved_hash,
    changed_configuration,
    compose,
    published_frontmatter,
    short,
)
from tests.peer import DEFAULT_LOGIN, HOST, PullState

MAIN = f"refs/heads/{REF_BRANCH}"
APPROVED_DAY = APPROVED_AT.replace("-", "")
DECISION_HASH = approved_hash(APPROVED_DECISION)
DECISION_ID = f"DECISION-{APPROVED_DAY}-{DECISION_HASH[:6]}"
DECISION_PATH = f"decisions/{DECISION_ID}.md"
DECISION_SLUG = re.sub(r"[^a-z0-9]+", "-", APPROVED_DECISION.splitlines()[0].lower()).strip("-")
DECISION_BRANCH = f"knowledge/{DECISION_ID}/{DECISION_HASH[:HASH12]}"
CUSTOMER_ID = "ADR-7"
DIRECT_COMMIT = {"strategy": "direct_commit"}
NOT_PUBLISHED = "not published"
PENDING = "pending review"
MISSING_ACCESS = re.compile("permission|access", re.IGNORECASE)
REFETCHED_DECISION = APPROVED_DECISION.replace("\n", "\r\n") + "\r\n\r\n"
OTHER_SOURCE = SOURCE.replace("/42", "/43")


def new_document(document_id: str = DECISION_ID, **changes: object) -> tuple[dict[str, object], str]:
    """Return the document a first publication of the approved decision writes."""
    frontmatter = published_frontmatter(document_id, APPROVED_DECISION, SOURCE, approved_at=APPROVED_AT, **changes)
    return frontmatter | {"created": mock.ANY}, APPROVED_DECISION


def changed_paths(workspace: Workspace, branch: str) -> list[str]:
    """Return the paths a publication branch changes, and prove it is one commit on the ref branch."""
    remote = workspace.knowledge_remote
    assert workspace.git(remote, "rev-parse", f"{branch}^") == workspace.git(remote, "rev-parse", REF_BRANCH)
    return workspace.git(remote, "diff", "--name-only", REF_BRANCH, branch).splitlines()


@pytest.fixture
def pending_publication(workspace: Workspace) -> dict[str, object]:
    """The approved decision as an earlier run published it: a branch and its open pull request."""
    frontmatter = published_frontmatter(DECISION_ID, APPROVED_DECISION, SOURCE)
    branch = workspace.publication_branch(DECISION_PATH, frontmatter, APPROVED_DECISION)
    return workspace.peer.open_pull(
        KNOWLEDGE_REPOSITORY, branch, REF_BRANCH, "knowledge: the decision", "Publishes it."
    )


class TestFirstPublication:
    def test_pull_request_strategy_opens_one_pull_request_and_leaves_the_ref_branch(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        before = workspace.refs(workspace.knowledge_remote)

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert after == before | {f"refs/heads/{DECISION_BRANCH}": mock.ANY}
        assert changed_paths(workspace, DECISION_BRANCH) == [DECISION_PATH]
        assert workspace.document(workspace.knowledge_remote, DECISION_BRANCH, DECISION_PATH) == new_document()
        assert [(pull["headRefName"], pull["baseRefName"], pull["state"]) for pull in pulls] == [
            (DECISION_BRANCH, REF_BRANCH, PullState.OPEN)
        ]
        assert result == {
            "Publication": PENDING,
            "Document": f"{DECISION_ID} ({DECISION_PATH})",
            "Approved hash": DECISION_HASH,
            "Base revision": f"{short(before[MAIN])} ({REF_BRANCH})",
            "Commit": short(after[f"refs/heads/{DECISION_BRANCH}"]),
            "Link": pulls[0]["url"],
        }

    def test_the_published_file_is_byte_for_byte_frontmatter_then_the_canonical_text(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        approved_file.write_bytes(REFETCHED_DECISION.encode())

        workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        file = workspace.git_output(workspace.knowledge_remote, "show", f"{DECISION_BRANCH}:{DECISION_PATH}")
        assert file.startswith("---\nid: ") and file.endswith(f"---\n{APPROVED_DECISION}")
        assert f"\napproved_hash: {DECISION_HASH}\n" in file and '\nissue: "42"\n' in file

    def test_without_a_signed_in_gh_the_branch_is_pushed_and_the_compare_link_returned(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.peer.sign_out()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE, "--approved-by", DEFAULT_LOGIN)

        after = workspace.refs(workspace.knowledge_remote)
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
        assert (result["Publication"], result["Commit"], result["Link"]) == (
            "branch pushed, no pull request",
            short(after[f"refs/heads/{DECISION_BRANCH}"]),
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/compare/{REF_BRANCH}...{DECISION_BRANCH}?quick_pull=1",
        )

    def test_direct_commit_strategy_puts_the_document_on_the_ref_branch(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        base = workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        assert list(after) == [MAIN]
        assert workspace.git(workspace.knowledge_remote, "rev-parse", f"{after[MAIN]}^") == base
        assert workspace.document(workspace.knowledge_remote, REF_BRANCH, DECISION_PATH) == new_document()
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
        assert (result["Publication"], result["Commit"], result["Link"]) == (
            "published",
            short(after[MAIN]),
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/blob/{after[MAIN]}/{DECISION_PATH}",
        )

    def test_customer_supplied_id_names_the_document_path_and_branch(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        branch = f"knowledge/{CUSTOMER_ID}/{DECISION_HASH[:HASH12]}"

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE, "--id", CUSTOMER_ID)

        assert workspace.document(workspace.knowledge_remote, branch, f"decisions/{CUSTOMER_ID}.md") == new_document(
            CUSTOMER_ID
        )
        assert (result["Publication"], result["Document"]) == (PENDING, f"{CUSTOMER_ID} (decisions/{CUSTOMER_ID}.md)")

    def test_the_approver_defaults_to_the_git_identity_when_gh_is_signed_out(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.peer.sign_out()

        workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (
            workspace.document(workspace.knowledge_remote, DECISION_BRANCH, DECISION_PATH)[0]["approved_by"]
            == "Dev User"
        )

    def test_a_decision_with_na_template_sections_is_published_unchanged(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.approve(SOURCE, DECISION_WITH_NA_SECTIONS)
        approved_file.write_text(DECISION_WITH_NA_SECTIONS)
        text_hash = approved_hash(DECISION_WITH_NA_SECTIONS)
        document_id = f"DECISION-{APPROVED_DAY}-{text_hash[:6]}"
        path = f"decisions/{document_id}.md"
        branch = f"knowledge/{document_id}/{text_hash[:HASH12]}"

        result = workspace.publish(approved_file, DECISION_WITH_NA_SECTIONS, SOURCE)

        frontmatter = published_frontmatter(document_id, DECISION_WITH_NA_SECTIONS, SOURCE)
        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, path) == (
            frontmatter | {"created": mock.ANY},
            DECISION_WITH_NA_SECTIONS,
        )

    def test_a_decision_with_sections_beyond_the_template_s_is_published_unchanged(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.approve(SOURCE, DECISION_WITH_AN_EXTRA_SECTION)
        approved_file.write_text(DECISION_WITH_AN_EXTRA_SECTION)
        text_hash = approved_hash(DECISION_WITH_AN_EXTRA_SECTION)
        document_id = f"DECISION-{APPROVED_DAY}-{text_hash[:6]}"
        branch = f"knowledge/{document_id}/{text_hash[:HASH12]}"

        result = workspace.publish(approved_file, DECISION_WITH_AN_EXTRA_SECTION, SOURCE)

        assert result["Publication"] == PENDING
        assert (
            workspace.document(workspace.knowledge_remote, branch, f"decisions/{document_id}.md")[1]
            == DECISION_WITH_AN_EXTRA_SECTION
        )


class TestFilePath:
    """A team chooses where a new document goes with the type's `path` pattern."""

    def test_a_new_document_is_written_where_the_type_s_path_pattern_says(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        pattern = {DECISION: {"directory": "decisions", "path": "{year}/{project}/{slug}.md"}}
        workspace.commit(
            workspace.knowledge_remote,
            {CONFIGURATION_FILE: changed_configuration(documents=pattern)},
            "Choose a layout",
        )
        path = f"decisions/{APPROVED_AT[:4]}/{PROJECT}/{DECISION_SLUG}.md"

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], result["Document"]) == (PENDING, f"{DECISION_ID} ({path})")
        assert workspace.document(workspace.knowledge_remote, DECISION_BRANCH, path) == new_document(DECISION_ID)

    def test_a_path_another_document_holds_is_never_overwritten(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        pattern = {DECISION: {"directory": "decisions", "path": "the-decision.md"}}
        workspace.commit(
            workspace.knowledge_remote,
            {
                CONFIGURATION_FILE: changed_configuration(documents=pattern),
                "decisions/the-decision.md": NOTIFICATIONS_FILE,
            },
            "Choose a fixed name",
        )
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "decisions/the-decision.md" in result["Reason"]


class TestRefusals:
    def test_a_text_edited_after_its_approval_is_not_published(self, workspace: Workspace, approved_file: Path) -> None:
        approved_file.write_text(APPROVED_DECISION + "\nAn edit made after the approval.\n")
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert (result["Approved hash"], DECISION_HASH in result["Reason"]) == (DECISION_HASH, True)
        assert ". Suggested correction: " in result["Reason"]

    def test_a_repeated_publication_with_an_unknown_type_is_refused(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.publish(approved_file, APPROVED_DECISION, SOURCE)
        before = workspace.remote_state()

        repeated = workspace.run(
            "publish", str(approved_file), "--type", "rfc", "--approved-hash", DECISION_HASH, "--source", SOURCE
        )

        assert (repeated.returncode, workspace.remote_state()) == (1, before)
        assert "`rfc` is not a configured document type" in repeated.stdout

    def test_a_missing_argument_is_named_with_the_way_to_get_it(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        incomplete = workspace.run("publish", str(approved_file), "--type", DECISION)

        assert incomplete.returncode == 2
        assert "--approved-hash, --source" in incomplete.stderr and "approved-text file" in incomplete.stderr
        assert "usage: agent-knowledge-base publish" in incomplete.stderr

    def test_a_denied_push_is_reported_and_no_other_strategy_is_tried(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.deny_pushes()
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert MISSING_ACCESS.search(result["Reason"])

    def test_a_denied_direct_commit_is_reported_and_no_branch_is_pushed(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        workspace.deny_pushes()
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert MISSING_ACCESS.search(result["Reason"])

    def test_an_existing_document_with_the_same_source_stops_and_names_the_flags(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.approve(NOTIFICATIONS_SOURCE, REVISED_NOTIFICATIONS)
        approved_file.write_text(REVISED_NOTIFICATIONS)
        before = workspace.remote_state()

        result = workspace.publish(approved_file, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert all(word in result["Reason"] for word in (NOTIFICATIONS.id, "--revises", "--supersedes"))

    def test_a_text_without_the_template_sections_is_not_restructured_or_published(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.approve(SOURCE, DECISION_WITHOUT_TEMPLATE_SECTIONS)
        approved_file.write_text(DECISION_WITHOUT_TEMPLATE_SECTIONS)
        before = workspace.remote_state()

        result = workspace.publish(approved_file, DECISION_WITHOUT_TEMPLATE_SECTIONS, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "Constraints" in result["Reason"] and "Consequences" in result["Reason"]
        assert "n/a" in result["Reason"]

    def test_a_publication_whose_pull_request_was_closed_is_reported_and_not_repeated(
        self, workspace: Workspace, approved_file: Path, pending_publication: dict[str, object]
    ) -> None:
        workspace.peer.close_pull(KNOWLEDGE_REPOSITORY, pending_publication["number"])
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "closed" in result["Reason"]

    def test_no_flag_makes_a_pull_request_repository_take_a_direct_commit(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        completed = workspace.run(
            "publish",
            "--type",
            DECISION,
            "--approved-hash",
            DECISION_HASH,
            "--source",
            SOURCE,
            "--strategy",
            "direct_commit",
        )

        assert completed.returncode == 2
        assert list(workspace.refs(workspace.knowledge_remote)) == [MAIN]


class TestRetries:
    def test_a_retry_while_the_pull_request_is_open_returns_that_pull_request(
        self, workspace: Workspace, approved_file: Path, pending_publication: dict[str, object]
    ) -> None:
        approved_file.write_bytes(REFETCHED_DECISION.encode())
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE, "--approved-at", "2026-12-09")

        assert workspace.remote_state() == before
        assert result == {
            "Publication": PENDING,
            "Document": f"{DECISION_ID} ({DECISION_PATH})",
            "Approved hash": DECISION_HASH,
            "Base revision": f"{short(before['refs'][MAIN])} ({REF_BRANCH})",
            "Commit": short(before["refs"][f"refs/heads/{DECISION_BRANCH}"]),
            "Link": pending_publication["url"],
        }

    def test_a_retry_after_the_merge_reports_the_document_as_already_published(
        self, workspace: Workspace, approved_file: Path, pending_publication: dict[str, object]
    ) -> None:
        merged = workspace.merge(KNOWLEDGE_REPOSITORY, pending_publication["number"])
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert workspace.remote_state() == before
        assert (result["Publication"], result["Document"], result["Link"]) == (
            "already published",
            f"{DECISION_ID} ({DECISION_PATH})",
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/blob/{merged}/{DECISION_PATH}",
        )

    def test_a_run_that_died_after_the_push_is_completed_by_opening_only_the_pull_request(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        frontmatter = published_frontmatter(DECISION_ID, APPROVED_DECISION, SOURCE)
        workspace.publication_branch(DECISION_PATH, frontmatter, APPROVED_DECISION)
        refs = workspace.refs(workspace.knowledge_remote)

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert workspace.refs(workspace.knowledge_remote) == refs
        assert [pull["headRefName"] for pull in pulls] == [DECISION_BRANCH]
        assert (result["Publication"], result["Link"]) == (PENDING, pulls[0]["url"])

    def test_a_text_that_a_later_revision_replaced_is_reported_as_already_published(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        for revision in (APPROVED_DECISION, SECOND_REVISION):
            frontmatter = published_frontmatter(DECISION_ID, revision, SOURCE)
            workspace.commit(workspace.knowledge_remote, {DECISION_PATH: compose(frontmatter, revision)}, "Publish")
        before = workspace.remote_state()

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == ("already published", before)


class TestConcurrency:
    def test_a_document_changed_on_the_remote_during_a_direct_commit_stops_the_publication(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        workspace.approve(NOTIFICATIONS_SOURCE, REVISED_NOTIFICATIONS)
        approved_file.write_text(REVISED_NOTIFICATIONS)
        competing_file = NOTIFICATIONS_FILE.replace("tags: [notifications]", "tags: [notifications, delivery]")
        competing_commit = workspace.commit_on_first_push({NOTIFICATIONS.path: competing_file})

        result = workspace.publish(
            approved_file, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
        )

        assert result["Publication"] == NOT_PUBLISHED
        assert workspace.refs(workspace.knowledge_remote) == {MAIN: competing_commit}

    def test_an_unrelated_commit_during_a_direct_commit_is_rebased_over(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        competing_commit = workspace.commit_on_first_push({"README.md": "# Changed meanwhile\n"})

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        assert (result["Publication"], result["Commit"]) == ("published", short(after[MAIN]))
        assert workspace.git(workspace.knowledge_remote, "rev-parse", f"{after[MAIN]}^") == competing_commit
        assert workspace.document(workspace.knowledge_remote, REF_BRANCH, DECISION_PATH) == new_document()

    def test_a_competing_unmerged_revision_of_the_same_document_stops_the_publication(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        competing = NOTIFICATIONS.frontmatter | {"approved_hash": approved_hash(COMPETING_NOTIFICATIONS)}
        branch = workspace.publication_branch(NOTIFICATIONS.path, competing, COMPETING_NOTIFICATIONS)
        workspace.approve(NOTIFICATIONS_SOURCE, REVISED_NOTIFICATIONS)
        approved_file.write_text(REVISED_NOTIFICATIONS)
        before = workspace.remote_state()

        result = workspace.publish(
            approved_file, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
        )

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert branch in result["Reason"]

    def test_two_different_decisions_published_at_once_get_different_ids_and_branches(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        other_file = approved_file.with_name("other-decision.md")
        workspace.approve(OTHER_SOURCE, OTHER_DECISION)
        other_file.write_text(OTHER_DECISION)
        before = workspace.refs(workspace.knowledge_remote)

        with ThreadPoolExecutor(max_workers=2) as runs:
            first = runs.submit(workspace.publish, approved_file, APPROVED_DECISION, SOURCE)
            second = runs.submit(workspace.publish, other_file, OTHER_DECISION, OTHER_SOURCE)
            results = [first.result(), second.result()]

        other_hash = approved_hash(OTHER_DECISION)
        other_branch = f"knowledge/DECISION-{APPROVED_DAY}-{other_hash[:6]}/{other_hash[:HASH12]}"
        assert workspace.refs(workspace.knowledge_remote) == before | {
            f"refs/heads/{DECISION_BRANCH}": mock.ANY,
            f"refs/heads/{other_branch}": mock.ANY,
        }
        assert [result["Publication"] for result in results] == [PENDING, PENDING]

    def test_the_same_decision_published_twice_at_once_converges_on_one_branch_and_pull_request(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        before = workspace.refs(workspace.knowledge_remote)

        with ThreadPoolExecutor(max_workers=2) as runs:
            results = list(runs.map(lambda _: workspace.publish(approved_file, APPROVED_DECISION, SOURCE), range(2)))

        after = workspace.refs(workspace.knowledge_remote)
        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert after == before | {f"refs/heads/{DECISION_BRANCH}": mock.ANY}
        assert [(pull["headRefName"], pull["state"]) for pull in pulls] == [(DECISION_BRANCH, PullState.OPEN)]
        assert [(result["Publication"], result["Commit"], result["Link"]) for result in results] == [
            (PENDING, short(after[f"refs/heads/{DECISION_BRANCH}"]), pulls[0]["url"])
        ] * 2


class TestLifecycle:
    def test_a_revision_keeps_the_id_path_creation_date_and_customer_fields(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        with_customer_field = NOTIFICATIONS_FILE.replace(
            "tags: [notifications]\n", "tags: [notifications]\nreview_board: architecture  # set by the board\n"
        )
        workspace.commit(workspace.knowledge_remote, {NOTIFICATIONS.path: with_customer_field}, "Add a customer field")
        workspace.approve(NOTIFICATIONS_SOURCE, REVISED_NOTIFICATIONS)
        approved_file.write_text(REVISED_NOTIFICATIONS)
        revised_hash = approved_hash(REVISED_NOTIFICATIONS)
        branch = f"knowledge/{NOTIFICATIONS.id}/{revised_hash[:HASH12]}"

        result = workspace.publish(
            approved_file, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
        )

        assert result["Publication"] == PENDING
        assert changed_paths(workspace, branch) == [NOTIFICATIONS.path]
        assert workspace.document(workspace.knowledge_remote, branch, NOTIFICATIONS.path) == (
            NOTIFICATIONS.frontmatter
            | {
                "review_board": "architecture",
                "approved_by": DEFAULT_LOGIN,
                "approved_at": APPROVED_AT,
                "approved_hash": revised_hash,
            },
            REVISED_NOTIFICATIONS,
        )
        assert "# set by the board" in workspace.git(
            workspace.knowledge_remote, "show", f"{branch}:{NOTIFICATIONS.path}"
        )

    def test_a_replacement_adds_the_new_document_and_marks_the_original_superseded_in_one_commit(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.approve(SOURCE, REPLACEMENT_NOTIFICATIONS)
        approved_file.write_text(REPLACEMENT_NOTIFICATIONS)
        new_id = f"DECISION-{APPROVED_DAY}-{approved_hash(REPLACEMENT_NOTIFICATIONS)[:6]}"
        branch = f"knowledge/{new_id}/{approved_hash(REPLACEMENT_NOTIFICATIONS)[:HASH12]}"

        result = workspace.publish(approved_file, REPLACEMENT_NOTIFICATIONS, SOURCE, "--supersedes", NOTIFICATIONS.id)

        assert result["Publication"] == PENDING
        assert changed_paths(workspace, branch) == sorted([NOTIFICATIONS.path, f"decisions/{new_id}.md"])
        assert workspace.document(workspace.knowledge_remote, branch, f"decisions/{new_id}.md") == (
            published_frontmatter(new_id, REPLACEMENT_NOTIFICATIONS, SOURCE, supersedes=[NOTIFICATIONS.id])
            | {"created": mock.ANY},
            REPLACEMENT_NOTIFICATIONS,
        )
        assert workspace.document(workspace.knowledge_remote, branch, NOTIFICATIONS.path) == (
            NOTIFICATIONS.frontmatter | {"status": "superseded", "superseded_by": [new_id]},
            NOTIFICATIONS.body,
        )

    def test_a_replaced_document_without_frontmatter_gains_only_status_and_link_above_its_body(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=DOC_TYPE)
        workspace.approve(SOURCE, REPLACEMENT_RETENTION)
        approved_file.write_text(REPLACEMENT_RETENTION)
        new_id = f"DECISION-{APPROVED_DAY}-{approved_hash(REPLACEMENT_RETENTION)[:6]}"
        branch = f"knowledge/{new_id}/{approved_hash(REPLACEMENT_RETENTION)[:HASH12]}"

        result = workspace.publish(approved_file, REPLACEMENT_RETENTION, SOURCE, "--supersedes", LOG_RETENTION_PATH)

        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, LOG_RETENTION_PATH) == (
            {"status": "superseded", "superseded_by": [new_id]},
            LOG_RETENTION,
        )
        assert workspace.document(workspace.knowledge_remote, branch, f"decisions/{new_id}.md")[0]["supersedes"] == [
            LOG_RETENTION_PATH
        ]

    def test_kept_branches_of_squash_merged_revisions_do_not_block_the_next_revision(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        for revision in (APPROVED_DECISION, SECOND_REVISION):
            frontmatter = published_frontmatter(DECISION_ID, revision, SOURCE)
            kept_branch = workspace.publication_branch(DECISION_PATH, frontmatter, revision)
            pull = workspace.peer.open_pull(
                KNOWLEDGE_REPOSITORY, kept_branch, REF_BRANCH, "knowledge: the decision", "Publishes it."
            )
            workspace.merge(KNOWLEDGE_REPOSITORY, pull["number"], squash=True)
        workspace.approve(SOURCE, THIRD_REVISION)
        approved_file.write_text(THIRD_REVISION)
        before = workspace.refs(workspace.knowledge_remote)
        branch = f"knowledge/{DECISION_ID}/{approved_hash(THIRD_REVISION)[:HASH12]}"

        result = workspace.publish(approved_file, THIRD_REVISION, SOURCE, "--revises", DECISION_ID)

        assert result["Publication"] == PENDING
        assert workspace.refs(workspace.knowledge_remote) == before | {f"refs/heads/{branch}": mock.ANY}
        assert workspace.document(workspace.knowledge_remote, branch, DECISION_PATH)[1] == THIRD_REVISION


class TestTrustedConfiguration:
    def test_configuration_on_a_publication_branch_is_ignored(self, workspace: Workspace, approved_file: Path) -> None:
        untrusted_branch = "knowledge/CONFIG-1/000000000000"
        workspace.git(workspace.knowledge_remote, "branch", untrusted_branch, REF_BRANCH)
        workspace.configure(workspace.knowledge_remote, untrusted_branch, publish=DIRECT_COMMIT)
        ref_commit = workspace.refs(workspace.knowledge_remote)[MAIN]

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        assert (result["Publication"], workspace.refs(workspace.knowledge_remote)[MAIN]) == (PENDING, ref_commit)


OPTIONAL_TYPES = pytest.mark.parametrize(
    ("document_type", "rules", "text"),
    [("plan", PLAN_TYPE, APPROVED_PLAN), ("doc", DOC_TYPE, REFERENCE_DOCUMENT)],
    ids=["plan", "doc"],
)


def optional_document(document_type: str, rules: dict[str, dict[str, object]], text: str) -> tuple[str, str, str]:
    """Return the ID, path, and branch of a first publication of a text under an optional type."""
    text_hash = approved_hash(text)
    document_id = f"{document_type.upper()}-{APPROVED_DAY}-{text_hash[:6]}"
    return (
        document_id,
        f"{rules[document_type]['directory']}/{document_id}.md",
        f"knowledge/{document_id}/{text_hash[:HASH12]}",
    )


class TestOptionalTypes:
    """Whole plans and reference documents are stored only where the configuration defines their type."""

    @OPTIONAL_TYPES
    def test_a_type_that_is_off_is_refused_with_the_configured_types_before_anything_is_written(
        self, workspace: Workspace, approved_file: Path, document_type: str, rules: dict, text: str
    ) -> None:
        approved_file.write_text(text)
        before = workspace.remote_state()

        guidance = workspace.run("publish", "--guidance", "--type", document_type)
        result = workspace.publish(approved_file, text, SOURCE, document_type=document_type)

        refusal = f"`{document_type}` is not a configured document type"
        assert (guidance.returncode, guidance.stdout) == (1, "")
        assert refusal in guidance.stderr and "Use one of: decision." in guidance.stderr
        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "Use one of: decision." in result["Reason"] and CONFIGURATION_FILE in result["Reason"]

    @OPTIONAL_TYPES
    def test_a_type_that_is_on_takes_the_text_whole(
        self, workspace: Workspace, approved_file: Path, document_type: str, rules: dict, text: str
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=rules)
        approved_file.write_text(text)
        document_id, path, branch = optional_document(document_type, rules, text)

        guidance = workspace.run("publish", "--guidance", "--type", document_type)
        result = workspace.publish(approved_file, text, SOURCE, document_type=document_type)

        assert (guidance.returncode, f"Template for `{document_type}`:\n\nnone" in guidance.stdout) == (0, True)
        assert (result["Publication"], result["Document"]) == (PENDING, f"{document_id} ({path})")
        assert workspace.document(workspace.knowledge_remote, branch, path)[1] == text

    def test_a_plan_s_required_issue_is_asked_for_and_na_is_recorded_when_given(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=PLAN_TYPE)
        approved_file.write_text(APPROVED_PLAN)
        _, path, branch = optional_document("plan", PLAN_TYPE, APPROVED_PLAN)
        before = workspace.remote_state()

        stopped = workspace.publish(approved_file, APPROVED_PLAN, WIKI_SOURCE, document_type="plan")
        stopped_state = workspace.remote_state()
        recorded = workspace.publish(approved_file, APPROVED_PLAN, WIKI_SOURCE, "--issue", "n/a", document_type="plan")

        assert (stopped["Publication"], stopped_state) == (NOT_PUBLISHED, before)
        assert "issue" in stopped["Reason"] and "n/a" in stopped["Reason"]
        assert recorded["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, path)[0]["issue"] == "n/a"

    def test_with_plans_on_a_plan_and_the_decision_of_one_source_are_both_published(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, documents=PLAN_TYPE, publish=DIRECT_COMMIT)
        plan_id, plan_path, _ = optional_document("plan", PLAN_TYPE, APPROVED_PLAN)
        approved_file.write_text(APPROVED_PLAN)
        plan = workspace.publish(approved_file, APPROVED_PLAN, SOURCE, document_type="plan")
        approved_file.write_text(APPROVED_DECISION)

        decision = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)
        second_plan = workspace.publish(approved_file, APPROVED_DECISION, SOURCE, document_type="plan")

        assert (plan["Publication"], plan["Document"]) == ("published", f"{plan_id} ({plan_path})")
        assert (decision["Publication"], decision["Document"]) == ("published", f"{DECISION_ID} ({DECISION_PATH})")
        assert second_plan["Publication"] == NOT_PUBLISHED and plan_id in second_plan["Reason"]
        assert DECISION_ID not in second_plan["Reason"]

    @pytest.mark.parametrize("plans_on", [True, False], ids=["another type", "a type since turned off"])
    def test_a_text_pending_under_another_type_is_published_as_a_new_document(
        self, workspace: Workspace, approved_file: Path, plans_on: bool
    ) -> None:
        if plans_on:
            workspace.configure(workspace.knowledge_remote, documents=PLAN_TYPE)
        plan_id, plan_path, plan_branch = optional_document("plan", PLAN_TYPE, APPROVED_DECISION)
        workspace.publication_branch(
            plan_path, published_frontmatter(plan_id, APPROVED_DECISION, SOURCE), APPROVED_DECISION
        )
        workspace.peer.open_pull(KNOWLEDGE_REPOSITORY, plan_branch, REF_BRANCH, "knowledge: the plan", "Publishes it.")
        before = workspace.refs(workspace.knowledge_remote)

        result = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)

        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert workspace.refs(workspace.knowledge_remote) == before | {f"refs/heads/{DECISION_BRANCH}": mock.ANY}
        assert (result["Publication"], result["Document"]) == (PENDING, f"{DECISION_ID} ({DECISION_PATH})")
        assert [pull["headRefName"] for pull in pulls] == [plan_branch, DECISION_BRANCH]
        assert result["Link"] == pulls[1]["url"]

    def test_a_decision_pending_review_stays_pending_when_its_text_has_landed_as_a_plan(
        self, workspace: Workspace, approved_file: Path
    ) -> None:
        plan_id, plan_path, _ = optional_document("plan", PLAN_TYPE, APPROVED_DECISION)
        workspace.configure(workspace.knowledge_remote, documents=PLAN_TYPE)
        workspace.commit(
            workspace.knowledge_remote,
            {plan_path: compose(published_frontmatter(plan_id, APPROVED_DECISION, SOURCE), APPROVED_DECISION)},
            "Publish the text as a plan",
        )
        pending = (PENDING, f"{DECISION_ID} ({DECISION_PATH})")

        first = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)
        again = workspace.publish(approved_file, APPROVED_DECISION, SOURCE)
        listed = workspace.run_json("list", "--historical")["documents"]
        shown = workspace.run("show", DECISION_ID)

        assert [(result["Publication"], result["Document"]) for result in (first, again)] == [pending, pending]
        assert {found["id"]: found["labels"] for found in listed if found["id"] in (plan_id, DECISION_ID)} == {
            plan_id: ["current"],
            DECISION_ID: [PENDING],
        }
        assert (shown.returncode, PENDING in shown.stdout) == (0, True), shown.stderr
