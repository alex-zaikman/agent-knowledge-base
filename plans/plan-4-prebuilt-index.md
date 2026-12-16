# Plan: #4 — Milestone 4: CI builds and publishes the LanceDB index

Cross-plan decisions are in [README.md](README.md). Read it first. This plan describes `main` at e174946, after #3 landed in pull request 11. It replaces the earlier plan for this issue; section 11 lists every departure from it.

## 1. Problem

**Intended outcome.** A machine that has never searched a knowledge repository starts from an index that CI built, instead of embedding the whole collection on its first search. CI builds the index on every push to the default branch, keeps it out of Git, and publishes it in the knowledge repository's own Actions artifacts. Nobody runs an extra command to get it.

**Why it is needed now.** #3 made every search reconcile a local LanceDB index with the fetched commit. The first search on a machine therefore embeds every document: 48 s for 1,000 documents of about seven chunks each on an Apple M5 (measured 2026-12-16 with `build`; 13 MB index; a rerun with no change took 1.3 s). A developer pays that once per machine. An ephemeral agent runner, which starts with an empty cache every session, pays it every session, and a two-core hosted runner pays more.

**Level.** New work on a sound design. #3's build is a reconciliation keyed by `(branch, path, blob)`: any starting index converges on the fetched commit, and a stale, old, or half-written one costs time, never correctness. So a downloaded index needs no freshness logic, no stale-result state, and no fallback. It is only a better starting point than empty. Three rules carry the design:

1. **Empty is the only case that changes.** Whenever a refresh would build from empty (no index, or one whose identity differs), it first tries to install the newest published index. Everything after that is #3's reconciliation, unchanged. One rule serves the developer's first search, the ephemeral runner, and the CI run itself.
2. **The manifest is the only compatibility authority.** `build._identity` already decides whether a local index can be reconciled. Installing uses the same identity to accept or refuse a published index, plus one new field, the source repository.
3. **CI builds the head, one run at a time.** The build fetches the default branch's head when it runs, not the commit that triggered the run, under a concurrency group. A later run always builds a commit at least as new as an earlier one, so the newest artifact by creation time is the newest content.

**Owning layer.** The package owns building, installing, and the trusted-artifact rule (`index/build.py`, a new `index/distribution.py`). The reusable workflow owns only orchestration: checkout, install, serialize, upload, prune. Consumers: `search`, `list`, `build`, and the MCP `search` tool, which all reach the index through one refresh call.

## 2. Goals and non-goals

**Goals**

- A refresh that would build from empty starts from the newest trusted, compatible published index when one exists.
- `agent-knowledge-base build` warms a machine completely: the index, from the published one when possible, and the embedding model. `build --from FILE` starts from an archive, for customer-managed CI.
- A reusable workflow `.github/workflows/knowledge-index.yml`, called from a knowledge repository's `.github/workflows/knowledge.yml`, which `init` creates.
- Incremental CI builds: each run starts from the previous artifact, by rule 1.
- Pruning that keeps the two newest trusted artifacts, and an index whose size does not grow with every run.
- An index usable across toolkit releases that do not change what the rows hold.
- The 1,000-document measurements on a hosted Linux runner, cold start included, and a recorded retention decision.

**Non-goals**

- A separate `pull` command. Rule 1 makes it redundant (section 5).
- Changes to chunking, the model, ranking, or the row schema (#3).
- An S3 or R2 mirror, other Git hosts' artifact stores, and GitHub Enterprise Server (`job.workflow_sha` is not available there).
- Work to shorten `import lancedb`. About 0.85 s of a fresh process is inside LanceDB's own imports (`python -X importtime`, 2026-12-16: `lancedb.db` 0.64 s, of which its namespace client 0.35 s). A long-running MCP server pays it once. The 2 s target is measured here, not engineered (4.8).
- A scheduled rebuild. A customer may add `schedule` to their own caller.
- The PyPI release (#7). The caller template names a tag that #7's release creates.

## 3. Scenarios

**CI build**

- **S1 Incremental.** Given a published index, when a push changes three documents, then the run starts from that index, embeds only the three, and uploads an artifact whose manifest names the head commit. The job summary shows the starting artifact and 3 embedded.
- **S2 Delete and rename.** Given an indexed document, when a push deletes or renames it, then a machine that starts from the new artifact no longer finds it under the old path, and finds a renamed one under the new path.
- **S3 First run or expired artifact.** Given no trusted artifact, when the workflow runs, then it builds from empty, publishes, and the summary says none was published.
- **S4 Identity change.** Given an artifact built with another index format, engine or embedding-runtime version, model, `documents` mapping, `default_status`, or `statuses`, when the workflow runs, then it builds from empty and the summary names the fields that differ.
- **S5 Invalid input.** Given a document with an invalid `status`, the run succeeds without it and the summary lists it. Given an invalid `.knowledge/config.yaml`, the run fails, uploads nothing, and the previous artifact stays the newest.
- **S6 Ordering.** Given pushes A then B, when A's run starts after B's, or A's run is re-run later, then that run builds and publishes the head at its start. No artifact of older content is created after one of newer content.

**Developer and runner**

- **S7 First search.** Given a published index and an empty cache, when a developer or an agent searches in a connected repository, then the command installs the published index, embeds only the documents changed since its commit, and says in its notice which index it started from.
- **S8 Warm-up.** Given an empty cache, when a provisioning step runs `agent-knowledge-base build`, then the index and the model are both in place, and the next search downloads and embeds nothing.
- **S9 Wrong repository.** Given an archive whose manifest names another repository, when it is passed to `build --from`, then the command fails naming both repositories and the installed index is unchanged.
- **S10 Incompatible published index.** Given a newest artifact whose identity differs from the reader's, when a search starts from empty, then the artifact is not installed, the notice names the differing fields, and the search builds locally and answers correctly.
- **S11 Nothing to start from.** Given no trusted artifact, no `gh`, no `gh` login, or a `gh` call that fails or times out, when a search starts from empty, then it builds locally, answers correctly, and its notice gives the reason in one line.
- **S12 Untrusted artifact.** Given an artifact of the index's name uploaded by a run on another branch or from a fork, when a machine starts from empty or the prune step runs, then it is neither installed nor counted, and the newest default-branch artifact is used.
- **S13 Interrupted install.** Given an install killed part-way, when the developer searches, then the search starts over and returns correct results.
- **S14 Concurrent search.** Given a search refreshing the index, when another process installs, then it waits for the refresh. A query already running at the moment of the swap may fail with an error; the next search succeeds. A long-running MCP server needs no restart, because every search reopens the table.
- **S15 Toolkit upgrade.** Given a reader on a newer toolkit release than the workflow pins, when neither release changed the index format, the engine or embedding-runtime version, or the model, then the published index is still installed.

**Distribution and isolation**

- **S16 Pruning.** Given three or more trusted artifacts, when a build succeeds, then only the two newest remain.
- **S17 Bounded size.** Given ten incremental CI runs, however close together, then the artifact is within a few percent of one built from empty on the same commit.
- **S18 Customer-managed CI.** Given an archive of the index directory produced by `build` on another CI system, when a consumer runs `build --from FILE`, then it is checked and installed exactly as a downloaded one.
- **S19 Isolation.** Given two knowledge repositories on one toolkit release, then each has its own artifact and local index, and a search of one never returns the other's documents.
- **S20 Private caller.** Given a private knowledge repository, when it calls the public reusable workflow, then the run succeeds, and a reader with "Actions: read" and "Metadata: read" starts from its artifact.
- **S21 Scaffold.** Given a knowledge repository without `.github/workflows/knowledge.yml`, when `init` runs there, then it creates the caller pinned to the installed toolkit's release tag. An existing file is kept and reported as differing, never overwritten.

**Unchanged**

- **S22** With no published index, search, list, build, and the MCP tool give the same results as in #3. No index, model, or archive file is written into any repository.

## 4. Approach

### 4.1 Files

```text
pyproject.toml                                   # lancedb and fastembed pinned exactly
src/agent_knowledge_base/index/build.py          # identity, manifest `repository`, install(), old versions dropped
src/agent_knowledge_base/index/distribution.py   # new: trusted artifacts through `gh`, refreshed(), prune()
src/agent_knowledge_base/index/engine.py         # provision(spec): the model download, made public; Table.optimize
src/agent_knowledge_base/pullrequests.py         # gh(): a timeout, and output to a file for the zip
src/agent_knowledge_base/connection.py           # `project` optional for `build`
src/agent_knowledge_base/search.py, cli.py       # call distribution.refreshed; `build --from`; `prune`; the notice
src/agent_knowledge_base/scaffold.py             # `init` creates the caller workflow
src/agent_knowledge_base/starter-workflow/knowledge.yml   # the caller template
.github/workflows/knowledge-index.yml            # the reusable workflow
.github/workflows/model.yml                      # `just test-model` on hosted Linux
tests/corpus.py                                  # the 1,000-document generator, moved out of test_model.py
tests/fake_gh, tests/peer.py                     # artifacts: list, zip, delete
justfile                                         # `corpus` recipe
docs/setup.md, docs/reference.md, README.md, CHANGELOG.md, plans/README.md
tests/test_distribution.py (new), tests/test_index.py, tests/test_init.py (extended)
```

No new dependency. Artifacts are reached through `gh`, which publishing already uses.

### 4.2 Identity, manifest, and install (`index/build.py`)

**Identity.** `_identity` drops `toolkit`. Today any toolkit release, even a documentation fix, makes every published index incompatible, and an ephemeral runner that installs the latest release would rebuild from empty every session until someone moved the workflow pin. What actually changes the rows is already in the identity: `format`, `engine`, the model, and the settings. `INDEX_FORMAT` becomes the one promise that rows mean the same thing, and a test enforces it: it builds a small fixed set of documents with the hashed-words model, digests every row's `(branch, file_path, doc_type, status, project, header, line_start, line_end, text)`, and compares with the digest recorded beside `INDEX_FORMAT`'s value in the test. The fixed documents cover every column a query filters on, because those are never re-checked against Git: a default and an explicit status, a project given as a string and as a number, no project, and each document type. A change to chunking, parsing, or the schema fails it until `INDEX_FORMAT` is bumped and the digest updated. An index written by #3 has an extra `toolkit` key, which `_identity_change` ignores.

**Engine and embedding versions.** The identity records `lancedb.__version__`, and `uv tool install` resolves fresh, ignoring `uv.lock`. Under `lancedb>=0.42.1,<0.43` a patch release would split readers and CI into different identities. `pyproject.toml` pins `lancedb==0.42.1`. It pins `fastembed==0.10.0` for a stronger reason: pooling, normalization, and truncation live in fastembed's code, not in the pinned model files, so a drift between the release that embedded the documents and the one that embeds the question would push true matches under `min_similarity` and drop them silently. The fastembed version also joins the identity, so a mismatch is refused rather than trusted. Moving either pin is a release-noted change like a model change.

**Manifest.** It gains `"repository"`: the remote's `owner/name` on GitHub, else its URL, from `Knowledge.remote`. GitHub names are case-insensitive, so the comparison folds case. `INDEX_FORMAT` stays 1 for this: the field is additive, and an archive without it is refused, which is the safe side.

**Install.** `install(knowledge, config, source: Path) -> str`, where `source` is an extracted archive (a directory holding `manifest.json` and `chunks.lance`), returning the indexed commit. Under `_locked(directory_of(knowledge))`:

1. Read the source manifest. Refuse with `IndexRefusedError` if it is unreadable, if `repository` differs from the connected one, or if `_identity_change` against `_identity(config, model)` is not `None`. The message names the differing fields.
2. Delete the installed `manifest.json` first, then remove the installed `chunks.lance` and rename the source's into its place (the archive is extracted under the cache root, so the rename stays on one filesystem), then write the source manifest last. Only those two move; the index directory and its `lock` file stay, so the flock other processes wait on is never orphaned. An interruption at any point leaves no manifest, so the next refresh starts over (S13). This keeps #3's rule: the manifest is written last.

**Size.** When `refresh` deleted or added rows, it calls LanceDB's `optimize(cleanup_older_than=…)` before writing the manifest, through a new `engine.Table.optimize` (`engine.py` stays the only LanceDB importer). Without it every superseded version's files stay on disk and each artifact carries earlier runs' versions forward. The window is the caller's:

- The `build` command passes zero: only the latest version is kept. Measured on lancedb 0.42.1 with 7,000 rows: 16.5 MB from empty, 16.6 MB after ten incremental runs. A CI run has no concurrent reader.
- `search` and `list` pass `CLEANUP_AFTER = timedelta(hours=1)`, because LanceDB documents that a zero window breaks another process still reading an older version, and a search queries after releasing the lock. A one-hour window on every run would not do for CI: compaction rewrites the table each time and in-window versions keep the old copy (206 MB after ten runs inside the hour, same measurement). Locally the extra copies age out, to about twice the from-empty size.

A developer who runs `build` while another process is mid-query can fail that one query, as in S14. `optimize` took 0.08–0.26 s per incremental run in the same measurement.

**Report.** `Report` gains `directory` (the index directory) and `published_index`: `None` when the local index could be reconciled, else one sentence, either the commit and time of the index it started from or why none was used.

### 4.3 Distribution (`index/distribution.py`)

- `INDEX_ARTIFACT = "agent-knowledge-base-index"`, the one name.
- `refreshed(knowledge, config, archive: Path | None = None) -> Index`: the one entry point `search.search` and the `build` command call instead of `build.refresh`.
  1. With `archive`: extract and `build.install`; a refusal is the command's error (S9).
  2. Otherwise, when `build` reports that a refresh would start from empty and the remote is on GitHub: take the newest trusted artifact, download, extract, `build.install`. A missing `gh`, a `gh` failure or timeout, no artifact, an archive that does not unzip, or a refusal becomes the `published_index` sentence, never an error (S10, S11). The empty check is repeated inside `install`'s lock, and the install is skipped when another process has meanwhile left a reconcilable index, so two processes starting together do not replace each other's work.
  3. `build.refresh`, then the report with the sentence attached.
- `trusted(slug) -> list[Artifact]`: `gh api --paginate "repos/{slug}/actions/artifacts?name={INDEX_ARTIFACT}" --jq '.artifacts[]'`; only when that returns candidates, the default branch from `gh api repos/{slug} --jq .default_branch`. An artifact is trusted when `expired` is false, `workflow_run` is present, `workflow_run.head_branch` is the default branch, and `workflow_run.head_repository_id == workflow_run.repository_id`. Newest first by `created_at`. A machine with no published index pays one `gh` call per from-empty build.
- Download: `gh api repos/{slug}/actions/artifacts/{id}/zip` written to a file (gh follows the 302), then `zipfile` extraction into a temporary sibling under the cache root, removed afterwards. `zipfile` strips absolute paths and `..`.
- `prune(slug)`: delete all trusted artifacts beyond the newest `KEPT_ARTIFACTS = 2` with `gh api -X DELETE`. Untrusted ones are left to expire. Keeping the previous one protects a download in flight.
- `pullrequests.gh` gains two opt-in keyword arguments: a timeout, and a file that receives stdout (`gh api` has no output flag, and writes a binary body unchanged to a non-terminal). It turns `OSError` (no `gh`) and `subprocess.TimeoutExpired` into `HostError`. Existing callers pass neither and behave as before; a timeout on `pr create` could fire after the pull request exists. Two constants: `METADATA_TIMEOUT_SECONDS` for the list and default-branch calls and `DOWNLOAD_TIMEOUT_SECONDS` for the zip, so a search with a dead network waits a bounded time. Artifact calls pass `--hostname github.com`, so `GH_HOST` cannot point them elsewhere than the remote that was checked. The module docstring becomes "the GitHub boundary".

Only the newest trusted artifact is tried. Pruning leaves at most one older, and an incompatible newest one means the workflow pin and the reader differ in format, engine, or model, which the notice says.

### 4.4 Commands

- `build [--from FILE] [--json]`: `distribution.refreshed`, then `engine.provision(model)`, so one command warms a machine (S8). `build --json` adds `artifact_name` (`INDEX_ARTIFACT`) to the report; `build.py` does not know distribution.
- `prune OWNER/REPO`: for the workflow, documented as such in `docs/reference.md`. It reads no connection, so the prune job needs no checkout and no `contents` permission. The argument names only which repository's artifacts the job's own token may delete; it cannot change what is built or published.
- `search` and `list`: the existing "Search index updated first" notice appends `published_index` when it is set.
- `read_connection` requires `project` today. `build` never filters by project, so it calls it with `project` optional, and the workflow sets only `AKB_REPOSITORY: .` with no invented project name.

### 4.5 Reusable workflow (`.github/workflows/knowledge-index.yml`)

`on: workflow_call`, no inputs, no secrets.

Job `build`, `runs-on: ubuntu-latest`, `concurrency: { group: agent-knowledge-base-index, cancel-in-progress: false }` (one running and one pending build per repository; a newer pending one replaces an older pending one), `permissions: { contents: read, actions: read }`, `env: { AKB_REPOSITORY: ".", AKB_CACHE_DIR: "${{ runner.temp }}/akb", GH_TOKEN: "${{ github.token }}" }`:

1. `actions/checkout` with `fetch-depth: 0`. The checked-out commit does not decide what is built: the build's own `connect` resolves the default branch from `origin` and fetches it and the publication branches with the checkout's persisted credentials (connection.py 181–193), when the step runs. Full history is required because `Collection.unmerged` runs `git log -S` and a three-dot `git diff` for each open publication branch; a shallow clone makes landed branches look pending and fails on a missing merge base.
2. `astral-sh/setup-uv`, then `uv tool install "git+https://github.com/${{ job.workflow_repository }}@${{ job.workflow_sha }}"`. The toolkit is exactly the commit the caller pinned.
3. `agent-knowledge-base build --json > report.json`. Rule 1 starts it from the previous artifact. The report is appended to `$GITHUB_STEP_SUMMARY` with the runner's CPU count, architecture, and image version; one `jq` line writes `directory` and `artifact_name` to `$GITHUB_OUTPUT`, so the YAML repeats neither.
4. `actions/upload-artifact` with `name` and `path` from those outputs, `include-hidden-files: true`, `if-no-files-found: error`, and no `retention-days` (the repository setting is the single source).

Job `prune`, `needs: build`, `permissions: { actions: write }`, no checkout: install the toolkit as in step 2 and run `agent-knowledge-base prune ${{ github.repository }}`. The write permission never meets the step that reads customer content.

Third-party actions are pinned by commit SHA: `actions/checkout` and `astral-sh/setup-uv` as in `ci.yml`, `actions/upload-artifact` v7.0.2 (`cf430e030ddbb5b0abf93d22962f4752f3646cd9`).

No `actions/cache`. The previous artifact is the incremental state: one mechanism, kept 90 days instead of 7, and every CI run exercises the same install path readers use. The model downloads from Hugging Face on each run; if the incremental target in section 10 is missed, the measurement says whether a model cache is the fix.

### 4.6 Caller template and `init`

`starter-workflow/knowledge.yml`:

```yaml
name: Knowledge index
on:
  push:
    branches: [main]   # the knowledge repository's default branch
  workflow_dispatch:
permissions: {}
jobs:
  index:
    permissions:
      contents: read
      actions: write
    uses: alex-zaikman/agent-knowledge-base/.github/workflows/knowledge-index.yml@v{version}
```

A manual run started from another branch still builds the default branch, but its artifact is untrusted by the rule in 4.3 and is ignored; `docs/setup.md` says to start manual runs on the default branch and to edit `branches` when the default is not `main`.

`scaffold.scaffold` writes it to `.github/workflows/knowledge.yml` with `{version}` from the installed package version and the repository from `scaffold.SOURCE_REPOSITORY`, under the same create-or-keep rule as the starter files. The tag is the pin because it reads as the release the team installed and update tools understand it; whoever controls the tag already controls the package the team runs. `docs/setup.md` gives the tag's commit SHA as the stricter option.

### 4.7 Versions

A published index serves every reader whose `format`, engine and embedding-runtime versions, model, and settings match, whatever toolkit release they run (S15). A release that changes the format, a pinned version, or the model says so in `CHANGELOG.md`; until the caller's pin moves, newer readers build locally, which is slower and never wrong, and their notice names the field. `docs/setup.md` states it in two sentences.

### 4.8 Cold start on Linux

`.github/workflows/model.yml` runs `just test-model` on `ubuntu-latest` on push to `main` and on `workflow_dispatch`, and the cold-start test prints its time. The 2 s figure is the issue's proposed target, "to confirm when measuring", and it does not gate this milestone or the release. If hosted Linux meets it, `COLD_START_SECONDS` becomes 2.0 there. If not, the measured time is recorded on #4 and in `docs/reference.md`, the 3 s regression ceiling stays, and `docs/setup.md` points latency-sensitive use at the MCP server, which loads the engine once. A follow-up issue is opened only if hosted Linux exceeds 3 s.

### 4.9 The corpus

The 1,000-document generator moves from `test_model.py` to `tests/corpus.py` (`write_corpus(directory, size)`), with six sections per document so chunk counts resemble real plans. `test_model.py` imports it; `just corpus DIR` writes it for the live checks.

## 5. Alternatives considered

- **Do nothing.** Every fresh machine embeds the collection: 48 s on an M5 for 1,000 documents, every session on an ephemeral runner.
- **An explicit `pull` command, and search only hints at it** (the issue's wording, and this plan's first draft). The people who most need the published index, agents on fresh runners, are the least likely to run a setup command, and the issue's goal is a fast first query, not a fast query after a manual step. Search already makes a network call on every run, the Git fetch, with the same credentials' reach. `build` covers provisioning and `build --from` covers archives, so `pull` would be a second name for part of `build`.
- **Keep the toolkit version in the identity.** Simple, but every release would orphan every published index until each team moved its pin. Replaced by `INDEX_FORMAT` with a test that fails when rows change.
- **`actions/cache` as the incremental state** (the earlier plan). A second mechanism beside the artifact, evicted after 7 days, and CI would not exercise the install path. Rejected for the artifact.
- **Pin the caller template to a commit SHA.** The package cannot contain its own commit SHA, so `init` would need a network lookup, and the pin would no longer read as a release. The tag is the default; the SHA is documented.
- **Ship the model inside the artifact.** About 90 MB more per upload and against the storage allowance. Rejected; the model downloads once into the shared Hugging Face cache.
- **A GitHub Release asset.** Public download without a token, but replacing an asset is delete-then-upload, needs `contents: write`, and a failed upload loses the previous one.
- **Try older artifacts when the newest is incompatible.** Pruning keeps at most one older; the notice is simpler.
- **Verify every row's text against its blob on install.** Search already reads every document from Git at the fetched commit, so a row can change which documents match the filters and their order, never the text shown. Only default-branch artifacts are installed, and whoever can write there can already change the documents. Not worth the cost.
- **Hold a lock across every query** to close S14's gap. Shared-to-exclusive flock upgrades are not atomic, and the cost is one failed query in a rare overlap.

## 6. Compatibility

- **CLI.** `build` gains `--from FILE`, always provisions the model, and its JSON gains `directory`, `published_index`, and `artifact_name`. New `prune OWNER/REPO`. Nothing renamed.
- **Search behavior.** A from-empty refresh on a GitHub remote now makes one `gh` call, and downloads the published index when there is one. Results do not change.
- **Identity and manifest.** `toolkit` leaves the identity; `repository` joins the manifest.
- **Dependencies.** `lancedb` and `fastembed` pinned exactly; the fastembed version joins the identity, which rebuilds each existing local index once.
- **Connection.** `project` becomes optional for `build` only.
- **Workflow.** New public entry point `knowledge-index.yml`, no inputs or secrets. Callers grant `contents: read` and `actions: write`.
- **`init`.** Creates one more file in a knowledge repository.
- **Versioning.** Changes go under "Unreleased" in `CHANGELOG.md`. No tag until this lands (README).

## 7. Cross-cutting

- **Security.** The build job reads with `contents: read` and `actions: read`; the write permission is only in the prune job, which runs no customer content. Only artifacts from default-branch runs of the repository itself are installed or pruned. A row from an artifact can change which documents match the filters (`status`, `project`, `doc_type`) and their order, never the text shown: search and `list` read each document from Git at the fetched commit. Anyone who can download an index can read its content; the knowledge repository is the permission boundary.
- **Observability.** The build report in the job summary; `published_index` in the search notice and in `build`.
- **Cost.** One run per push; two artifacts of 13 to 17 MB per 1,000 documents; one `gh` call on a from-empty refresh.
- **Concurrency.** CI: the concurrency group. Local: install and refresh share the `fcntl` lock; two processes starting from empty both download, and install one after the other.
- **Platforms.** macOS and Linux, as before. The workflow runs on hosted Linux.

## 8. Test plan

Real Git repositories and the real engine with the `hashed-words` model, through `tests/kit.py`, as in #3. `gh` is a real external boundary: `tests/fake_gh` and `tests/peer.py` gain the artifact list, the zip download (real archives produced by `build`), and deletion, the way the publishing tests already use them. With no artifact in the peer's state the fake answers an empty list, so every existing test runs the new path.

| Scenario | Test |
| --- | --- |
| S1, S2, S7 | Publish workspace A's index to the peer; in workspace B with an empty cache, after commits that change three documents, delete one, and rename one: the first search embeds exactly those, names the index it started from, and returns the same results as a from-empty build of the same commit |
| S3, S11 | No artifact; `gh` absent (a `PATH` holding only `git`, so the machine's real `gh` is never reached); `gh` failing auth; `gh` timing out (the fake blocks, the timeout set short through the kit): the search answers correctly and its notice gives each reason |
| Two starters | Two processes start from empty together: one install happens, and both searches return the results of a clean build |
| S4, S10 | Parametrized identity fields (format, engine, model, each setting): the published index is not installed, the notice names the field, results equal a from-empty build |
| S5 | Invalid document reported and not indexed; invalid configuration exits non-zero (both exist in #3, keep) |
| S8 | `build` on an empty cache with the real model (marked `model`): the model files are present afterwards and a following search reports nothing embedded |
| S9, S18 | `build --json`'s `directory`, zipped, installs with `build --from`; an archive from another repository is refused with both names and the installed index is byte-identical; the same repository in other letter case is accepted |
| S12, S16 | The peer lists artifacts from another branch, a fork, an expired one, and three trusted: the newest trusted is installed; `prune` deletes exactly the third trusted |
| S13 | An install interrupted after the manifest delete (a subprocess killed at that point): the next search returns the results of a clean build |
| S14 | Hold the index lock from a second process: the install waits, then completes; the `lock` file is the same inode afterwards |
| S15 | A published index whose manifest carries another `toolkit` value, as #3 wrote it: installed |
| Format guard | The digest of the fixed documents' rows equals the one recorded for the current `INDEX_FORMAT` |
| S17 | Ten incremental `build` runs of changing documents, back to back: the index directory stays within a bound of a from-empty build of the last commit. Ten searches instead: a table handle opened before them still answers (older versions inside the window are kept) |
| CI checkout | A full-history clone of a knowledge repository with `AKB_REPOSITORY=.`, no project, one open and one landed publication branch: `build` succeeds and indexes only the open one |
| S19 | Two knowledge repositories in one cache root: each search returns only its own paths |
| S21 | `init` in a knowledge repository creates the caller with the installed version; a second run keeps it; a differing file is reported |
| S22 | The existing suite passes unchanged |

`just workflow-check` covers both new workflow files. S6, S20, and the timings are live only.

## 9. Design validation

Walkthrough against the code at e174946 and the sources below. Executed evidence: the 48 s, 1.3 s, and 13 MB measurement; the import profile; `optimize`'s signature and docstring read from the installed lancedb 0.42.1; #3's reconciliation tests.

| Scenario | Trace | Verdict | Check still needed |
| --- | --- | --- | --- |
| S1, S2, S7 | Install, then `refresh` diffs `(branch, path, blob)` and deletes and adds (build.py 86–97) | Supported | Test |
| S3, S4, S10, S11 | `_identity_change` on a missing or differing manifest (build.py 121–130); every artifact failure is a sentence, not an error | Supported | Test |
| S5 | `_rows` reports invalid documents; `knowledge.configuration()` raises before any refresh; a failed job uploads nothing | Supported | Live: invalid configuration push |
| S6 | `connect` fetches the default branch head when the build step runs; concurrency keeps one running and one pending run and cancels older pending ones ([concurrency docs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)) | Supported | Live: re-run an old run |
| S9 | `install` step 1 | Supported | Test |
| S12 | `workflow_run.head_branch`, `head_repository_id`, `repository_id`, `expired` in the list response ([artifacts REST](https://docs.github.com/en/rest/actions/artifacts)) | Supported | Test; live with an artifact from a branch |
| S13, S14 | Killed before the manifest delete: old index intact. After it, at any later point: no manifest, so `_identity_change` returns "no index yet" and `Table.open(fresh=True)` overwrites whatever table is there (engine.py 136–143). Only `chunks.lance` and the manifest move, so the lock file survives | Supported | Test |
| Two processes start from empty | Both download; the second finds a reconcilable index under the lock and skips its install | Supported | Test "Two starters" |
| CI remote is recognized | `parse_remote("https://github.com/Acme/Knowledge")` gives host `github.com` and the slug (executed 2026-12-16) | Supported, executed | Live: first run |
| S15 | `_identity_change` compares only the current identity's keys | Supported | Test |
| S16 | `DELETE` needs `actions: write` (fine-grained permissions docs) | Supported | Live: three builds |
| S17 | `optimize` with a zero window: 16.5 MB from empty, 16.6 MB after ten runs; filtered full-text and vector queries correct afterwards; a one-hour window keeps a pre-existing handle working (executed on lancedb 0.42.1, 7,000 rows) | Supported, executed | Test; live size after ten runs |
| S18 | `upload-artifact` v7 puts a single directory's files at the zip root (`src/shared/search.ts`, `rootDirectory`), the same layout as a `--from` archive | Supported from source | Live: first install of a real artifact |
| S20 | A private caller may use a public reusable workflow ([reusing workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations)); download needs authentication and "Actions: read" even for a public repository (401 observed) | Supported | Live: private caller |
| Toolkit install | `job.workflow_repository` and `job.workflow_sha` name the called workflow ([contexts](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)) | Supported | Live: first run |
| CI build with open publication branches | `fetch-depth: 0`; `connect` fetches the default branch itself (connection.py 181–193) | Supported | Test "CI checkout"; live |
| `gh api` writes the zip and follows the 302 | cli/cli `pkg/cmd/api/api.go`, Go's default redirect policy | Supported from source | Live: first install |
| Incremental run under 45 s | Estimated: checkout, uv install, model download, 13 MB download, a few embeddings, upload | Unconfirmed, non-blocking; the issue calls it a proposed target | Measure; if missed, report the breakdown and ask |
| Cold start under 2 s on Linux | 2.0–2.7 s on macOS arm64, about 0.85 s of it LanceDB's imports | Unconfirmed, non-blocking by 4.8 | `model.yml` run |

## 10. Definition of done

Automated, from the repository root, each with output shown in the pull request:

- `just ci` passes: lint, format, tests, build, `actionlint` on all workflows.
- `just test-model` passes locally and in `model.yml` on `ubuntu-latest`; the cold-start time on Linux is reported.

Live, against the scratch repositories tracked in #9. Decided by the owner's delegation on 2026-12-16: the implementer may, without asking again, push generated documents and the caller workflow to `alex-zaikman/akb-acceptance-knowledge` and `alex-zaikman/akb-acceptance-app-one`, run workflows there, and delete index artifacts there. Anything else is asked first: a new repository, a repository setting, a token, the second account, or any other repository. The caller is pinned to the branch commit until a release tag exists. Post results on #4 with the job summary (corpus size, runner CPU count and image, model revision, timings):

- [ ] **Incremental build.** 1–5 changed documents: the job finishes in under 45 s including download and upload; only those documents embed; a deleted document is gone on a machine that starts from the new artifact.
- [ ] **Startup.** With the index and model in place, a fresh `search` process embeds nothing; its time on hosted Linux is recorded against the 2 s target as 4.8 says. Download time reported separately.
- [ ] **Reproducibility.** The same commit built locally and on the runner gives equal identities and equal `(branch, path, blob, line_start, line_end, text)` rows.
- [ ] **Recovery and isolation.** Artifacts deleted → clean build. Invalid document → run succeeds and reports it. Invalid configuration → run fails and a fresh machine still starts from the previous artifact. Old run re-run → its manifest names the current head. Toolkit pin moved to a commit with another model entry or `INDEX_FORMAT` → clean build with the fields named in the summary, and a reader on the old pin builds locally with the field in its notice. Archive from the second repository → refused. Artifact from another branch → ignored by readers and by `prune`. After three builds two trusted artifacts remain. Artifact size after ten incremental runs recorded. `git log --all --name-only` shows no index, model, or archive file.
- [ ] **Private caller.** The private knowledge repository runs the workflow, and a reader signed in through `gh` starts from its artifact. The check with a fine-grained token limited to "Actions: read" and "Metadata: read" needs the owner to create that token; until then `docs/setup.md` states the permissions from GitHub's documentation and the item stays open on #4.
- [ ] **Retention decision** recorded on #4 with artifact size, download time, and recovery time.

Pull request rules: open it as a draft; mark it ready after the author's review. Approval of this plan is not evidence that implementation or testing is complete.

## 11. Departures from the earlier plan and the issue

| Earlier plan or issue | This plan | Why |
| --- | --- | --- |
| Builds the engine, chunking, manifest, `build`, indexed search | Reuses #3's | #3 built them |
| `pull OWNER/REPO` as a command people run | No `pull`. A refresh that would start from empty installs the published index; `build` warms a machine; `build --from FILE` takes an archive | A fast first query without a manual step; one rule for developers, runners, and CI |
| Freshness states (`stale`, `unknown`, `settings_changed`), `changed_paths`, a skill reference | None | Every search reconciles the index with the fetched commit first (#3) |
| Work directory copied and swapped by rename | Manifest deleted first and written last around the table swap | #3's reconciliation repairs any partial state |
| `actions/cache` for incremental state | The previous artifact | One mechanism, 90-day retention, the reader's path exercised on every run |
| `httpx`, token handling in `settings.py` | `gh api` | `gh` is already the GitHub boundary; no new dependency |
| Toolkit revision in the identity | No toolkit field; `INDEX_FORMAT` guarded by a row-digest test | A release that does not change the rows must not orphan published indexes |
| Reader loads the model revision the manifest records | The reader's own pinned model; another revision is an identity difference | One model table |
| Engine and embedding version ranges | `lancedb` and `fastembed` pinned exactly, both in the identity | A fresh resolve would split readers from CI, and embedding code drift would drop true matches |
| `docs/search-index.md` | `docs/setup.md` and `docs/reference.md` extended | README: no new doc files beside those two |
| `benchmarks/corpus.py` | `tests/corpus.py`, shared with `test_model.py` | One generator |
| Checkout of the default branch, shallow | `fetch-depth: 0`; `connect` picks the commit | Publication branches need history |
| 2 s first query as a done-when gate | Measured and recorded; not a gate | 0.85 s is inside LanceDB's imports; the issue calls the number a proposed target |
| — | `refresh` drops old LanceDB versions: all of them in `build`, those older than an hour in search | Otherwise every artifact carries all earlier versions |
| — | `project` optional for `build`; `prune OWNER/REPO` reads no connection | CI has no project to name; the prune job has no checkout |
| — | `model.yml` runs the model tests on hosted Linux | #3 left the cold-start measurement to this milestone |

## Implementation Prompt

Implement GitHub issue #4, "Milestone 4: CI builds and publishes the LanceDB index", in `alex-zaikman/agent-knowledge-base`, following `plans/plan-4-prebuilt-index.md`. Read `plans/README.md` first, then the whole plan, then the `code-conventions` and `test-conventions` skills. Work on a branch and open a draft pull request.

**First step.** Compare the plan with the repository as it is now (`src/agent_knowledge_base/index/`, `search.py`, `cli.py`, `pullrequests.py`, `connection.py`, `scaffold.py`, `tests/kit.py`, `tests/fake_gh`, `tests/peer.py`). Where they differ, adjust the plan and record what changed and why in the pull request description before writing code. Then, in a throwaway environment with `lancedb==0.42.1` and `fastembed==0.10.0`, rerun the `optimize` check from section 4.2 (zero window after ten incremental runs; a one-hour window keeps an older handle working) and show the output.

**The need and the level.** Since #3, every search reconciles a local index with the fetched commit, so a machine with an empty cache embeds the whole collection first: 48 s per 1,000 documents on an Apple M5, every session on an ephemeral runner. Solve it at the one place it arises: whenever a refresh would build from empty, install the newest trusted published index first, then let #3's reconciliation run unchanged. Do not add freshness states, a fallback search path, or a second compatibility check beside the manifest identity.

**Decided, not to reopen.**
- No `pull` command. `distribution.refreshed` is the one entry point for `search`, `list`, the MCP tool, and `build`; `build` also provisions the model; `build --from FILE` installs an archive.
- A failed attempt to use the published index is one sentence in the report, never an error. Only `build --from` raises on a refusal.
- The identity has no toolkit version. `INDEX_FORMAT` is guarded by the row-digest test, and `lancedb==0.42.1` and `fastembed==0.10.0` are pinned exactly, both versions in the identity.
- The previous artifact is CI's incremental state. No `actions/cache`.
- `build` cleans up LanceDB versions with a zero window; search and list with `CLEANUP_AFTER` of one hour.
- Trusted artifacts are those of default-branch runs of the repository itself. That rule lives once, in `distribution.py`, and serves install and prune.
- The caller template pins `@v{version}`.
- The 2 s cold start is measured on hosted Linux and recorded as section 4.8 says. It gates nothing.

**Non-goals.** Chunking, the model, ranking, or the row schema; an external mirror; other Git hosts; GitHub Enterprise Server; work on `import lancedb`; a scheduled rebuild; the PyPI release (#7).

**Files.** Section 4.1. Build the test peers first: artifact list, zip download, and deletion in `tests/fake_gh` and `tests/peer.py`, and `tests/corpus.py`.

**Scenarios.** S1 to S22 in section 3, each with the test or live check named in sections 8 and 10. The design was validated by walkthrough, by three executed checks (the build timing, the `optimize` measurement, the remote URL parse), and by GitHub's documentation. These remain for you to prove live:
- `job.workflow_repository` and `job.workflow_sha` install the pinned toolkit in a called workflow.
- The zip that `upload-artifact` makes from the index directory installs as a `--from` archive does.
- `gh api` writes the artifact zip to a file through the redirect.
- A re-run of an old run publishes the current head.
- A private caller can use the public workflow.
- The incremental run's time against the 45 s target, and the cold start on hosted Linux. If the 45 s target is missed, report the breakdown and ask before changing the design.

**Permissions.** Without asking again you may push generated documents and the caller workflow to `alex-zaikman/akb-acceptance-knowledge` and `alex-zaikman/akb-acceptance-app-one`, run workflows there, and delete index artifacts there. Ask the owner before anything else outside this repository: a new repository, a repository setting, a token, the second account, or any other repository. Do not merge the pull request, push a tag, or publish a release.

**Non-negotiables.**
- The cause at its level: the empty-index case, not guards beside symptoms.
- `engine.py` is the only importer of lancedb and fastembed; `pullrequests.py` is the only caller of `gh`.
- The manifest identity is the only compatibility authority, and the manifest is written last.
- Reads come from blobs of the fetched commit. An index row may change which documents match and their order, never the text shown.
- No environment variable or argument changes what is built or published. `prune`'s argument only names whose artifacts the job's own token deletes.
- One source of truth per value: the artifact name, `KEPT_ARTIFACTS`, the timeouts, `CLEANUP_AFTER`, `INDEX_FORMAT`. No magic strings or numbers.
- Checks run through `just`. The reusable workflow runs product commands and never needs `just`.
- Real Git repositories and the real engine in tests; `gh` doubled only by the fake peer; no sleeps; the test that removes `gh` must not reach the machine's real one.
- Implement the test plan in section 8 as written. Do not weaken an assertion or skip a test to get a green run.
- Write no index, model, or archive file into any repository.

**Done** is section 10. For each item paste the command and its output, or the run URL and the job summary. Do not state that a check passed without showing it. Post the measurements and the retention decision on #4.
