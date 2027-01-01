"""Verify decisions against the knowledge repository's previously reviewed approvals."""

from __future__ import annotations

import re

from takdiff import approvedtext, config, document, yamlio
from takdiff.collection import Collection
from takdiff.errors import ApprovalMismatchError
from takdiff.git import Git

FILE = f"{config.KNOWLEDGE_DIRECTORY}/approvals.yaml"


def _records(git: Git, revision: str) -> dict[str, dict[str, str]]:
    text = git.show(revision, FILE)
    if text is None:
        return {}
    try:
        records = yamlio.load(text)
    except yamlio.YAMLError as error:
        raise ApprovalMismatchError(f"Invalid YAML in {FILE}") from error
    if not isinstance(records, dict):
        raise ApprovalMismatchError(f"Expected a mapping of sources to approvals in {FILE}")
    for source, record in records.items():
        if not isinstance(source, str) or not source.strip():
            raise ApprovalMismatchError(f"Expected a nonempty source in {FILE}")
        if not isinstance(record, dict) or set(record) not in ({"constraints_hash"}, {"decision_hash"}):
            raise ApprovalMismatchError(f"Expected one constraints_hash or decision_hash for {source} in {FILE}")
        digest = next(iter(record.values()))
        if not isinstance(digest, str) or not re.fullmatch(document.HASH_PATTERN, digest):
            raise ApprovalMismatchError(f"Invalid SHA-256 for {source} in {FILE}")
    return records


def verify(git: Git, base: str, source: str, body: str) -> None:
    """Only the trusted base can choose which text the reviewer approved."""
    _verify(_records(git, base), source, body)


def _verify(records: dict[str, dict[str, str]], source: str, body: str) -> None:
    record = records.get(source) if isinstance(source, str) else None
    if record is None:
        raise ApprovalMismatchError(f"No approval for {source} in {FILE} on the default branch")
    if "constraints_hash" in record:
        if document.approved_hash(approvedtext.constraints(body)) != record["constraints_hash"]:
            raise ApprovalMismatchError("Constraints differ from the approved plan")
    elif document.approved_hash(body) != record["decision_hash"]:
        raise ApprovalMismatchError("Decision differs from the approved standalone text")


def _collection(git: Git, revision: str, fallback: config.Config | None = None) -> Collection:
    text = git.show(revision, config.CONFIGURATION_FILE)
    if text is None and fallback is not None:
        return Collection(git, revision, fallback)
    rules = config.parse(
        text or "",
        lambda path: git.succeeds("cat-file", "-e", f"{revision}:{path}"),
    )
    return Collection(git, revision, rules)


def check_changes(git: Git, base: str, head: str) -> None:
    """Check new or rewritten decisions, including those submitted without the CLI."""
    proposed = _collection(git, head)
    previous = _collection(git, base, proposed.config)
    records = None
    changes = git.raw("diff", "--no-renames", "--diff-filter=d", "--name-only", "-z", base, head, "--").split("\0")
    if FILE in changes:
        _records(git, head)
    # A directory change can turn an existing file into a decision without changing its contents.
    if previous.config.documents.get("decision") != proposed.config.documents.get("decision"):
        changes = git.raw("ls-tree", "-rz", "--name-only", head).split("\0")
    for path in changes:
        if proposed.config.type_of(path) != "decision" or not path.endswith(config.DOCUMENT_SUFFIX):
            continue
        new = proposed.read(path)
        if new is None:
            raise ApprovalMismatchError(f"Cannot read {path}")
        old = previous.read(path) if previous.config.type_of(path) == "decision" else None
        # Superseding a decision updates its lifecycle without reapproving its original text.
        if (
            old
            and old.body == new.body
            and old.meta.get("source") == new.meta.get("source")
            and old.approved_hash == new.approved_hash
        ):
            continue
        if new.approved_hash != document.approved_hash(new.body):
            raise ApprovalMismatchError(f"Missing or incorrect approved_hash in {path}")
        source = new.meta.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ApprovalMismatchError(f"Missing decision source in {path}")
        # A change cannot waive its own review by editing the proposed configuration.
        if not previous.config.publish.require_independent_approval:
            continue
        if records is None:
            records = _records(git, base)
        _verify(records, source, new.body)
