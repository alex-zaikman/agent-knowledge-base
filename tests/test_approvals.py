"""Decision hashes are mandatory. The trusted base can also require independent review."""

import pytest
import yaml

from tests.decisions import APPROVED_DECISION, SOURCE
from tests.kit import Workspace, approved_hash, changed_configuration

FILE = ".knowledge/approvals.yaml"
RULES = APPROVED_DECISION.split("## Constraints\n")[1].split("\n## Consequences")[0]
PLAN = {"constraints_hash": approved_hash(RULES)}
STANDALONE = {"decision_hash": approved_hash(APPROVED_DECISION)}
CHANGED = APPROVED_DECISION.replace("never cached", "always cached")


def test_publish_without_a_reviewer_record_still_requires_the_confirmed_text(workspace: Workspace) -> None:
    file = workspace.root / "decision.md"
    file.write_text(APPROVED_DECISION)
    before = workspace.remote_state()

    assert workspace.publish(file, APPROVED_DECISION, " ")["Publication"] == "not published"
    assert workspace.publish(file, CHANGED, SOURCE)["Publication"] == "not published"
    assert workspace.remote_state() == before
    assert workspace.publish(file, APPROVED_DECISION, SOURCE)["Publication"] == "pending review"


@pytest.mark.parametrize("text, allowed", [(APPROVED_DECISION, True), (CHANGED, False)])
def test_default_verification_checks_the_body_without_a_reviewer_record(
    workspace: Workspace, text: str, allowed: bool
) -> None:
    remote = workspace.knowledge_remote
    base = workspace.configure(remote)
    body = f"---\nsource: {SOURCE}\napproved_hash: {approved_hash(APPROVED_DECISION)}\n---\n{text}"
    workspace.commit(remote, {"decisions/new.md": body}, "Add a decision")

    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == (0 if allowed else 1), result.stderr


@pytest.mark.parametrize("record", [None, {}, STANDALONE, PLAN, PLAN | STANDALONE])
def test_a_fresh_text_hash_cannot_approve_an_edited_decision(workspace: Workspace, record: dict | None) -> None:
    workspace.configure(workspace.knowledge_remote, publish={"require_independent_approval": True})
    if record is not None:
        workspace.commit(workspace.knowledge_remote, {FILE: yaml.safe_dump({SOURCE: record})}, "Independent review")
    before = workspace.remote_state()
    file = workspace.root / "ordinary.md"
    file.write_text(CHANGED)

    result = workspace.publish(file, CHANGED, SOURCE)

    assert result["Publication"] == "not published"
    assert workspace.remote_state() == before


@pytest.mark.parametrize("record", [PLAN, STANDALONE])
def test_opted_in_publication_accepts_the_reviewed_decision(workspace: Workspace, record: dict) -> None:
    workspace.configure(workspace.knowledge_remote, publish={"require_independent_approval": True})
    workspace.commit(workspace.knowledge_remote, {FILE: yaml.safe_dump({SOURCE: record})}, "Independent review")
    file = workspace.root / "decision.md"
    file.write_text(APPROVED_DECISION)

    assert workspace.publish(file, APPROVED_DECISION, SOURCE)["Publication"] == "pending review"


@pytest.mark.parametrize("flag", ["--standalone", "--constraints-hash"])
def test_the_caller_cannot_choose_the_approval(workspace: Workspace, flag: str) -> None:
    workspace.commit(workspace.knowledge_remote, {FILE: yaml.safe_dump({SOURCE: PLAN})}, "Independent review")
    before = workspace.remote_state()
    file = workspace.root / "ordinary.md"
    file.write_text(CHANGED)
    result = workspace.run(
        "publish",
        str(file),
        "--type",
        "decision",
        "--source",
        SOURCE,
        "--approved-hash",
        approved_hash(CHANGED),
        f"{flag}=x" if flag.endswith("hash") else flag,
    )

    assert result.returncode == 2
    assert workspace.remote_state() == before


@pytest.mark.parametrize(
    "record, body, allowed",
    [
        (PLAN, APPROVED_DECISION + "\nExtra context.\n", True),
        (STANDALONE, APPROVED_DECISION, True),
        (STANDALONE, APPROVED_DECISION + "\nExtra context.\n", False),
        (PLAN, CHANGED, False),
        (None, APPROVED_DECISION, False),
    ],
)
def test_direct_git_changes_use_only_base_approvals(
    workspace: Workspace, record: dict | None, body: str, allowed: bool
) -> None:
    remote = workspace.knowledge_remote
    workspace.configure(remote, publish={"require_independent_approval": True})
    base = workspace.commit(remote, {FILE: yaml.safe_dump({SOURCE: record})}, "Reviewed base")
    # The proposed commit supplies its own matching record. It must have no authority.
    files = {
        ".knowledge/config.yaml": changed_configuration(publish={"require_independent_approval": False}),
        FILE: yaml.safe_dump({SOURCE: {"decision_hash": approved_hash(body)}}),
        "decisions/new.md": f"---\nsource: {SOURCE}\napproved_hash: {approved_hash(body)}\n---\n{body}",
    }
    workspace.commit(remote, files, "Proposed change")
    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == (0 if allowed else 1), result.stderr


def test_a_caller_selected_branch_cannot_supply_approval(workspace: Workspace) -> None:
    workspace.git(workspace.knowledge_remote, "branch", "unchecked", "main")
    workspace.commit(
        workspace.knowledge_remote, {FILE: yaml.safe_dump({SOURCE: STANDALONE})}, "Unreviewed", "unchecked"
    )
    file = workspace.root / "decision.md"
    file.write_text(APPROVED_DECISION)
    before = workspace.remote_state()
    result = workspace.with_env(TAKDIFF_REF="unchecked").publish(file, APPROVED_DECISION, SOURCE)
    assert "default branch" in result["Reason"]
    assert workspace.remote_state() == before


def test_reclassifying_a_file_as_a_decision_requires_approval(workspace: Workspace) -> None:
    remote = workspace.knowledge_remote
    base = workspace.commit(remote, {"notes/source.md": APPROVED_DECISION}, "Ordinary note")
    changed = changed_configuration(documents={"decision": {"directory": "notes"}})
    workspace.commit(remote, {".knowledge/config.yaml": changed}, "Move decisions")
    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == 1
    assert "approved_hash" in result.stderr


def test_a_changed_approval_stops_a_direct_commit_retry(workspace: Workspace) -> None:
    workspace.configure(
        workspace.knowledge_remote, publish={"strategy": "direct_commit", "require_independent_approval": True}
    )
    workspace.approve(SOURCE, APPROVED_DECISION)
    revoked = workspace.commit_on_first_push({FILE: "{}\n"})
    file = workspace.root / "ordinary.md"
    file.write_text(APPROVED_DECISION)
    result = workspace.publish(file, APPROVED_DECISION, SOURCE)
    assert result["Publication"] == "not published"
    assert workspace.refs(workspace.knowledge_remote) == {"refs/heads/main": revoked}


def test_verification_can_start_on_the_setup_pr(workspace: Workspace) -> None:
    remote = workspace.knowledge_remote
    path = ".knowledge/config.yaml"
    base = workspace.commit(remote, {path: None}, "Before setup")
    rules = changed_configuration(publish={"require_independent_approval": True})
    workspace.commit(remote, {path: rules, FILE: "{}"}, "Install configuration")
    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == 0, result.stderr

    body = f"---\nsource: {SOURCE}\napproved_hash: {approved_hash(CHANGED)}\n---\n{CHANGED}"
    workspace.commit(remote, {"decisions/new.md": body}, "Add an unapproved decision")
    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == 1
    assert FILE in result.stderr


@pytest.mark.parametrize(
    "record", [{"decision_hash": "typo"}, PLAN | STANDALONE, {"constraint_hash": approved_hash(RULES)}]
)
def test_a_review_only_pr_reports_invalid_approvals(workspace: Workspace, record: dict) -> None:
    remote = workspace.knowledge_remote
    base = workspace.commit(remote, {FILE: "{}"}, "Start review")
    workspace.commit(remote, {FILE: yaml.safe_dump({SOURCE: record})}, "Record approval")
    result = workspace.run("-C", str(remote), "verify-approvals", "--base", base)
    assert result.returncode == 1
    assert FILE in result.stderr
