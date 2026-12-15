# Plan: #4 — Milestone 4: Prebuilt search index with incremental CI builds

> **Changed by #1.** The package exists from milestone 1, not #5: `cli`, `config`, `settings`, `connection`, `document`, `sections`, `collection`, `search`, `publish`, `git`, `yamlio`. Configuration is validated by pydantic models in `config.py`, not JSON Schema, and operator settings are `pydantic-settings` fields with the `AKB_` prefix in `settings.py`: add this milestone's two blocks as models, and any new variable as a field there. `search` and `list` already exist as commands. See [README.md](README.md#engine-first) and compare with the code before relying on a detail below.

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

## Status of this plan

Milestone 4 is conditional. It is implemented only after milestone 3 (#3) records that hybrid retrieval is justified and names the engine and the embedding model. This plan fixes everything that does not depend on that decision and isolates everything that does in one module, `agent_knowledge_base/index/engine.py`.

| #3 outcome | Effect on this plan |
| --- | --- |
| Text search is good enough | #4 is closed as not planned. Nothing here is built. |
| Build on LanceDB (the candidate #3 proposes) | The plan applies as written. `engine.py` is implemented on LanceDB. |
| Build on SQLite with sqlite-vec and FTS5 | Only `engine.py` and the `index` extra in `pyproject.toml` differ. Use the layout #3 measured: vectors in the ordinary chunk table ranked with `vec_distance_cosine`, not `vec0`. Rank fusion is written by hand there. |
| Go without embeddings (a keyword-only arm passed) | `embedding` settings, `ModelSpec`, `fetch_model`, `load_embedder`, and the vector leg are not built. `engine.py` holds the keyword index only, and the startup check needs no model. |
| A different embedding model | One entry in `SUPPORTED_MODELS` in `engine.py`, plus the example value in the docs and the caller template. |
| Adopt QMD or another engine with its own chunker and index store | `chunking.py` is not built and `engine.py` wraps the adopted tool. The steps marked **[engine]** must be re-planned against that tool first, because QMD as verified today falls short of this issue's requirements on a portable index and a manifest (see "Candidate facts"). |

Steps and tests marked **[engine]** depend on #3. Everything else does not.

## 1. Problem

**Intended outcome.** A team that needs hybrid search gets an index that CI builds incrementally from the knowledge repository's default branch, that lives outside Git, and that a laptop or runner can download and query in under two seconds without embedding any document. Git stays the authority: an index is a disposable cache of one commit, and search covers the gap between that commit and the checkout by reading Git.

**Constraints.** The engine and model are not chosen (#3). The knowledge repository is the permission boundary. An index must never be used for a repository, model, or settings other than the ones it was built from. An older build must never be published over a newer one.

**Level.** This is new work, not a defect. The design rests on two rules that remove whole classes of failure, so they are placed in the layer that owns them:

1. **A build is a reconciliation, not an event handler.** `agent-knowledge-base build` compares the set of `(path, SHA-256)` in the index with the set in the commit being built and applies the difference. Any compatible prior index is a valid starting point, so a lost, old, or out-of-order cache can cost time but cannot produce a wrong index. The CI workflow always builds the current head of the default branch, not the commit that triggered the run, and runs are serialized. Publication order therefore follows branch order without any comparison of timestamps.
2. **The manifest is the only compatibility authority.** One function compares a manifest with the current build identity. The builder uses it to choose incremental or clean. The puller and the query use the reader half of it to accept or reject an index. No cache key, file name, or workflow expression encodes compatibility.

**Owning layer.** The `agent-knowledge-base` Python package owns indexing, compatibility, download, and query. The reusable workflow owns only orchestration: checkout, install, cache, serialization, upload, pruning. The `knowledge-search` skill owns how results and limitations are presented.

## 2. Goals and non-goals

**Goals**

- `agent-knowledge-base build`: the same incremental pipeline locally, in GitHub Actions, and in customer-managed CI.
- `agent-knowledge-base pull OWNER/REPO`: install the latest compatible published index and pre-provision the query model.
- A pinned reusable workflow that a knowledge repository calls from `.github/workflows/knowledge.yml`.
- A manifest that makes an index self-describing, and rejection of an index from another repository or an unreadable format.
- Indexed search with filters applied before scoring, plus the freshness comparison against the Git checkout.
- A recorded decision on retention and distribution, and documented access prerequisites and recovery.
- Evidence for the four done-when checks on a 1,000-document corpus.

**Non-goals**

- Choosing the engine or the model. #3 does that.
- `agent-knowledge-base init`, `publish`, `mcp`, connection-file resolution, and the text-search path of `agent-knowledge-base search`. #5 owns them.
- An external artifact mirror (S3 or R2). #5 lists it as out of scope until demand is shown; section 4 records why GitHub Actions artifacts suffice.
- Indexing publication branches, open PRs, or uncommitted files. Pending plans stay on the skill's Git path from #1.
- Artifact stores of Git hosts other than github.com. Other CI systems are served by `agent-knowledge-base build` and `agent-knowledge-base pull --from`.
- GitHub Enterprise Server. The workflow relies on `job.workflow_sha`, which GitHub documents as not available there.
- A scheduled rebuild. A customer may add `schedule` to their own caller file; the toolkit does not require it.

## 3. Scenarios

Each scenario names its trigger and what the actor observes.

**Build**

- **S1 Incremental.** Given a compatible prior index, when a push changes three documents, then the run embeds only those three, the published manifest names the head commit, and the build report lists three updated and the rest unchanged.
- **S2 Delete and rename.** Given an indexed document, when a push deletes it or renames it, then a query no longer returns chunks under the old path, and a renamed document is returned under its new path.
- **S3 Clean build.** Given no cache (first run, eviction, or loss), when the workflow runs, then it builds every document and publishes; the report states the cache was missing.
- **S4 Incompatible prior index.** Given a cached index, when the model, its revision, `chunking.max_characters`, the `documents` mapping, `lifecycle.default_status`, the engine version, or the toolkit revision differs, then the build is clean and the report names the field that differed.
- **S5 Invalid document, invalid configuration.** Given a document whose explicit `status` is not in `lifecycle.statuses`, when the workflow runs, then the build succeeds without that document, and the report and the manifest list the file, the field, and the accepted values. Given an invalid `.knowledge/config.yaml`, the run fails; no artifact is uploaded, no cache is saved, and the previous artifact is still the one `pull` returns.
- **S6 Out-of-order runs.** Given pushes A then B, when A's run starts after B's run (or A's run is re-run later), then A's run builds and publishes B's commit. No artifact for A's content is published after B's.
- **S7 Interrupted local build.** Given an installed local index, when `agent-knowledge-base build` is killed mid-run, then the installed index is unchanged and still answers queries.
- **S8 Local and hosted agree.** Given the same commit, when the index is built on a laptop and on the hosted runner, then both manifests carry the same build identity apart from the toolkit revision when the two installs come from different commits, and both indexes hold the same `(path, hash, chunk_index, text)` rows.

**Chunking [engine]**

- **S9** Given a document with H1 and H2 headings, a `# comment` line inside a backtick fence and one inside a tilde fence, text before the first heading, and a section longer than `max_characters`, when it is chunked, then: chunks start at H1 and H2 only; fenced lines never start a chunk; every chunk's text begins with its ancestry such as `[Payment Service > Webhook Retry Logic]`; the long section is split between blocks and each part repeats the prefix; the preamble is a chunk; no fence is divided. A single block longer than `max_characters` stays whole.

**Metadata and filters**

- **S10** Given documents under `plans/` with and without frontmatter, when built, then type is `plan` for both, the one without frontmatter has the configured default status, and unknown frontmatter fields are returned unchanged with each hit.
- **S11 Filters before scoring.** Given 50 chunks of project `a` that match a query strongly and 3 chunks of project `b` that match weakly, when a search runs for project `b` with a limit of 3, then exactly the 3 chunks of `b` are returned. The same holds for status, type, and path prefix.
- **S12 Historical.** Given a superseded document, when a caller searches with defaults, then it is absent; with `--status superseded`, it is returned.
- **S13 Tags.** Given a document tagged `nats`, when a caller searches for `nats`, then the document can match on the tag. No `--tag` option exists.

**Distribution**

- **S14 Pull and first query.** Given a published artifact, when a developer runs `agent-knowledge-base pull OWNER/REPO` and then, with the network disabled, `agent-knowledge-base search`, then the query returns fused results in under two seconds and embeds no document.
- **S15 Wrong source.** Given an archive whose manifest names another repository, when it is passed to `agent-knowledge-base pull OWNER/REPO`, then the pull fails naming both repositories and the installed index is untouched.
- **S16 Unreadable or absent artifact.** Given a newest artifact written in an index format, engine version, or model the installed toolkit cannot read, when a developer pulls, then the command fails, names the reason and the toolkit version to install, and leaves the installed index untouched. With no artifact at all it fails and prints the recovery steps.
- **S24 Untrusted artifact.** Given an artifact with the index artifact's name uploaded by a workflow on a non-default branch, when a developer pulls or the prune job runs, then it is neither installed nor counted among the two that are kept, and the genuine newest index is installed.
- **S25 Pruning.** Given three or more trusted index artifacts, when a build succeeds, then only the two newest remain, and a `pull` that started before the prune completes.
- **S17 Customer-managed CI.** Given an archive produced by `agent-knowledge-base build` on another CI system, when a consumer runs `agent-knowledge-base pull OWNER/REPO --from FILE`, then it is verified and installed exactly as a downloaded one.
- **S18 Isolation.** Given two knowledge repositories using the same toolkit release, when both build and a developer pulls both, then each has its own artifact, cache, and local directory, and a query against one never returns the other's content.
- **S19 Private access.** Given a private knowledge repository, when it calls the workflow, then the run succeeds, because the blueprint is public and a public reusable workflow can be called from any repository.

**Search freshness**

- **S20 Stale index.** Given an index at commit A and a fetched `ref` commit B where document X changed, when `knowledge-search` queries, then index hits from X are withheld, X is listed for direct reading from Git, and the answer states both revisions.
- **S21 Cannot compare.** Given a manifest commit that the knowledge clone does not contain, when queried, then results are returned labelled with the indexed revision and the stated limitation.
- **S22 Settings changed.** Given a `ref` commit whose indexing settings differ from the manifest, when queried, then no index results are returned, the reason is stated, and the skill uses text search.
- **S23 No index.** Given no installed index, when `knowledge-search` runs, then it behaves exactly as in #1.

## 4. Approach

### 4.1 Package layout

#5 lands first and creates the package; this milestone extends it. Modules marked *shared* exist from #5 and keep its design: `ruamel.yaml` and JSON Schema for configuration and frontmatter, `argparse` in `cli.py`, and one `settings.py` that reads the environment. Add to them and never create a second copy.

```text
pyproject.toml                      # shared. Extra "index" holds the engine, the embedding runtime, httpx
src/agent_knowledge_base/cli.py                  # shared. Adds subcommands: build, pull, and the indexed path of search
src/agent_knowledge_base/config.py               # shared. Loads and validates .knowledge/config.yaml version 1
src/agent_knowledge_base/document.py             # shared. Frontmatter record, validation, labels
src/agent_knowledge_base/sections.py             # shared. H1/H2 sections with ancestry and line ranges
src/agent_knowledge_base/settings.py             # shared. The one reader of environment variables
src/agent_knowledge_base/git.py                  # shared. Read committed files, resolve revisions, diff two commits
src/agent_knowledge_base/index/settings.py       # embedding and chunking settings
src/agent_knowledge_base/index/location.py       # where indexes and models live under the cache directory
src/agent_knowledge_base/index/sources.py        # documents of one commit: path, SHA-256, metadata, body
src/agent_knowledge_base/index/chunking.py       # [engine] sections to chunks of at most max_characters
src/agent_knowledge_base/index/engine.py         # [engine] the only module that imports the engine and the embedding runtime
src/agent_knowledge_base/index/manifest.py       # manifest model, build identity, compatibility
src/agent_knowledge_base/index/build.py          # reconcile an index with a commit
src/agent_knowledge_base/index/distribution.py   # find, download, verify, install an archive
src/agent_knowledge_base/index/query.py          # filters, freshness, result shape
.github/workflows/knowledge-index.yml   # reusable workflow
.github/workflows/ci.yml                # shared. Blueprint checks
<templates>/knowledge.yml               # caller template, beside #1's starter templates
<knowledge-search skill>/references/index.md
docs/search-index.md
benchmarks/corpus.py                # deterministic 1,000-document generator
tests/index/...
```

Python 3.11 or later, per `code-conventions`. This milestone adds no base dependency. The `index` extra holds the engine, the embedding runtime, and `httpx`, which keeps them out of installs that only use #5's commands; their imports are deferred to the call sites, as the Python conventions allow for optional extras. Manifest and identity models are frozen dataclasses. Subcommands are added to #5's `argparse` parser.

### 4.2 Settings

`settings.py` reads two blocks from `.knowledge/config.yaml`:

- `embedding.model`: required for `build`. It must be a key of `SUPPORTED_MODELS` in `engine.py`; otherwise the error lists the supported names.
- `chunking.max_characters`: optional, default `DEFAULT_MAX_CHARACTERS = 2000`.

The model's hub repository, pinned revision, dimensions, and input limit are not settings. They are one `ModelSpec` per supported model in `engine.py`, so #3's choice is one table entry. The builder takes the revision from that table and records it in the manifest. A reader never takes it from its own table: `pull` and `search` fetch and load the revision the manifest records, from a model directory keyed by model and revision. Documents and queries therefore use the same revision even when the builder and the reader run different toolkit releases.

`config.py` stops on an unsupported `version`, as #1 requires. The two blocks are additive and optional in schema version 1. #1's skill-side validation must accept them; the first implementation step checks that against the skills as built. Add both blocks to the configuration JSON Schema in `src/agent_knowledge_base/schema/` and to the rule table in `shared/configuration.md`, so the skills stop reporting them as unknown keys.

### 4.3 Reading sources

`git.py` reads committed content only, through `git ls-tree -r -z <rev> -- <dirs>` and one `git cat-file --batch` process. Reading blobs rather than the working tree gives three properties at once: the manifest's commit is always true, uncommitted drafts are never indexed, and bytes are identical on every platform regardless of line-ending conversion (S8).

`sources.py` yields one `Document` per `.md` blob under the directories configured in `documents`: relative path, SHA-256 of the blob bytes, metadata, body. Metadata comes from `document.py`: type from the configured directory, `status` defaulting to `lifecycle.default_status`, explicit values validated against the configuration, every other field kept as given. Invalid documents are left out of the index and collected into `invalid_documents` in the build report and the manifest (S5). A document that is not valid UTF-8 is handled the same way. This is the rule #1's skills and #5's search apply: an invalid document is never evidence and is always reported. An invalid configuration fails the build.

### 4.4 The engine boundary [engine]

`engine.py` is the only module that imports the storage engine and the embedding runtime. Its surface is document-level, so an engine with its own chunker fits behind it:

```python
SUPPORTED_MODELS: dict[str, ModelSpec]            # name -> hub repo, revision, dimensions, max input tokens

class Embedder(Protocol):                          # the seam tests inject through
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

def engine_identity() -> EngineIdentity            # name and installed version
def can_read(recorded: EngineIdentity) -> bool     # the engine's own format rule
def model_identity(model: str) -> ModelIdentity                 # name, pinned revision, dimensions
def fetch_model(identity: ModelIdentity, model_dir: Path) -> None      # download exactly that revision
def load_embedder(identity: ModelIdentity, model_dir: Path) -> Embedder # offline; raises if absent

class IndexStore:
    def __init__(self, path: Path, embedder: Embedder, max_characters: int) -> None
    def indexed_files(self) -> dict[str, str]                   # path -> file_hash
    def remove_files(self, paths: Collection[str]) -> None
    def add_documents(self, documents: Iterable[Document]) -> None
    def finalize(self) -> None                                  # refresh keyword index, compact
    def search(self, text: str, filters: Filters, limit: int) -> list[Hit]
```

There is no plugin registry and no second implementation. The `Embedder` protocol exists because tests need a deterministic embedder at a real external boundary (a 90 MB model download).

Rows follow the issue's index schema, with two additions:

- `metadata`: the document's remaining frontmatter as a JSON string, so customer fields and `source` survive for attribution.
- `start_line` and `end_line`: the chunk's 1-based line range in the source file. Together with `header` they are the "section location" of a citation. A header alone is ambiguous when a long section is split or a heading repeats.

`text` is the ancestry prefix followed by the chunk body. The first chunk of a document also carries a `Tags: a, b` line after the prefix, which makes tags searchable as text without a filter (S13).

`search` embeds the query with the same `Embedder`, runs the keyword and vector legs with the filter applied inside each leg, and fuses the two rankings with Reciprocal Rank Fusion. `Filters` holds `project`, `statuses`, `types`, and `path_prefix`, each optional.

### 4.5 Chunking [engine]

`chunking.py` exposes one pure function, `chunk_markdown(body: str, max_characters: int) -> list[Chunk]`. It takes sections from the shared `sections.py` and adds the length split. `sections.py` parses with `markdown-it-py` in CommonMark mode and walks top-level block tokens, each of which carries its line range in `token.map`. If the `sections.py` that #5 shipped is a line scanner, move it onto the parser in this milestone and keep its interface. The rules:

- A level-1 or level-2 heading token starts a section and updates the ancestry. ATX and Setext forms are both heading tokens. A `#` line inside a fence is part of the `fence` token and is never seen as a heading.
- Blocks before the first heading form the preamble section, with empty ancestry.
- A section longer than `max_characters` is packed greedily block by block. A block is never divided, so a fence is never split and a single oversized block becomes one oversized chunk.

A parser is used instead of a line scanner because fence rules (fence length, indentation, fences inside lists and block quotes) are where hand-written scanners go wrong.

### 4.6 Manifest and compatibility

`manifest.json` sits at the root of the index directory and is written last. `manifest.py` owns the model:

```text
index_format            INDEX_FORMAT constant; the layout a reader must understand
source.repository       OWNER/REPO
source.commit           the commit that was indexed
identity                the build identity, below
toolkit_version         from the installed package metadata
config_schema_version   the configuration's `version`
counts.documents, counts.chunks
invalid_documents       path, field, and reason for each document left out
built_at
```

`BuildIdentity` is a frozen model of everything that changes what the rows contain: toolkit revision, engine name and version, model name, model revision, vector dimensions, `max_characters`, the `documents` type-to-directory mapping, and `lifecycle.default_status`.

Two functions are the only compatibility rules in the system:

- `identity_differences(manifest, current) -> list[str]`, used by `build`. Any difference, or a different `source.repository`, means a clean build, and the strings are the reported reasons (S4). The toolkit revision is the value of `--toolkit-revision`, which the workflow sets to `job.workflow_sha`; without the option it is the installed package version. A package version alone does not identify the code, because callers pin commits and two commits can share a version. Every change of pin therefore causes one clean build. That is deliberate: it removes the need to remember which commits changed chunking or metadata.
- `read_problems(manifest, repository) -> list[str]`, used by `pull` and `search`. It rejects a different `source.repository`, a different `index_format`, an engine the installed one cannot read (`engine.can_read`), and a model name the installed toolkit does not support (S15, S16). `load_embedder` fails if the loaded model's dimensions differ from the manifest's.

A test pins `INDEX_FORMAT` to a digest of the row schema so that changing the schema without bumping the constant fails.

### 4.7 Build

`agent-knowledge-base build [--checkout PATH] [--repository OWNER/REPO] [--revision REV] [--toolkit-revision REV] [--report FILE]`, with the global `--cache-dir`.

- `--repository` defaults to the owner and name parsed from the checkout's `origin` URL. `--revision` defaults to `HEAD`.
- The index lives at `<cache-dir>/index/<owner>/<repo>/` and models at `<cache-dir>/models/`. `location.py` is the only place that builds these paths. `--cache-dir` defaults to the cache root the skills and #5 already use, `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/`, so one directory outside any repository holds clones, indexes, and models.

`build.py` runs these steps:

1. Load configuration and settings from the commit. Collect documents (4.3).
2. Delete any work directory left by an interrupted run. Read the installed manifest, if any. If `identity_differences` is empty, copy the installed index to the work directory, a sibling with a fixed name from `location.py`; otherwise start an empty one. The installed index is never modified in place (S7).
3. Compare `IndexStore.indexed_files()` with the commit's `(path, hash)` set. Remove paths that are gone or whose hash changed, then add the new and changed documents. A rename is a removal and an addition.
4. `finalize()`, then verify that `indexed_files()` equals the commit's set of valid documents exactly. A mismatch after an incremental pass discards the work directory and runs one clean pass, reported as cache state `incompatible`; a damaged cache therefore cannot fail every later run. A mismatch after a clean pass fails the build.
5. Write the manifest, then swap the work directory into place with a rename.
6. Emit the build report as JSON: cache state (`compatible`, `missing`, or `incompatible` with reasons), counts of added, updated, removed, and unchanged documents, chunks embedded, phase timings, and the manifest.

### 4.8 Pull

`agent-knowledge-base pull OWNER/REPO [--from FILE]`.

- Without `--from`, `distribution.py` lists `GET /repos/{owner}/{repo}/actions/artifacts?name=<INDEX_ARTIFACT_NAME>` and keeps only *trusted* artifacts: those whose `workflow_run.head_branch` is the repository's default branch (from `GET /repos/{owner}/{repo}`) and whose `workflow_run.head_repository_id` equals `workflow_run.repository_id`. An artifact of the same name uploaded from another branch or a fork is ignored, so the index a consumer installs always came from a workflow file that passed the default branch's review. It downloads the newest trusted artifact by `created_at`. GitHub no longer returns expired artifacts from this endpoint, so a listed artifact is downloadable.
- With `--from`, the archive is the given zip. An archive is a zip of the index directory with `manifest.json` at its root.
- The archive is extracted to a sibling directory and checked with `read_problems`. If accepted, the model revision its manifest records is fetched if absent (`engine.fetch_model`), and the directory is swapped into place. If rejected, the reasons are reported and the installed index is not touched.
- With no artifact, or a rejected one, the command fails and prints the recovery path: start the workflow manually on the default branch (`gh workflow run knowledge.yml -R OWNER/REPO`) and pull again, or run `agent-knowledge-base build` in a checkout; and when the reason is a format, engine, or model the installed toolkit cannot read, the toolkit version recorded in the manifest, to install.
- `pull` does not search older artifacts for a readable one. Pruning keeps only the two newest, so such a fallback would work for at most one push after an upgrade. The rule is instead stated in the documentation: a reader's toolkit must be at least as new as the release the knowledge repository's workflow pins whenever that release changes the index format, the engine version, or the model.

An artifact exists only if the build verified and the upload step ran, so "published" already means "complete and successful". No query of run conclusions is needed.

The token comes from #5's `settings.py`, which gains `GH_TOKEN` then `GITHUB_TOKEN`, falling back to `gh auth token`. With none, the error says which access is missing. A fine-grained token needs repository permissions "Actions: read" and "Metadata: read"; a classic token needs `repo`. The `httpx` client is created with `follow_redirects=True` for the download; `httpx` drops the `Authorization` header when a redirect leaves the API origin.

### 4.9 Indexed search and freshness

`agent-knowledge-base search` is #5's command. Its flags, connection resolution, scope, and filter meaning do not change. This milestone adds the indexed path behind it: when an index is ready it supplies the excerpts with `ranked: true`, #5's text search covers `changed_paths` and pending publication branches, and the `--json` result gains the fields below. `query.py` receives the resolved repository, the knowledge Git directory, the fetched `ref` commit, the filters, and the limit from #5's `search.py`. Like every read in #5, it reads commits, never a working tree.

`agent-knowledge-base init` gains one row in #5's action list: create `.github/workflows/knowledge.yml` from the caller template when it is absent.

`query.py` returns:

```text
index_state        IndexState: ready | missing | unreadable | settings_changed
indexed_revision   manifest source commit, when an index exists
revision           the fetched ref commit; this field already exists in #5's result
freshness          Freshness: current | stale | unknown
changed_paths      documents that differ between the two revisions
limitation         one sentence when index_state is not ready or freshness is unknown
results            hits with text, header, line range, file_path, metadata, score
```

- `unreadable`: `read_problems` is non-empty (S15 at query time).
- `settings_changed`: the settings part of the build identity computed from the configuration at the `ref` commit differs from the manifest. No index results are returned, because stored type and status may no longer be right (S22).
- Freshness: when the two revisions are equal it is `current`. Otherwise `git diff --name-status <indexed> <revision> -- <configured directories>` gives `changed_paths`; hits whose `file_path` is in that set are dropped and the state is `stale` (S20). If Git cannot resolve the indexed commit, the state is `unknown`, results are returned, and `limitation` names the indexed revision (S21). The comparison is symmetric, so an index ahead of the fetched commit is handled the same way.
- The comparison uses `--no-renames`, so a rename appears as a deleted path and an added path.
- The query loads the manifest's model revision offline. A missing model is reported as `unreadable` with the instruction to run `agent-knowledge-base pull`.

The `knowledge-search` skill gains one reference file, loaded only when `agent-knowledge-base` is installed: run the command; with `ready`, use the results as the passages, read every path in `changed_paths` from Git with the existing text-search steps, cite the indexed revision with path and line range, and state staleness or the limitation; with any other state, say so in one line and continue with text search. Pending publication branches, supersession checks, and the trust rules are unchanged. The reference changes a shipped skill, so the release bumps `metadata.version` and `CHANGELOG.md` under #1's versioning rule.

### 4.10 Reusable workflow

`.github/workflows/knowledge-index.yml`, `on: workflow_call`, with no inputs and no secrets.

Job `build`, `runs-on: ubuntu-latest`, `permissions: contents: read`:

1. `concurrency: { group: agent-knowledge-base-index, cancel-in-progress: false }`. One run at a time per repository; a newer waiting run replaces an older waiting one.
2. Fail the job if `github.event.repository.default_branch` is empty, then check out the caller's repository at that ref. The guard matters because `actions/checkout` with an empty `ref` falls back to the commit that triggered the run, which would silently break rule 1 on an event that lacks the repository object. A shallow checkout is enough, because the build reads one commit. This is the head at the time the job starts, not `github.sha` (S6).
3. Check out the toolkit with `repository: ${{ job.workflow_repository }}` and `ref: ${{ job.workflow_sha }}`, then install it with the `index` extra from that directory using `uv`. The installed toolkit is therefore exactly the commit the caller pinned; there is no version input to keep in step.
4. Restore the index cache: key `agent-knowledge-base-index-${{ github.run_id }}-${{ github.run_attempt }}`, `restore-keys: agent-knowledge-base-index-`. The key carries no compatibility information; `build` decides from the manifest. Cache the model directory and the `uv` environment under keys derived from `job.workflow_sha` and the hash of `.knowledge/config.yaml`.
5. `agent-knowledge-base build --repository ${{ github.repository }} --toolkit-revision ${{ job.workflow_sha }} --cache-dir <runner temp> --report <file>`, and append the report and the runner's CPU count, architecture, and image version to the job summary.
6. Upload the index directory with `actions/upload-artifact` as `INDEX_ARTIFACT_NAME`, with `include-hidden-files: true` (the action omits dotfiles by default and an engine may write some) and no `retention-days`, so the repository's own retention setting is the single source of that value.
7. The cache is saved by the cache action's post step, which runs only when the job succeeded.

Job `prune`, `needs: build`, `permissions: actions: write`: among trusted artifacts named `INDEX_ARTIFACT_NAME` (the rule in 4.8), delete all but the two newest. Untrusted ones are left alone and expire on their own. Keeping the previous one protects a download in flight (S25). A separate job keeps the write permission away from the step that runs over customer content.

All third-party actions are pinned by commit SHA. The artifact name appears in the workflow and in `distribution.py`; a test asserts the two are equal.

The caller template:

```yaml
name: Knowledge index
on:
  push:
    branches: [main]        # the knowledge repository's default branch
  workflow_dispatch:
permissions: {}
jobs:
  index:
    permissions:
      contents: read
      actions: write
    uses: alex-zaikman/agent-knowledge-base/.github/workflows/knowledge-index.yml@<commit SHA> # <release tag>
```

### 4.11 Decisions on retention, distribution, and access

- **Publication channel: GitHub Actions artifacts.** They are scoped to the knowledge repository, readable from outside a run through the REST API with "Actions: read", and immutable once uploaded. Default retention is 90 days; a private repository may set 1 to 400 days.
- **Incremental state: the Actions cache.** A cache cannot be downloaded outside a workflow run, so it cannot serve laptops; it is evicted after 7 days without access, which S3 covers.
- **Pruning is required, not optional.** GitHub Free includes 500 MB of artifact storage, accrued hourly and pooled with Packages. Without pruning, one artifact per push held for 90 days exceeds that within a few dozen pushes.
- **No S3 or R2.** The only gap artifacts leave is a repository with no push for longer than its retention period. The recovery is one manual workflow run or a local build. The done-when measurements confirm or overturn this; the decision is recorded with them.
- **Access.** The blueprint is public, and a reusable workflow in a public repository can be called from any repository, private ones included. `docs/search-index.md` states the token permissions `pull` needs.
- **Pushes that start no run.** A push made with the repository's `GITHUB_TOKEN` or marked `[skip ci]` creates no workflow run. The index then lags until the next push or manual run; the freshness comparison is what shows it. The documentation says so.
- **Re-running an old run after changing the pin.** A re-run uses the caller file of its original commit, so it builds the current head with the previously pinned toolkit. The content is current and the manifest describes it truthfully; the next run rebuilds with the new pin.
- **Customer-managed CI.** Run `agent-knowledge-base build`, zip the index directory, distribute it by the customer's own means, and install with `pull --from`. The customer's pipeline must serialize builds and build the branch head, as the reusable workflow does.

### 4.12 Candidate facts, verified 2026-12-13

These are inputs to #3 and the basis for the **[engine]** steps. Versions are the latest releases on that date.

| Requirement | LanceDB 0.42.1 | sqlite-vec 0.1.9 + FTS5 | QMD 2.9.0 |
| --- | --- | --- | --- |
| Filter before scoring, both legs | Yes. `where(..., prefilter=True)` is the default and applies to both legs. Probed. | Yes. `vec0` metadata columns filter during KNN; FTS5 filters by join in one statement. Probed. | Partial. Filters only a namespaced `qmd: metadata:` frontmatter block; bounded over-fetch on the keyword leg. |
| Path-prefix filter | `LIKE 'p/%'` and `starts_with`. Probed. | `LIKE` is rejected in KNN; a range `>= 'p/' AND < 'p0'` works. Probed. | A `prefix` operator on `--filter` since 2.9.0, per #3's reading of the source. Not probed here. |
| Rank fusion | Built in, `RRFReranker(K=60)` is the default. | Written by hand in SQL. | Built in. |
| Delete then insert without rebuild | Yes, immediately in both legs. Probed. | Yes, with sync triggers for FTS5. Probed. | Yes (`qmd update`). |
| Portable artifact | Directory; built on macOS arm64, queried on linux amd64. Probed. | Single file; same. Probed. | Not out of the box: absolute collection paths in user config. |
| Manifest of source and model | Ours | Ours | None |
| Cold open and first hybrid query, 20k rows | 0.4 s native, 1.5 s emulated amd64, including import | under 0.3 s | Unconfirmed; hybrid loads a 300 MB GGUF model |
| Cost | 344 MB install; no macOS x86_64 wheel; reader and writer versions must be pinned together | pre-1.0, upstream quiet since May 2026; extension loading fails on macOS system Python | Node 22, separate model set, not all-MiniLM |

Embedding runtime, for the benchmark candidate: `fastembed` 0.9.1 on ONNX Runtime loads `all-MiniLM-L6-v2` and answers a cold query in 0.23 s with a 155 MB install; `sentence-transformers` with PyTorch takes 2.0 s and 870 MB, which alone spends the two-second budget. `fastembed` has no revision argument; pinning is `huggingface_hub.snapshot_download(repo, revision=sha)` and `specific_model_path=`, which is what `fetch_model` and `load_embedder` do. Its vectors match `sentence-transformers` to 2e-7. `fastembed` is the candidate; the runtime that ships is the one #3's cold-start check records.

One finding for #3: `all-MiniLM-L6-v2` truncates input at 256 word pieces, which was about 900 to 1,200 characters in the probe. With `max_characters: 2000` the second half of a full chunk is not represented in its vector, though the keyword leg still covers it. The default stays at the issue's 2000. When #3 selects a model it updates #4's settings, as #3's scope already requires, and `DEFAULT_MAX_CHARACTERS` follows that value.

Not yet exercised: LanceDB's `create_index(config=FTS())` form (the probed `create_fts_index` is deprecated), the layout of the zip that `upload-artifact` produces from a directory, and timings on a hosted runner.

## 5. Alternatives considered

- **Do nothing.** Text search stays the only path. That is the correct outcome if #3 says so, and the plan is then not implemented.
- **Commit the index to Git.** Rejected by the issue: binary diffs and merge conflicts.
- **Build the commit that triggered the run and guard publication with an "is this still the head" check.** This loses the newest commit when runs are created out of order and the older run takes the single waiting slot: the newer run is cancelled and the older one refuses to publish. Building the head at job start has no such case and needs no guard.
- **`cancel-in-progress: true`.** An out-of-order older run would cancel the newer one in progress.
- **Compatibility in the cache key.** It would need a second command to compute the key before the toolkit runs and a second definition of compatibility in YAML. The manifest check is already required for pulled indexes.
- **Use the previous artifact instead of a cache as incremental state.** One mechanism fewer, but the issue names the cache and sets its timing target on it. Not adopted.
- **A fixed GitHub Release asset.** Durable and constant in size, but replacing an asset is delete-then-upload, and `gh release upload --clobber` documents that a failed upload loses the original. That breaks "preserve the last successful artifact on failure", and needs `contents: write`.
- **Package the model inside each artifact.** Self-contained, but adds about 90 MB to every upload and to the storage allowance. Pre-provisioning at `pull` satisfies the same requirement.
- **A pluggable engine interface with several implementations.** Speculative. One module with one implementation gives #3 a single place to change.
- **`pull` falls back to an older readable artifact.** Pruning leaves at most one older artifact, so the fallback would hold for one push. A stated upgrade order is simpler and honest.
- **Fail the build on an invalid document.** One bad file, common in an imported repository, would block indexing for everyone while the skills keep working around it. Leaving it out and reporting it matches the skills and #5.

## 6. Compatibility

- **Configuration.** Adds optional `embedding.model` and `chunking.max_characters` to `.knowledge/config.yaml` schema version 1. Existing configurations are unaffected. `embedding.model` is required only by `agent-knowledge-base build`.
- **CLI.** Adds `agent-knowledge-base build`, `agent-knowledge-base pull`, and the indexed path of `agent-knowledge-base search`, plus the global `--cache-dir`. New surface; nothing is renamed.
- **Index format.** `INDEX_FORMAT` starts at 1. The manifest fields and the row schema are a wire shape between a builder and a reader of possibly different toolkit versions; a reader rejects a format, engine version, or model it cannot read and reports the toolkit version to install. Upgrade order: readers first, then the workflow pin, whenever a release changes any of the three. Release notes must say when one does, in `CHANGELOG.md` (#1) and the upgrade section of `docs/setup.md`.
- **Workflow.** New public entry point `knowledge-index.yml` with no secrets and no inputs. Callers must grant `contents: read` and `actions: write`. Consumers pin a commit SHA.
- **Skill.** `knowledge-search` gains an optional reference. Behaviour without `agent-knowledge-base` is unchanged.
- **Versioning.** One Git commit of the blueprint carries the workflow and the package it installs, so they cannot drift. #1 owns release numbering and `CHANGELOG.md`; `docs/setup.md` owns the upgrade steps; #5 writes no `docs/upgrading.md`.

## 7. Cross-cutting

- **Security.** The build job has a read-only token and treats documents as data. `pull` and `prune` consider only artifacts produced by runs on the default branch of the repository itself. The write permission is confined to the prune job, which runs no customer content. Zip extraction uses `zipfile`, which strips absolute paths and `..` components. Anyone who can download an index can read its content; the knowledge repository is the permission boundary and a project filter is only relevance.
- **Observability.** The build report in the job summary and in `--report`; `logging` for progress; rejection reasons on `pull`; `limitation` on `search`.
- **Running cost.** Runner minutes for one clean build per toolkit upgrade or cache loss; storage of two artifacts; cache entries that GitHub evicts on its own.
- **Concurrency and ordering.** Serialized by the concurrency group; correctness does not depend on which cache entry is restored. Local commands swap directories by rename.
- **Platforms.** Build runs on hosted Linux. `pull` and `search` run wherever the selected engine publishes wheels; the documentation lists the gaps for the selected engine.

## 8. Test plan

Tests follow `test-conventions`: one class per file, table-driven cases, real Git repositories under `tmp_path`, the real engine, HTTP doubled at the transport with `pytest-httpx`. Helpers come first:

- **Fixture `knowledge_repo`.** Builds a real Git repository with a configuration and documents, and offers `commit(changes)`. It uses the repository builder in the shared `tests/kit.py` from #5.
- **`RecordingEmbedder`** in `tests/index/kit.py`. A deterministic in-memory embedder (token-hash vectors) that records the texts it was given. It stands in for the model download only; the engine is real.
- **Fixture `artifact_api`.** Registers GitHub's artifact list and zip-redirect responses, built from real archives produced by `build`.

| Scenario | Test | Level |
| --- | --- | --- |
| S1 | After a commit changing three of twenty documents, the embedder recorded only chunks of those three, and the report counts match | build + real engine |
| S2 | Parametrized delete and rename: old path absent from `indexed_files` and from search; new path present | build + real engine |
| S3, S4 | Parametrized over each identity field and "no manifest": the report's cache state and reasons; every document embedded | build |
| S5 | Invalid status and non-UTF-8 file: the build succeeds, the report and manifest list both, and search returns neither; a corrected commit indexes them. Invalid configuration: the error names the field, and the installed index and manifest are byte-identical afterwards | build |
| S7 | An embedder that raises on the Nth call: installed index still answers the earlier query; no work directory is mistaken for an index on the next run | build |
| S8 | Two builds of the same commit in separate cache directories, one from a checkout with CRLF conversion enabled: equal identities and equal row projections | build |
| S9 | Table of Markdown inputs to expected `(header, start_line, end_line, text)` lists, one row per rule and one for the oversized block **[engine]** | `chunk_markdown` |
| S10 | Rows for documents with and without frontmatter, compared whole | sources + engine |
| S11, S12 | Parametrized over project, status, type, path prefix: result set equals the expected paths when better-scoring excluded chunks exist and `limit` equals the number of matches **[engine]** | engine |
| S13 | A term present only in tags returns the document **[engine]** | engine |
| S14 | Pull from `artifact_api`, then search with the transport closed: results returned, embedder recorded one text (the query) | distribution + query |
| S15, S16, S17 | Parametrized archives: wrong repository, unknown format, unreadable engine, unsupported model, each rejected with its reason and the installed index byte-identical afterwards; no artifact prints recovery text; `--from` installs a valid archive | distribution |
| S24 | The artifact list holds a newer artifact from another branch and one from a fork: the newest default-branch artifact is installed | distribution |
| Model revision | A manifest recording revision R with a reader whose table pins R′: `pull` fetches R and `search` loads R | distribution + query |
| Damaged cache | A prior index whose rows disagree with its own manifest: the build ends with a correct index and reports `incompatible` | build |
| S18 | Two repositories in one cache directory: each search returns only its own paths | build + query |
| S20, S21, S22, S23 | Parametrized checkout states to the whole expected JSON: stale with dropped hits, unknown commit, settings changed, missing index | query |
| Format guard | `INDEX_FORMAT` maps to the digest of the row schema | manifest |
| Artifact name | The workflow file and `distribution.py` use the same name | static |
| Real model | Marked `model`: `fetch_model` then `load_embedder` offline yields the recorded dimensions; a second fetch downloads nothing **[engine]** | engine, in CI with network |

The workflow is checked statically with `actionlint` and proven by the live runs in section 10. S6, S19, S25, and the prune half of S24 can only be proven live.

## 9. Design validation

Method: design walkthrough against the sources cited, plus probes executed during planning. No product code exists, so nothing below is a runtime pass of this design. Executed evidence is limited to the engine and embedding probes in 4.12 and the documentation checks.

| Scenario | Expected outcome | Trace | Verdict | Check still needed |
| --- | --- | --- | --- | --- |
| S1, S2 | Only changed files re-embedded; removed paths gone | 4.7 steps 3–4. LanceDB delete and add were visible in both legs at once (probe) | Supported | Tests S1, S2 on the selected engine |
| S3 | Clean build on cache miss | Cache miss leaves no manifest; 4.7 step 2 starts empty. Cache eviction after 7 days (GitHub docs) | Supported | Live: delete caches, re-run |
| S4 | Clean build, reason named | `identity_differences` covers every field the issue lists | Supported | Test S4 |
| S5 | Invalid document left out and reported; on an invalid configuration nothing is published and the last artifact is kept | Invalid documents never reach the engine. On a configuration error the build exits non-zero before upload; cache post step skips on failure; artifacts are immutable and pruning runs only after a successful build | Supported | Live: push an invalid document, then an invalid configuration |
| S5, crash after upload, before prune | Newest artifact is valid; extra old ones remain | Prune is idempotent on the next run | Supported | None |
| S6 | No older content published after newer | Job checks out the default branch head at start; one job runs at a time (GitHub concurrency docs); the last-created run is never displaced from the waiting slot, and it starts after the last push | Supported | Live: re-run an old run; confirm its manifest names the current head |
| S6, cancelled mid-upload | No partial artifact served | An artifact is finalized by the upload action or absent | Unconfirmed, non-blocking | Live: cancel during upload, then `pull` |
| S7 | Installed index intact | Work-directory copy and rename, 4.7 steps 2 and 5. Process death leaves only a stray work directory, which the next build deletes before starting | Supported | Test S7 |
| S8 | Same rows locally and hosted | Blob bytes, not working tree (4.3); pinned model revision; same engine version through the identity | Supported for content. Vector equality across CPU types is not claimed | Live comparison of row projections |
| S9 | Chunk rules | `markdown-it-py` block tokens with line maps | Supported by the CommonMark token model; not probed | Test S9 |
| S11–S13 | Excluded records never returned | Prefilter in both legs (LanceDB probe: 500 of 500 with a filter and a large limit; sqlite-vec probe equivalent) | Supported for both build candidates. Deficient for QMD | Tests S11–S13 on the selected engine |
| S14 | Under two seconds, offline, no document embedding | Import, open, and first hybrid query 0.4–1.5 s (probe); model load and query embedding 0.23 s (probe); model fetched at `pull` | Supported on probe hardware | Measure on the reference corpus; report download time separately |
| S15–S17 | Rejection leaves the installed index alone | Extraction to a sibling directory; swap only after `read_problems` is empty | Supported | Tests |
| S16, reader older than writer | Rejected with the version to install | `engine.can_read`, `index_format`, supported model. LanceDB documents that older readers may not read newer files | Supported | Test with a manifest from a newer engine version |
| Builder and reader on different toolkit commits | Same model revision on both sides | Reader fetches and loads the manifest's revision from a directory keyed by revision (4.2) | Supported | Test "Model revision" |
| Pin moved without a version bump | Clean build | Toolkit revision is `job.workflow_sha` in the identity (4.6) | Supported | Test S4 row for toolkit revision |
| Old run re-run after a pin change | Current content, built by the old pin, corrected by the next run | Re-runs keep the original caller file (GitHub re-run docs); manifest records the toolkit revision used | Supported as a stated limitation | None |
| S24 | Same-name artifact from another branch is ignored | `workflow_run.head_branch` and `head_repository_id` are in the list response (REST docs) | Supported | Test S24; live prune check |
| S25 | Two newest kept; in-flight download survives | Prune runs only after a successful build and keeps the previous artifact. Behaviour of a download whose artifact is deleted mid-stream is not documented, which is why one is kept | Supported | Live: three builds, then list artifacts; `pull` during prune |
| Damaged cache | Later runs recover | One clean pass after a failed verification (4.7 step 4) | Supported | Test "Damaged cache" |
| Event without a repository object | Job fails instead of building the wrong commit | Guard before checkout (4.10 step 2) | Supported | `actionlint`; live manual run |
| S18 | Separate artifacts, caches, directories | Artifacts and caches are per repository on GitHub; local path includes owner and repository; manifest source check | Supported | Live with two repositories |
| S19 | A private caller can use the public workflow | GitHub docs on reusable workflow access; `job.workflow_sha` and `job.workflow_repository` in the contexts reference | Supported by documentation | Live: a private caller |
| S20–S23 | Freshness states | `git diff --name-status` between two commits; unknown commit fails `rev-parse` | Supported | Tests |
| Incremental build under 45 s | Target met | Estimated 35–45 s: two checkouts, environment and cache restores, about 5 s of build, upload, cache save | Unconfirmed, non-blocking. The issue calls the threshold a proposed target | Measure; if missed, report the breakdown and ask before changing the design |
| `github.event.repository.default_branch` on `workflow_dispatch` | Present | The event payload carries the repository object. If it were absent the guard fails the job | Unconfirmed, non-blocking | First live manual run |
| Archive layout | `manifest.json` at the zip root, dotfiles included | `include-hidden-files: true`; root layout for a directory path is not stated in the action's README | Unconfirmed, non-blocking: `read_problems` rejects an archive without a root manifest | First live run, then `pull` |

Remaining assumptions: the hosted-runner timings, and the unconfirmed rows above. None affects correctness: each fails visibly on the first live run.

## 10. Definition of done

Every automated check below runs through a recipe in the root `justfile` ([README.md](README.md), "One entry point for checks"). Where a raw command is shown, it is the content of the recipe named with it.

Automated, from the repository root:

- `just check` → lint, format check, and all tests pass, in random order. This milestone adds its tests to #5's `check` recipe and its environment; it defines no second way to run them.
- `just test-model` (`pytest -m model`, a recipe added here and kept out of `just ci`) → passes in CI with network access.
- `just workflow-check` (`actionlint`, from #5) → no findings, now covering `knowledge-index.yml`.

Live, in a private test knowledge repository holding the 1,000-document corpus from `benchmarks/corpus.py`. Each result is posted on #4 with the job-summary report: corpus size, runner CPU count and image, model revision, cache state, timings.

- [ ] **Incremental build.** Change 1 to 5 documents with a compatible cache: the job completes in under 45 seconds including restore and publication; the report shows only those documents embedded; a deleted document's text no longer appears in search after `pull`.
- [ ] **Startup.** After `pull`, with the network disabled, a fresh process completes the first hybrid query in under 2 seconds. Download time is reported separately.
- [ ] **Reproducibility.** The same commit built locally and on the runner yields equal build identities and equal row projections. Both timing sets are recorded.
- [ ] **Recovery and isolation.** Cache deleted → clean build succeeds. Invalid document pushed → the run succeeds and reports it. Invalid configuration pushed → run fails, `pull` still returns the previous index, and search reports staleness. Model entry changed → clean build with the reason reported. An old run re-run → its artifact's manifest names the current head. An archive from a second repository → rejected by `pull`. An artifact of the same name uploaded from another branch → ignored by `pull` and by the prune job. After three builds only the two newest trusted artifacts remain. `git log --all --diff-filter=A --name-only` in the knowledge repository shows no index, model, or archive files.
- [ ] **Private caller.** A private knowledge repository runs the workflow; `pull` succeeds with a fine-grained token limited to "Actions: read" and "Metadata: read". `docs/search-index.md` states the token permissions, the recovery path, and the customer-managed CI steps.
- [ ] **Retention decision** recorded on #4 with the measured artifact size, download time, and recovery time.

Pull request rules: the repository defines none, so open the PR as a draft and mark it ready only after the author has reviewed it. Approval of this plan is not evidence that implementation or testing is complete.

## Implementation Prompt

Implement issue #4, "Milestone 4: Prebuilt search index with incremental CI builds", in `alex-zaikman/agent-knowledge-base`, following the plan above. Work on a branch and open a draft pull request.

**Step 0. Gate.** Confirm #5 has landed: `src/agent_knowledge_base/` with `cli.py`, `config.py`, `document.py`, `connection.py`, and `agent-knowledge-base search`. If it has not, stop and report that, because this milestone extends that package. Then read issue #3. If it does not record a decision that milestone 4 goes ahead, with the engine and the embedding model named, stop and report that. Do not choose an engine yourself. If #3 adopted an engine with its own chunker or index store (for example QMD), stop after step 1 and report which **[engine]** steps need re-planning.

**Step 1. Review this plan against the repository as it is now.** Earlier milestones may have landed and may differ from what the plan assumes. Before writing code:

- Read the current `README.md`, any `AGENTS.md`, the `code-conventions` and `test-conventions` skills, issues #1, #3, #4, #5, and the plans in this directory.
- Read `pyproject.toml`, `src/agent_knowledge_base/` (`cli.py`, `config.py`, `document.py`, `sections.py`, `git.py`, `settings.py`), the CI workflow, and `agent-knowledge-base search` as #5 built them. Extend them.
- If `eval/retrieval/` from #3 exists, read the selected arm and its chunking. Reuse the measured settings and move code into the package; do not write it a second time. Never create a second configuration loader, frontmatter parser, Git helper, or `search` command.
- Check how the shipped `knowledge-search` skill validates configuration, names its cache directory, applies project and status filters, and builds citations. The index query must apply the same filter meaning, and the skill must accept the `embedding` and `chunking` settings.
- Check where #1 put its starter templates and place the caller template beside them.
- Adjust the plan where the repository differs, and write down what you changed and why in the pull request description before implementing.

**Step 2. Confirm the unexercised capabilities** with the versions you will pin, in an isolated environment, and show the output:

- On the engine #3 selected: create the keyword index with the non-deprecated call; run a filtered hybrid query and confirm that no excluded row is returned when the limit exceeds the number of matching rows; delete and re-add a file's rows and confirm both legs reflect it without a rebuild; archive the index, extract it on another OS or architecture, and query it.
- On the model #3 selected: download the pinned revision, load it offline, and time a cold first query in a fresh process.
- `markdown-it-py`: confirm top-level tokens carry line maps and that a `#` line inside backtick and tilde fences is not a heading token.

Pin the verified versions in `pyproject.toml`. Record them in the pull request.

**What to build, and why it is shaped this way**

- The outcome is a disposable index of one commit, built incrementally in CI, kept out of Git, downloaded and queried in under two seconds, with Git as the authority.
- A build is a reconciliation between the index's `(path, SHA-256)` set and the commit's set. It reads committed blobs, never the working tree. The workflow builds the default-branch head at job start under a serializing concurrency group. Do not replace this with a check next to the publish step, a timestamp comparison, or `cancel-in-progress: true`.
- The manifest is the only compatibility authority, through `identity_differences` (builder) and `read_problems` (reader). Do not encode compatibility in cache keys, file names, or workflow expressions. The build identity carries the toolkit revision (`job.workflow_sha` in CI), not only the package version. A reader loads the model revision the manifest records, never the one in its own table.
- `pull` and the prune job consider only artifacts from runs on the default branch of the repository itself. `pull` installs the newest such artifact or fails with the recovery path; it does not fall back to older artifacts.
- `agent_knowledge_base/index/engine.py` is the only module that imports the engine and the embedding runtime and the only place the supported model and its pinned revision are defined. Its surface is document-level. No plugin registry.
- Filters (`project`, `statuses`, `types`, `path_prefix`) are applied inside both retrieval legs before fusion. An excluded record must never be returned.
- The installed index is replaced only by a rename of a fully verified directory, in `build` and in `pull`.

**Non-goals.** Choosing the engine or model; `init`, `publish`, `mcp`, connection-file resolution, and the text-search path of `search` (#5); S3 or R2 mirroring; indexing publication branches or uncommitted files; other hosts' artifact stores; GitHub Enterprise Server; a scheduled rebuild.

**Files.** As listed in section 4.1: the shared package files (extend), `src/agent_knowledge_base/index/{settings,location,sources,chunking,engine,manifest,build,distribution,query}.py`, `.github/workflows/knowledge-index.yml`, the blueprint CI workflow, the caller template `knowledge.yml`, the `knowledge-search` index reference, `docs/search-index.md`, `benchmarks/corpus.py`, and the tests in section 8 with the `knowledge_repo` fixture, `RecordingEmbedder`, and the `artifact_api` fixture built first.

**Scenarios to satisfy.** S1–S25 in section 3, each with the test or live check named in sections 8 and 10. The design was validated by walkthrough and by engine and embedding probes only; nothing has been run end to end. These remain for you to prove:

- Hosted-runner timings for the 45-second incremental build and the two-second first query. They are proposed targets. If one is missed, report the measured breakdown and ask before changing the design.
- `github.event.repository.default_branch` is present on a manual run.
- A run cancelled during upload leaves no artifact that `pull` would install.
- The uploaded zip has `manifest.json` at its root and includes any dotfiles the engine writes.
- A `pull` in flight while the prune job deletes older artifacts completes.
- A private knowledge repository can call the workflow.
- Row equality between a local and a hosted build of the same commit.

Creating the private test knowledge repository changes the user's GitHub account. Ask the user first.

**Non-negotiables**

- Solve the cause at the level described above, not with a guard beside a symptom.
- One source of truth per value: artifact name, index format, cache layout, default chunk size, model specification, state vocabularies (`IndexState`, `Freshness`). No magic strings or numbers.
- Follow `code-conventions` and `test-conventions`: typed Python 3.11+, no code in `__init__.py`, no `print`, configuration through one typed settings object, real Git repositories and the real engine in tests, HTTP doubled at the transport, no patching of repository-owned names, no sleeps.
- Implement the test plan in section 8 as written. Do not weaken an assertion or skip a test to get a green run.
- Write no index, model, or archive file into any repository.

**Definition of done.** Every item in section 10: the three automated recipes, the six live checks, and the draft pull request rule. For each, paste the command and its output, or the run URL and the job-summary report, as evidence. Do not state that a check passed without showing it. Post the measurements and the retention decision on #4.
