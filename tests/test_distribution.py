"""A machine with no index starts from the one CI published, and a published index it cannot trust costs only time."""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import lancedb
import pytest

from agent_knowledge_base import pullrequests
from agent_knowledge_base.pullrequests import HostError
from tests.decisions import APPROVED_DECISION, SOURCE
from tests.kit import (
    FAKE_GH,
    INDEX_ARTIFACT,
    INDEX_MANIFEST,
    KNOWLEDGE_REPOSITORY,
    PACKAGE,
    REF_BRANCH,
    Workspace,
    answer,
    approved_hash,
    changed_configuration,
    create_remote,
    published_frontmatter,
    sample_document,
)
from tests.paths import SAMPLE_COLLECTION

NATS = sample_document("Agent transport over NATS")
SESSION = sample_document("Session timeout of thirty minutes")
WEBHOOKS = sample_document("Webhook signature verification")
UPLOADS = sample_document("Idempotent retries for file uploads")
BUDGET = sample_document("Retry budget for tool calls")
QUERY = ("--term", "transport", "--all-projects")
TABLE = "chunks.lance"
LOCK = "lock"
OTHER_REPOSITORY = "acme/handbook"
HANDBOOK_PAGE = "decisions/DECISION-20260101-abc123.md"
IDENTITY_FIELDS = (
    "format",
    "engine",
    "embedding",
    "model",
    "model_revision",
    "dimensions",
    "chunk_characters",
    "documents",
    "default_status",
    "statuses",
)
NO_PUBLISHED_INDEX = "No index is published for this repository yet."
# Long enough for a search to reach the lock, short enough to wait on in a test.
HELD_SECONDS = 3
INCREMENTAL_RUNS = 10
SEARCHES_MEANWHILE = 3
# A table rebuilt ten times may keep a little bookkeeping a fresh one lacks; a kept version would double it.
SIZE_BOUND = 1.5
PENDING_ID = f"DECISION-20261201-{approved_hash(APPROVED_DECISION)[:6]}"
LANDED_DECISION = APPROVED_DECISION.replace("manifest", "ledger")
LANDED_ID = f"DECISION-20261202-{approved_hash(LANDED_DECISION)[:6]}"


def started_from(artifact: dict[str, Any], commit: str) -> str:
    return f"Started from the index published {artifact['created_at']}, built at commit {commit}."


def head(workspace: Workspace) -> str:
    return workspace.git(workspace.knowledge_remote, "rev-parse", REF_BRANCH)


def without_gh(workspace: Workspace) -> Workspace:
    """Return the workspace as a machine with Git and no `gh` sees it, so the host's own `gh` is never reached."""
    tools = workspace.root / "git-only"
    tools.mkdir(exist_ok=True)
    git = tools / "git"
    git.write_text(f'#!/bin/sh\nexec "{shutil.which("git")}" "$@"\n')
    git.chmod(0o755)
    return workspace.with_env(PATH=str(tools))


def built_from_empty(workspace: Workspace, *query: str) -> dict[str, Any]:
    """Return what a machine that cannot reach a published index answers."""
    return answer(without_gh(workspace.machine("from-empty")).search(*query))


def files(directory: Path) -> dict[str, bytes]:
    return {str(file.relative_to(directory)): file.read_bytes() for file in directory.rglob("*") if file.is_file()}


def size(directory: Path) -> int:
    return sum(len(content) for content in files(directory).values())


def edited(document: Any, line: str) -> str:
    return (SAMPLE_COLLECTION / document.path).read_text() + f"\n{line}\n"


def start(workspace: Workspace, *arguments: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", PACKAGE, *arguments],
        cwd=workspace.coding,
        env=workspace.env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


@contextmanager
def held_lock(directory: Path) -> Iterator[Path]:
    """Hold an index directory's lock, as a process refreshing that index does."""
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / LOCK
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield lock


class TestStartingFromThePublishedIndex:
    def test_a_first_search_embeds_only_what_changed_since_the_published_index(self, workspace: Workspace) -> None:
        commit = head(workspace)
        artifact = workspace.publish_index()
        renamed = SESSION.path.replace("DECISION-", "DECISION-renamed-")
        workspace.commit(
            workspace.knowledge_remote,
            {
                NATS.path: edited(NATS, "Brokers run in three zones."),
                WEBHOOKS.path: edited(WEBHOOKS, "Signatures use SHA-256."),
                BUDGET.path: edited(BUDGET, "The budget resets hourly."),
                SESSION.path: None,
                renamed: (SAMPLE_COLLECTION / SESSION.path).read_text(),
                UPLOADS.path: None,
            },
            "Edit three decisions, rename one, delete one",
        )

        result = workspace.search(*QUERY)
        told = workspace.machine("agent").run("search", *QUERY).stdout
        listed = {found["path"] for found in workspace.run_json("list", "--historical", "--all-projects")["documents"]}

        report = result["index"]
        assert (report["rebuilt"], report["embedded"], report["removed"]) == (None, 4, 5)
        assert report["published_index"] == started_from(artifact, commit)
        assert (
            f"Search index updated first: 4 documents embedded, 5 documents removed. {report['published_index']}"
            in told
        )
        assert answer(result) == built_from_empty(workspace, *QUERY)
        assert renamed in listed and SESSION.path not in listed and UPLOADS.path not in listed

    def test_a_machine_that_has_an_index_does_not_look_for_a_published_one(self, workspace: Workspace) -> None:
        workspace.publish_index()
        workspace.search(*QUERY)

        assert workspace.search(*QUERY)["index"]["published_index"] is None

    def test_two_searches_that_start_together_install_once_and_answer_alike(self, workspace: Workspace) -> None:
        workspace.publish_index()

        both = [start(workspace, "search", *QUERY, "--json") for _ in range(2)]
        results = [json.loads(process.communicate()[0]) for process in both]

        installs = [result for result in results if (result["index"]["published_index"] or "").startswith("Started")]
        assert len(installs) == 1
        assert answer(results[0]) == answer(results[1]) == built_from_empty(workspace, *QUERY)

    def test_an_index_published_by_an_older_toolkit_release_is_used(self, workspace: Workspace) -> None:
        artifact = workspace.publish_index(edit=lambda manifest: manifest["identity"].update(toolkit="0.2.0"))

        report = workspace.search(*QUERY)["index"]

        assert (report["embedded"], report["published_index"]) == (
            0,
            started_from(artifact, head(workspace)),
        )

    def test_each_repository_starts_from_its_own_index_and_returns_only_its_own_documents(
        self, workspace: Workspace, tmp_path: Path
    ) -> None:
        handbook = tmp_path / "handbook"
        shutil.copytree(SAMPLE_COLLECTION / ".knowledge", handbook / ".knowledge")
        (handbook / HANDBOOK_PAGE).parent.mkdir()
        (handbook / HANDBOOK_PAGE).write_text(
            "---\ntitle: Transport handbook\n---\n# Transport handbook\n\nUse rail.\n"
        )
        create_remote(workspace, workspace.peer.remotes_root / f"{OTHER_REPOSITORY}.git", handbook)
        other = workspace.with_env(AKB_REPOSITORY=OTHER_REPOSITORY)
        ci = other.machine("ci-handbook")
        workspace.peer.add_artifact(OTHER_REPOSITORY, INDEX_ARTIFACT, ci.index_archive("handbook"))
        workspace.publish_index()

        mine, theirs = workspace.search(*QUERY), other.search(*QUERY)

        assert {found["path"] for found in theirs["documents"]} == {HANDBOOK_PAGE}
        assert HANDBOOK_PAGE not in {found["path"] for found in mine["documents"]}
        assert all(result["index"]["published_index"].startswith("Started") for result in (mine, theirs))
        assert workspace.index_directory() != workspace.index_directory(OTHER_REPOSITORY)


class TestNothingToStartFrom:
    def test_without_a_published_index_the_search_builds_and_says_so(self, workspace: Workspace) -> None:
        result = workspace.search(*QUERY)

        assert result["index"]["published_index"] == NO_PUBLISHED_INDEX
        assert answer(result) == built_from_empty(workspace, *QUERY)

    def test_without_gh_the_search_builds_and_says_so(self, workspace: Workspace) -> None:
        workspace.publish_index()

        result = without_gh(workspace).search(*QUERY)

        assert result["index"]["rebuilt"] == "no index yet"
        assert result["index"]["published_index"] == (
            "The published index was not used: `gh` is not installed or cannot be run."
        )
        assert result["documents"]

    def test_without_a_gh_login_the_search_builds_and_says_so_in_one_line(self, workspace: Workspace) -> None:
        workspace.publish_index()
        workspace.peer.sign_out()

        report = workspace.search(*QUERY)["index"]

        assert report["rebuilt"] == "no index yet"
        assert report["published_index"].startswith("The published index was not used: ")
        assert "\n" not in report["published_index"]

    def test_a_host_that_never_answers_is_given_up_on(
        self, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workspace.peer.stall()
        for name in ("PATH", "FAKE_GH_STATE", "FAKE_GH_REMOTES"):
            monkeypatch.setenv(name, workspace.env[name])

        with pytest.raises(HostError, match="gave no answer within 0.5 seconds"):
            pullrequests.gh("api", "user", timeout=0.5)

    @pytest.mark.parametrize("field", IDENTITY_FIELDS)
    def test_an_index_built_with_another_setup_is_not_used_and_the_search_names_the_difference(
        self, workspace: Workspace, field: str
    ) -> None:
        workspace.publish_index(edit=lambda manifest: manifest["identity"].update({field: "another"}))

        result = workspace.search(*QUERY)

        assert result["index"]["rebuilt"] == "no index yet"
        assert result["index"]["published_index"] == (
            f"The published index was not used: it was built with another {field}."
        )
        assert result["documents"]

    def test_a_published_archive_that_is_not_an_index_is_not_used(self, workspace: Workspace) -> None:
        damaged = workspace.root / "scratch" / "damaged.zip"
        damaged.write_text("not a zip archive")
        workspace.peer.add_artifact(KNOWLEDGE_REPOSITORY, INDEX_ARTIFACT, damaged)

        result = workspace.search(*QUERY)

        assert result["index"]["published_index"] == "The published index was not used: File is not a zip file."
        assert result["documents"]


class TestTrust:
    @pytest.fixture
    def artifacts(self, workspace: Workspace) -> dict[str, dict[str, Any]]:
        """Three indexes of the default branch, then newer ones no reader may use, which are not archives at all."""
        unusable = workspace.root / "scratch" / "unusable.zip"
        unusable.write_text("never downloaded")
        newest = workspace.publish_index()
        name = newest["name"]
        peer = workspace.peer
        older = [peer.add_artifact(KNOWLEDGE_REPOSITORY, name, unusable) for _ in range(2)]
        # The peer dates artifacts in the order they arrive, so the real index is uploaded again as the third.
        third = peer.add_artifact(KNOWLEDGE_REPOSITORY, name, Path(newest["archive"]))
        peer.delete_artifact(KNOWLEDGE_REPOSITORY, str(newest["id"]))
        added = {
            "oldest": older[0],
            "previous": older[1],
            "newest": third,
            "other branch": peer.add_artifact(KNOWLEDGE_REPOSITORY, name, unusable, branch="experiment"),
            "fork": peer.add_artifact(KNOWLEDGE_REPOSITORY, name, unusable, from_fork=True),
            "expired": peer.add_artifact(KNOWLEDGE_REPOSITORY, name, unusable, expired=True),
            "other name": peer.add_artifact(KNOWLEDGE_REPOSITORY, "coverage", unusable),
        }
        return {label: peer.artifact(KNOWLEDGE_REPOSITORY, str(number)) for label, number in added.items()}

    def test_only_the_newest_index_of_the_default_branch_is_used(
        self, workspace: Workspace, artifacts: dict[str, dict[str, Any]]
    ) -> None:
        report = workspace.search(*QUERY)["index"]

        assert report["published_index"] == started_from(artifacts["newest"], head(workspace))

    def test_prune_deletes_all_but_the_two_newest_indexes_of_the_default_branch(
        self, workspace: Workspace, artifacts: dict[str, dict[str, Any]]
    ) -> None:
        done = workspace.run("prune", KNOWLEDGE_REPOSITORY)

        left = {artifact["id"] for artifact in workspace.peer.artifacts(KNOWLEDGE_REPOSITORY)}
        assert (done.returncode, done.stdout.strip()) == (
            0,
            f"Deleted 1 older published index of {KNOWLEDGE_REPOSITORY}.",
        )
        assert left == {artifact["id"] for label, artifact in artifacts.items() if label != "oldest"}

    def test_prune_that_cannot_reach_github_fails_and_says_why(self, workspace: Workspace) -> None:
        workspace.peer.sign_out()

        done = workspace.run("prune", KNOWLEDGE_REPOSITORY)

        assert done.returncode == 1
        assert f"Could not prune the published indexes of {KNOWLEDGE_REPOSITORY}" in done.stderr


class TestInstall:
    @pytest.mark.skipif(os.geteuid() == 0, reason="root deletes from a read-only directory")
    def test_an_install_interrupted_part_way_leaves_an_index_the_next_search_rebuilds(
        self, workspace: Workspace
    ) -> None:
        workspace.search(*QUERY)
        workspace.commit(
            workspace.knowledge_remote,
            {".knowledge/config.yaml": changed_configuration(lifecycle={"default_status": "draft"})},
            "Default to draft",
        )
        workspace.publish_index()
        directory = workspace.index_directory()
        # The old table cannot be fully removed, so the install fails between dropping the manifest and the swap.
        stuck = next(path for path in (directory / TABLE).iterdir() if path.is_dir())
        stuck.chmod(0o500)
        try:
            interrupted = workspace.run("search", *QUERY)
        finally:
            stuck.chmod(0o700)
        left = sorted(path.name for path in directory.iterdir())

        result = workspace.search(*QUERY)

        assert (interrupted.returncode != 0, left) == (True, [TABLE, LOCK])
        assert result["index"]["rebuilt"] is None and result["index"]["published_index"].startswith("Started")
        assert answer(result) == built_from_empty(workspace, *QUERY)

    def test_an_index_without_its_manifest_is_rebuilt_whatever_its_table_holds(self, workspace: Workspace) -> None:
        workspace.search(*QUERY)
        directory = workspace.index_directory()
        (directory / INDEX_MANIFEST).unlink()
        shutil.rmtree(next(path for path in (directory / TABLE).iterdir() if path.is_dir()))

        result = without_gh(workspace).search(*QUERY)

        assert result["index"]["rebuilt"] == "no index yet"
        assert answer(result) == built_from_empty(workspace, *QUERY)

    def test_an_install_waits_for_the_index_lock_and_leaves_the_lock_file_in_place(self, workspace: Workspace) -> None:
        workspace.publish_index()
        directory = workspace.index_directory()

        with held_lock(directory) as lock:
            inode = lock.stat().st_ino
            search = start(workspace, "search", *QUERY, "--json")
            with pytest.raises(subprocess.TimeoutExpired):
                search.wait(timeout=HELD_SECONDS)
            while_held = sorted(path.name for path in directory.iterdir())
        output, errors = search.communicate()

        assert while_held == [LOCK]
        assert search.returncode == 0, errors
        assert json.loads(output)["index"]["published_index"].startswith("Started")
        assert (directory / LOCK).stat().st_ino == inode


class TestBuildFrom:
    def test_an_archive_of_an_index_directory_is_installed_like_a_downloaded_one(self, workspace: Workspace) -> None:
        archive = workspace.machine("other-ci").index_archive("handed-over")

        report = workspace.run_json("build", "--from", str(archive))

        assert (report["rebuilt"], report["embedded"]) == (None, 0)
        assert report["published_index"] == f"Started from {archive.name}, built at commit {head(workspace)}."

    def test_the_same_repository_in_other_letter_case_is_accepted(self, workspace: Workspace) -> None:
        archive = workspace.machine("other-ci").index_archive(
            "cased",
            lambda manifest: manifest.update(repository=KNOWLEDGE_REPOSITORY.title()),
        )

        assert workspace.run_json("build", "--from", str(archive))["published_index"].startswith("Started")

    def test_an_archive_of_another_repository_is_refused_and_the_installed_index_is_untouched(
        self, workspace: Workspace
    ) -> None:
        archive = workspace.machine("other-ci").index_archive(
            "foreign", lambda manifest: manifest.update(repository=OTHER_REPOSITORY)
        )
        workspace.run_json("build")
        before = files(workspace.index_directory())

        refused = workspace.run("build", "--from", str(archive))

        assert refused.returncode == 1
        assert f"it indexes {OTHER_REPOSITORY}, not {KNOWLEDGE_REPOSITORY}" in refused.stderr
        assert files(workspace.index_directory()) == before

    def test_a_file_that_is_not_an_archive_is_refused(self, workspace: Workspace) -> None:
        refused = workspace.run("build", "--from", str(FAKE_GH))

        assert refused.returncode == 1 and "cannot be used: File is not a zip file" in refused.stderr


class TestSize:
    def test_an_index_rebuilt_many_times_stays_the_size_of_one_built_from_empty(self, workspace: Workspace) -> None:
        workspace.run_json("build")
        for run in range(INCREMENTAL_RUNS):
            workspace.commit(workspace.knowledge_remote, {NATS.path: edited(NATS, f"Revision {run}.")}, f"Run {run}")
            assert workspace.run_json("build")["embedded"] == 1
        fresh = without_gh(workspace.machine("fresh"))
        fresh.run_json("build")

        assert size(workspace.index_directory()) < SIZE_BOUND * size(fresh.index_directory())

    def test_a_search_keeps_the_table_version_a_slower_reader_still_has_open(self, workspace: Workspace) -> None:
        workspace.search(*QUERY)
        reader = lancedb.connect(workspace.index_directory()).open_table(TABLE.removesuffix(".lance"))
        for run in range(SEARCHES_MEANWHILE):
            workspace.commit(workspace.knowledge_remote, {NATS.path: edited(NATS, f"Revision {run}.")}, f"Run {run}")
            workspace.search(*QUERY)

        assert reader.search("transport", query_type="fts").limit(1).to_list()


class TestBuildInCI:
    def test_a_checkout_of_the_knowledge_repository_builds_its_own_index_without_a_project(
        self, workspace: Workspace, tmp_path: Path
    ) -> None:
        open_branch = workspace.publication_branch(
            f"decisions/{PENDING_ID}.md",
            published_frontmatter(PENDING_ID, APPROVED_DECISION, SOURCE),
            APPROVED_DECISION,
        )
        landed_branch = workspace.publication_branch(
            f"decisions/{LANDED_ID}.md", published_frontmatter(LANDED_ID, LANDED_DECISION, SOURCE), LANDED_DECISION
        )
        pull = workspace.peer.open_pull(KNOWLEDGE_REPOSITORY, landed_branch, REF_BRANCH, "knowledge: landed", "Lands.")
        workspace.merge(KNOWLEDGE_REPOSITORY, pull["number"])
        checkout = tmp_path / "checkout"
        workspace.git(tmp_path, "clone", "--quiet", f"https://github.com/{KNOWLEDGE_REPOSITORY}.git", str(checkout))
        runner = workspace.machine("runner")

        report = runner.with_env(AKB_REPOSITORY=".").run_json("-C", str(checkout), "build")
        # A consumer on the same machine reads the index the checkout built.
        indexed = runner.run_json("list", "--all-projects")

        assert (report["directory"], report["artifact_name"]) == (str(runner.index_directory()), INDEX_ARTIFACT)
        assert indexed["index"]["embedded"] == 0
        assert {found["branch"] for found in indexed["documents"]} == {None, open_branch}
