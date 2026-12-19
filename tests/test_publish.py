"""A publication writes exactly the approved text, once, by the configured strategy, or stops and writes nothing."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pytest

from tests.kit import (
    APPROVED_AT,
    CODING_REPOSITORY,
    CONFIGURATION_FILE,
    HASH12,
    KNOWLEDGE_REPOSITORY,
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
from tests.plans import (
    APPROVED_PLAN,
    COMPETING_NOTIFICATIONS,
    LOG_RETENTION,
    LOG_RETENTION_PATH,
    NOTIFICATIONS,
    NOTIFICATIONS_FILE,
    NOTIFICATIONS_SOURCE,
    OTHER_PLAN,
    PLAN_FILE,
    PLAN_WITH_NA_SECTIONS,
    PLAN_WITHOUT_TEMPLATE_SECTIONS,
    REPLACEMENT_NOTIFICATIONS,
    REPLACEMENT_RETENTION,
    REVISED_NOTIFICATIONS,
    SECOND_REVISION,
    SOURCE,
    THIRD_REVISION,
    WIKI_SOURCE,
)

MAIN = f"refs/heads/{REF_BRANCH}"
PLAN_HASH = approved_hash(APPROVED_PLAN)
PLAN_ID = f"PLAN-{APPROVED_AT.replace('-', '')}-{PLAN_HASH[:6]}"
PLAN_PATH = f"plans/{PLAN_ID}.md"
PLAN_SLUG = re.sub(r"[^a-z0-9]+", "-", APPROVED_PLAN.splitlines()[0].lower()).strip("-")
PLAN_BRANCH = f"knowledge/{PLAN_ID}/{PLAN_HASH[:HASH12]}"
CUSTOMER_ID = "ADR-7"
DIRECT_COMMIT = {"strategy": "direct_commit"}
NOT_PUBLISHED = "not published"
PENDING = "pending review"
MISSING_ACCESS = re.compile("permission|access", re.IGNORECASE)
REFETCHED_PLAN = APPROVED_PLAN.replace("\n", "\r\n") + "\r\n\r\n"
OTHER_PLAN_FILE = "other-plan.md"
OTHER_SOURCE = SOURCE.replace("/42", "/43")


def new_document(document_id: str = PLAN_ID, **changes: object) -> tuple[dict[str, object], str]:
    """Return the document a first publication of the approved plan writes."""
    frontmatter = published_frontmatter(document_id, APPROVED_PLAN, SOURCE, approved_at=APPROVED_AT, **changes)
    return frontmatter | {"created": mock.ANY}, APPROVED_PLAN


def changed_paths(workspace: Workspace, branch: str) -> list[str]:
    """Return the paths a publication branch changes, and prove it is one commit on the ref branch."""
    remote = workspace.knowledge_remote
    assert workspace.git(remote, "rev-parse", f"{branch}^") == workspace.git(remote, "rev-parse", REF_BRANCH)
    return workspace.git(remote, "diff", "--name-only", REF_BRANCH, branch).splitlines()


@pytest.fixture
def pending_publication(workspace: Workspace) -> dict[str, object]:
    """The approved plan as an earlier run published it: a branch and its open pull request."""
    frontmatter = published_frontmatter(PLAN_ID, APPROVED_PLAN, SOURCE)
    branch = workspace.publication_branch(PLAN_PATH, frontmatter, APPROVED_PLAN)
    return workspace.peer.open_pull(KNOWLEDGE_REPOSITORY, branch, REF_BRANCH, "knowledge: the plan", "Publishes it.")


class TestFirstPublication:
    def test_pull_request_strategy_opens_one_pull_request_and_leaves_the_ref_branch(
        self, workspace: Workspace, plan: Path
    ) -> None:
        before = workspace.refs(workspace.knowledge_remote)

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert after == before | {f"refs/heads/{PLAN_BRANCH}": mock.ANY}
        assert changed_paths(workspace, PLAN_BRANCH) == [PLAN_PATH]
        assert workspace.document(workspace.knowledge_remote, PLAN_BRANCH, PLAN_PATH) == new_document()
        assert [(pull["headRefName"], pull["baseRefName"], pull["state"]) for pull in pulls] == [
            (PLAN_BRANCH, REF_BRANCH, PullState.OPEN)
        ]
        assert result == {
            "Publication": PENDING,
            "Document": f"{PLAN_ID} ({PLAN_PATH})",
            "Approved hash": PLAN_HASH,
            "Base revision": f"{short(before[MAIN])} ({REF_BRANCH})",
            "Commit": short(after[f"refs/heads/{PLAN_BRANCH}"]),
            "Link": pulls[0]["url"],
        }

    def test_the_published_file_is_byte_for_byte_frontmatter_then_the_canonical_text(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_bytes(REFETCHED_PLAN.encode())

        workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        file = workspace.git_output(workspace.knowledge_remote, "show", f"{PLAN_BRANCH}:{PLAN_PATH}")
        assert file.startswith("---\nid: ") and file.endswith(f"---\n{APPROVED_PLAN}")
        assert f"\napproved_hash: {PLAN_HASH}\n" in file and '\nissue: "42"\n' in file

    def test_without_a_signed_in_gh_the_branch_is_pushed_and_the_compare_link_returned(
        self, workspace: Workspace, plan: Path
    ) -> None:
        workspace.peer.sign_out()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE, "--approved-by", DEFAULT_LOGIN)

        after = workspace.refs(workspace.knowledge_remote)
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
        assert (result["Publication"], result["Commit"], result["Link"]) == (
            "branch pushed, no pull request",
            short(after[f"refs/heads/{PLAN_BRANCH}"]),
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/compare/{REF_BRANCH}...{PLAN_BRANCH}?quick_pull=1",
        )

    def test_direct_commit_strategy_puts_the_document_on_the_ref_branch(self, workspace: Workspace, plan: Path) -> None:
        base = workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        assert list(after) == [MAIN]
        assert workspace.git(workspace.knowledge_remote, "rev-parse", f"{after[MAIN]}^") == base
        assert workspace.document(workspace.knowledge_remote, REF_BRANCH, PLAN_PATH) == new_document()
        assert workspace.peer.pulls(KNOWLEDGE_REPOSITORY) == []
        assert (result["Publication"], result["Commit"], result["Link"]) == (
            "published",
            short(after[MAIN]),
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/blob/{after[MAIN]}/{PLAN_PATH}",
        )

    def test_same_repository_publication_leaves_the_checkout_and_other_refs_alone(
        self, same_repository: Workspace, plan: Path
    ) -> None:
        workspace = same_repository
        workspace.git(workspace.coding_remote, "branch", "teammate", REF_BRANCH)
        workspace.git(workspace.coding, "fetch", "--quiet", "origin")
        workspace.git(workspace.coding_remote, "branch", "--delete", "teammate")
        workspace.git(workspace.coding, "switch", "--quiet", "--create", "feature")
        (workspace.coding / "README.md").write_text("# Work in progress\n")
        (workspace.coding / "notes.txt").write_text("untracked\n")

        def checkout() -> dict[str, object]:
            refs = workspace.refs(workspace.coding)
            return {
                "status": workspace.git(workspace.coding, "status", "--porcelain", "--branch"),
                "worktrees": workspace.git(workspace.coding, "worktree", "list"),
                "local branches": {ref: commit for ref, commit in refs.items() if ref.startswith("refs/heads/")},
                "teammate's remote-tracking ref": refs["refs/remotes/origin/teammate"],
            }

        before = checkout()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert checkout() == before
        assert result["Publication"] == PENDING
        assert workspace.document(workspace.coding_remote, PLAN_BRANCH, PLAN_PATH) == new_document()
        assert [pull["headRefName"] for pull in workspace.peer.pulls(CODING_REPOSITORY)] == [PLAN_BRANCH]

    def test_customer_supplied_id_names_the_document_path_and_branch(self, workspace: Workspace, plan: Path) -> None:
        branch = f"knowledge/{CUSTOMER_ID}/{PLAN_HASH[:HASH12]}"

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE, "--id", CUSTOMER_ID)

        assert workspace.document(workspace.knowledge_remote, branch, f"plans/{CUSTOMER_ID}.md") == new_document(
            CUSTOMER_ID
        )
        assert (result["Publication"], result["Document"]) == (PENDING, f"{CUSTOMER_ID} (plans/{CUSTOMER_ID}.md)")

    def test_the_approver_defaults_to_the_git_identity_when_gh_is_signed_out(
        self, workspace: Workspace, plan: Path
    ) -> None:
        workspace.peer.sign_out()

        workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert workspace.document(workspace.knowledge_remote, PLAN_BRANCH, PLAN_PATH)[0]["approved_by"] == "Dev User"

    def test_a_required_issue_the_developer_marks_na_is_published(self, workspace: Workspace, plan: Path) -> None:
        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, WIKI_SOURCE, "--issue", "n/a")

        frontmatter = published_frontmatter(PLAN_ID, APPROVED_PLAN, WIKI_SOURCE, issue="n/a")
        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, PLAN_BRANCH, PLAN_PATH) == (
            frontmatter | {"created": mock.ANY},
            APPROVED_PLAN,
        )

    def test_a_plan_with_na_template_sections_is_published_unchanged(self, workspace: Workspace, plan: Path) -> None:
        plan.write_text(PLAN_WITH_NA_SECTIONS)
        text_hash = approved_hash(PLAN_WITH_NA_SECTIONS)
        document_id = f"PLAN-{APPROVED_AT.replace('-', '')}-{text_hash[:6]}"
        path = f"plans/{document_id}.md"
        branch = f"knowledge/{document_id}/{text_hash[:HASH12]}"

        result = workspace.publish(PLAN_FILE, PLAN_WITH_NA_SECTIONS, SOURCE)

        frontmatter = published_frontmatter(document_id, PLAN_WITH_NA_SECTIONS, SOURCE)
        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, path) == (
            frontmatter | {"created": mock.ANY},
            PLAN_WITH_NA_SECTIONS,
        )


class TestFilePath:
    """A team chooses where a new document goes with the type's `path` pattern."""

    def test_a_new_document_is_written_where_the_type_s_path_pattern_says(
        self, workspace: Workspace, plan: Path
    ) -> None:
        pattern = {"plan": {"directory": "plans", "path": "{year}/{project}/{slug}.md"}}
        workspace.commit(
            workspace.knowledge_remote,
            {CONFIGURATION_FILE: changed_configuration(documents=pattern)},
            "Choose a layout",
        )
        path = f"plans/{APPROVED_AT[:4]}/{PROJECT}/{PLAN_SLUG}.md"

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], result["Document"]) == (PENDING, f"{PLAN_ID} ({path})")
        assert workspace.document(workspace.knowledge_remote, PLAN_BRANCH, path) == new_document(PLAN_ID)

    def test_a_path_another_document_holds_is_never_overwritten(self, workspace: Workspace, plan: Path) -> None:
        pattern = {"plan": {"directory": "plans", "path": "the-plan.md"}}
        workspace.commit(
            workspace.knowledge_remote,
            {CONFIGURATION_FILE: changed_configuration(documents=pattern), "plans/the-plan.md": NOTIFICATIONS_FILE},
            "Choose a fixed name",
        )
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "plans/the-plan.md" in result["Reason"]


class TestRefusals:
    def test_a_text_edited_after_its_approval_is_not_published(self, workspace: Workspace, plan: Path) -> None:
        plan.write_text(APPROVED_PLAN + "\nAn edit made after the approval.\n")
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert (result["Approved hash"], PLAN_HASH in result["Reason"]) == (PLAN_HASH, True)
        assert ". Suggested correction: " in result["Reason"]

    def test_a_repeated_publication_with_an_unknown_type_is_refused(self, workspace: Workspace, plan: Path) -> None:
        workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)
        before = workspace.remote_state()

        repeated = workspace.run(
            "publish", PLAN_FILE, "--type", "rfc", "--approved-hash", PLAN_HASH, "--source", SOURCE
        )

        assert (repeated.returncode, workspace.remote_state()) == (1, before)
        assert "`rfc` is not a configured document type" in repeated.stdout

    def test_a_missing_argument_is_named_with_the_way_to_get_it(self, workspace: Workspace, plan: Path) -> None:
        incomplete = workspace.run("publish", PLAN_FILE, "--type", "plan")

        assert incomplete.returncode == 2
        assert "--approved-hash, --source" in incomplete.stderr and "approved-text file" in incomplete.stderr
        assert "usage: agent-knowledge-base publish" in incomplete.stderr

    def test_a_denied_push_is_reported_and_no_other_strategy_is_tried(self, workspace: Workspace, plan: Path) -> None:
        workspace.deny_pushes()
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert MISSING_ACCESS.search(result["Reason"])

    def test_a_denied_direct_commit_is_reported_and_no_branch_is_pushed(self, workspace: Workspace, plan: Path) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        workspace.deny_pushes()
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert MISSING_ACCESS.search(result["Reason"])

    def test_an_existing_document_with_the_same_source_stops_and_names_the_flags(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(REVISED_NOTIFICATIONS)
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert all(word in result["Reason"] for word in (NOTIFICATIONS.id, "--revises", "--supersedes"))

    def test_a_missing_required_issue_stops_the_publication(self, workspace: Workspace, plan: Path) -> None:
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, WIKI_SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "issue" in result["Reason"] and "n/a" in result["Reason"]

    def test_a_text_without_the_template_sections_is_not_restructured_or_published(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(PLAN_WITHOUT_TEMPLATE_SECTIONS)
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, PLAN_WITHOUT_TEMPLATE_SECTIONS, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "Constraints" in result["Reason"] and "Consequences" in result["Reason"]
        assert "n/a" in result["Reason"]

    def test_a_publication_whose_pull_request_was_closed_is_reported_and_not_repeated(
        self, workspace: Workspace, plan: Path, pending_publication: dict[str, object]
    ) -> None:
        workspace.peer.close_pull(KNOWLEDGE_REPOSITORY, pending_publication["number"])
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert "closed" in result["Reason"]

    def test_no_flag_makes_a_pull_request_repository_take_a_direct_commit(
        self, workspace: Workspace, plan: Path
    ) -> None:
        completed = workspace.run(
            "publish",
            PLAN_FILE,
            "--type",
            "plan",
            "--approved-hash",
            PLAN_HASH,
            "--source",
            SOURCE,
            "--strategy",
            "direct_commit",
        )

        assert completed.returncode == 2
        assert list(workspace.refs(workspace.knowledge_remote)) == [MAIN]


class TestRetries:
    def test_a_retry_while_the_pull_request_is_open_returns_that_pull_request(
        self, workspace: Workspace, plan: Path, pending_publication: dict[str, object]
    ) -> None:
        plan.write_bytes(REFETCHED_PLAN.encode())
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE, "--approved-at", "2026-12-09")

        assert workspace.remote_state() == before
        assert result == {
            "Publication": PENDING,
            "Document": f"{PLAN_ID} ({PLAN_PATH})",
            "Approved hash": PLAN_HASH,
            "Base revision": f"{short(before['refs'][MAIN])} ({REF_BRANCH})",
            "Commit": short(before["refs"][f"refs/heads/{PLAN_BRANCH}"]),
            "Link": pending_publication["url"],
        }

    def test_a_retry_after_the_merge_reports_the_document_as_already_published(
        self, workspace: Workspace, plan: Path, pending_publication: dict[str, object]
    ) -> None:
        merged = workspace.merge(KNOWLEDGE_REPOSITORY, pending_publication["number"])
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert workspace.remote_state() == before
        assert (result["Publication"], result["Document"], result["Link"]) == (
            "already published",
            f"{PLAN_ID} ({PLAN_PATH})",
            f"https://{HOST}/{KNOWLEDGE_REPOSITORY}/blob/{merged}/{PLAN_PATH}",
        )

    def test_a_run_that_died_after_the_push_is_completed_by_opening_only_the_pull_request(
        self, workspace: Workspace, plan: Path
    ) -> None:
        frontmatter = published_frontmatter(PLAN_ID, APPROVED_PLAN, SOURCE)
        workspace.publication_branch(PLAN_PATH, frontmatter, APPROVED_PLAN)
        refs = workspace.refs(workspace.knowledge_remote)

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert workspace.refs(workspace.knowledge_remote) == refs
        assert [pull["headRefName"] for pull in pulls] == [PLAN_BRANCH]
        assert (result["Publication"], result["Link"]) == (PENDING, pulls[0]["url"])

    def test_a_text_that_a_later_revision_replaced_is_reported_as_already_published(
        self, workspace: Workspace, plan: Path
    ) -> None:
        for revision in (APPROVED_PLAN, SECOND_REVISION):
            frontmatter = published_frontmatter(PLAN_ID, revision, SOURCE)
            workspace.commit(workspace.knowledge_remote, {PLAN_PATH: compose(frontmatter, revision)}, "Publish")
        before = workspace.remote_state()

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.remote_state()) == ("already published", before)


class TestConcurrency:
    def test_a_document_changed_on_the_remote_during_a_direct_commit_stops_the_publication(
        self, workspace: Workspace, plan: Path
    ) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        plan.write_text(REVISED_NOTIFICATIONS)
        competing_file = NOTIFICATIONS_FILE.replace("tags: [notifications]", "tags: [notifications, delivery]")
        competing_commit = workspace.commit_on_first_push({NOTIFICATIONS.path: competing_file})

        result = workspace.publish(
            PLAN_FILE, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
        )

        assert result["Publication"] == NOT_PUBLISHED
        assert workspace.refs(workspace.knowledge_remote) == {MAIN: competing_commit}

    def test_an_unrelated_commit_during_a_direct_commit_is_rebased_over(self, workspace: Workspace, plan: Path) -> None:
        workspace.configure(workspace.knowledge_remote, publish=DIRECT_COMMIT)
        competing_commit = workspace.commit_on_first_push({"README.md": "# Changed meanwhile\n"})

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        after = workspace.refs(workspace.knowledge_remote)
        assert (result["Publication"], result["Commit"]) == ("published", short(after[MAIN]))
        assert workspace.git(workspace.knowledge_remote, "rev-parse", f"{after[MAIN]}^") == competing_commit
        assert workspace.document(workspace.knowledge_remote, REF_BRANCH, PLAN_PATH) == new_document()

    def test_a_competing_unmerged_revision_of_the_same_document_stops_the_publication(
        self, workspace: Workspace, plan: Path
    ) -> None:
        competing = NOTIFICATIONS.frontmatter | {"approved_hash": approved_hash(COMPETING_NOTIFICATIONS)}
        branch = workspace.publication_branch(NOTIFICATIONS.path, competing, COMPETING_NOTIFICATIONS)
        plan.write_text(REVISED_NOTIFICATIONS)
        before = workspace.remote_state()

        result = workspace.publish(
            PLAN_FILE, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
        )

        assert (result["Publication"], workspace.remote_state()) == (NOT_PUBLISHED, before)
        assert branch in result["Reason"]

    def test_two_different_plans_published_at_once_get_different_ids_and_branches(
        self, workspace: Workspace, plan: Path
    ) -> None:
        (workspace.coding / OTHER_PLAN_FILE).write_text(OTHER_PLAN)
        before = workspace.refs(workspace.knowledge_remote)

        with ThreadPoolExecutor(max_workers=2) as runs:
            first = runs.submit(workspace.publish, PLAN_FILE, APPROVED_PLAN, SOURCE)
            second = runs.submit(workspace.publish, OTHER_PLAN_FILE, OTHER_PLAN, OTHER_SOURCE)
            results = [first.result(), second.result()]

        other_branch = f"knowledge/PLAN-{APPROVED_AT.replace('-', '')}-{approved_hash(OTHER_PLAN)[:6]}/{approved_hash(OTHER_PLAN)[:HASH12]}"
        assert workspace.refs(workspace.knowledge_remote) == before | {
            f"refs/heads/{PLAN_BRANCH}": mock.ANY,
            f"refs/heads/{other_branch}": mock.ANY,
        }
        assert [result["Publication"] for result in results] == [PENDING, PENDING]

    def test_the_same_plan_published_twice_at_once_converges_on_one_branch_and_pull_request(
        self, workspace: Workspace, plan: Path
    ) -> None:
        before = workspace.refs(workspace.knowledge_remote)

        with ThreadPoolExecutor(max_workers=2) as runs:
            results = list(runs.map(lambda _: workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE), range(2)))

        after = workspace.refs(workspace.knowledge_remote)
        pulls = workspace.peer.pulls(KNOWLEDGE_REPOSITORY)
        assert after == before | {f"refs/heads/{PLAN_BRANCH}": mock.ANY}
        assert [(pull["headRefName"], pull["state"]) for pull in pulls] == [(PLAN_BRANCH, PullState.OPEN)]
        assert [(result["Publication"], result["Commit"], result["Link"]) for result in results] == [
            (PENDING, short(after[f"refs/heads/{PLAN_BRANCH}"]), pulls[0]["url"])
        ] * 2


class TestLifecycle:
    def test_a_revision_keeps_the_id_path_creation_date_and_customer_fields(
        self, workspace: Workspace, plan: Path
    ) -> None:
        with_customer_field = NOTIFICATIONS_FILE.replace(
            "tags: [notifications]\n", "tags: [notifications]\nreview_board: architecture  # set by the board\n"
        )
        workspace.commit(workspace.knowledge_remote, {NOTIFICATIONS.path: with_customer_field}, "Add a customer field")
        plan.write_text(REVISED_NOTIFICATIONS)
        revised_hash = approved_hash(REVISED_NOTIFICATIONS)
        branch = f"knowledge/{NOTIFICATIONS.id}/{revised_hash[:HASH12]}"

        result = workspace.publish(
            PLAN_FILE, REVISED_NOTIFICATIONS, NOTIFICATIONS_SOURCE, "--revises", NOTIFICATIONS.id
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
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(REPLACEMENT_NOTIFICATIONS)
        new_id = f"PLAN-{APPROVED_AT.replace('-', '')}-{approved_hash(REPLACEMENT_NOTIFICATIONS)[:6]}"
        branch = f"knowledge/{new_id}/{approved_hash(REPLACEMENT_NOTIFICATIONS)[:HASH12]}"

        result = workspace.publish(PLAN_FILE, REPLACEMENT_NOTIFICATIONS, SOURCE, "--supersedes", NOTIFICATIONS.id)

        assert result["Publication"] == PENDING
        assert changed_paths(workspace, branch) == sorted([NOTIFICATIONS.path, f"plans/{new_id}.md"])
        assert workspace.document(workspace.knowledge_remote, branch, f"plans/{new_id}.md") == (
            published_frontmatter(new_id, REPLACEMENT_NOTIFICATIONS, SOURCE, supersedes=[NOTIFICATIONS.id])
            | {"created": mock.ANY},
            REPLACEMENT_NOTIFICATIONS,
        )
        assert workspace.document(workspace.knowledge_remote, branch, NOTIFICATIONS.path) == (
            NOTIFICATIONS.frontmatter | {"status": "superseded", "superseded_by": [new_id]},
            NOTIFICATIONS.body,
        )

    def test_a_replaced_document_without_frontmatter_gains_only_status_and_link_above_its_body(
        self, workspace: Workspace, plan: Path
    ) -> None:
        plan.write_text(REPLACEMENT_RETENTION)
        new_id = f"PLAN-{APPROVED_AT.replace('-', '')}-{approved_hash(REPLACEMENT_RETENTION)[:6]}"
        branch = f"knowledge/{new_id}/{approved_hash(REPLACEMENT_RETENTION)[:HASH12]}"

        result = workspace.publish(PLAN_FILE, REPLACEMENT_RETENTION, SOURCE, "--supersedes", LOG_RETENTION_PATH)

        assert result["Publication"] == PENDING
        assert workspace.document(workspace.knowledge_remote, branch, LOG_RETENTION_PATH) == (
            {"status": "superseded", "superseded_by": [new_id]},
            LOG_RETENTION,
        )
        assert workspace.document(workspace.knowledge_remote, branch, f"plans/{new_id}.md")[0]["supersedes"] == [
            LOG_RETENTION_PATH
        ]

    def test_kept_branches_of_squash_merged_revisions_do_not_block_the_next_revision(
        self, workspace: Workspace, plan: Path
    ) -> None:
        for revision in (APPROVED_PLAN, SECOND_REVISION):
            frontmatter = published_frontmatter(PLAN_ID, revision, SOURCE)
            kept_branch = workspace.publication_branch(PLAN_PATH, frontmatter, revision)
            pull = workspace.peer.open_pull(
                KNOWLEDGE_REPOSITORY, kept_branch, REF_BRANCH, "knowledge: the plan", "Publishes it."
            )
            workspace.merge(KNOWLEDGE_REPOSITORY, pull["number"], squash=True)
        plan.write_text(THIRD_REVISION)
        before = workspace.refs(workspace.knowledge_remote)
        branch = f"knowledge/{PLAN_ID}/{approved_hash(THIRD_REVISION)[:HASH12]}"

        result = workspace.publish(PLAN_FILE, THIRD_REVISION, SOURCE, "--revises", PLAN_ID)

        assert result["Publication"] == PENDING
        assert workspace.refs(workspace.knowledge_remote) == before | {f"refs/heads/{branch}": mock.ANY}
        assert workspace.document(workspace.knowledge_remote, branch, PLAN_PATH)[1] == THIRD_REVISION


class TestTrustedConfiguration:
    def test_configuration_on_a_publication_branch_is_ignored(self, workspace: Workspace, plan: Path) -> None:
        untrusted_branch = "knowledge/CONFIG-1/000000000000"
        workspace.git(workspace.knowledge_remote, "branch", untrusted_branch, REF_BRANCH)
        workspace.configure(workspace.knowledge_remote, untrusted_branch, publish=DIRECT_COMMIT)
        ref_commit = workspace.refs(workspace.knowledge_remote)[MAIN]

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.refs(workspace.knowledge_remote)[MAIN]) == (PENDING, ref_commit)

    def test_uncommitted_configuration_is_ignored(self, same_repository: Workspace, plan: Path) -> None:
        workspace = same_repository
        (workspace.coding / CONFIGURATION_FILE).write_text(changed_configuration(publish=DIRECT_COMMIT))
        ref_commit = workspace.refs(workspace.coding_remote)[MAIN]

        result = workspace.publish(PLAN_FILE, APPROVED_PLAN, SOURCE)

        assert (result["Publication"], workspace.refs(workspace.coding_remote)[MAIN]) == (PENDING, ref_commit)
