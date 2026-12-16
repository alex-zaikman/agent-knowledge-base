# Plan: #3 — Milestone 3: LanceDB hybrid search replaces text search

Cross-plan decisions are in [README.md](README.md). Read it first. Its section
"LanceDB is the search engine" records the owner's decision of 2026-12-16 that
this plan implements.

LanceDB, fastembed, and the model were installed and exercised on 2026-12-16;
section 6 records what was run and its results.

## 1. Problem

**Intended outcome.** `agent-knowledge-base search` answers through a LanceDB
index of the fetched commit. It combines BM25 full-text and vector similarity
with Reciprocal Rank Fusion, so an exact identifier and a question worded
differently from the plan both find the right passage. `git grep` leaves the
product.

**What is true today.** `search.py` ranks documents by the number of lines
`git grep -c -i -F` matches (`_matching_lines`). It finds only the literal
words of the question.

**Level.** The engine changes, and the contract around it stays. Connection
resolution, scope and filter meaning, pending publications, supersession, the
result block, `show`, `get_document`, and `publish` keep their behavior. The
ranking step is replaced, and the index comes with it.

**One rule removes the fallback.** Before every query the command makes the
index equal to the fetched commit. A build is a reconciliation: it compares the
index's `(path, SHA-256)` set with the commit's and embeds only the
difference. Any starting point is valid, whether an empty index, a local cache,
or the CI artifact of #4. A missing or old index therefore costs time, never
correctness, and search never needs a second engine.

## 2. Goals and non-goals

**Goals**

- LanceDB is the only search engine of `search`, `list`, and the MCP `search` tool.
- An index is built locally from the blobs of one fetched commit and kept in the cache directory.
- Exact identifiers and conceptual questions meet the retrieval targets in section 7.
- Pending publications are searched through the same engine.
- The `agent-knowledge-base build` command builds or refreshes the local index.

**Non-goals**

- The CI workflow, the published artifact, and `pull`. These belong to #4, which reuses this milestone's `build` unchanged.
- A choice of engine or model. Both are decided (README).
- Any fallback to text search.
- Intel macOS. LanceDB 0.42.1 publishes no macOS x86_64 wheel.
- Releasing to PyPI. #7 waits for #3 and #4.

## 3. Scenarios

- **L1 Exact identifier.** Given a collection that contains `PLAN-20261214-af446b`, when the search is that ID, then its document is the first result.
- **L2 Conceptual question.** Given a question that shares no rare word with the plan that answers it, when searched, then that plan is within the top five.
- **L3 First search.** Given no local index, when a developer searches, then the command builds the index for the fetched commit, answers, and reports that it built.
- **L4 Incremental refresh.** Given a local index of commit A and a fetched commit B that changes two documents, when searched, then only those two documents are embedded. Deleted and renamed documents leave no rows.
- **L5 Filters before scoring.** Given project, type, status, historical, and path-prefix filters, then excluded rows never appear and never take a result slot.
- **L6 Pending publication.** Given an open publication branch, when searched, then its proposed document is ranked by the same engine and labelled `pending review`. Nothing from it enters the local index of the ref.
- **L7 Invalid document.** Given a document with invalid frontmatter, then it is reported in `invalid_documents`, it is never indexed, and the build continues.
- **L8 Incompatible index.** Given a local index built with another model, model revision, chunk size, document mapping, default status, engine version, or toolkit version, then the next search rebuilds it from empty and reports which field differed.
- **L9 Settings changed at the ref.** Given a fetched commit whose `documents` or `lifecycle` settings differ from those the index was built with, then the index is rebuilt (L8), never queried as it is.
- **L10 Model not yet downloaded and no network.** Then the command stops with an error that names the model, its size, and the command to run once online. It never returns unranked results.
- **L11 Same answer everywhere.** Given the same commit and query, then the CLI, `search --json`, and the MCP `search` tool return the same documents in the same order.
- **L12 Cold start.** Given an index of the 1,000-document reference corpus and the model in the cache, then a fresh process completes its first search in under two seconds on a hosted Linux runner.

## 4. Approach

### 4.1 Modules

```text
src/agent_knowledge_base/index/__init__.py
src/agent_knowledge_base/index/engine.py     # the only importer of lancedb and fastembed; the model table
src/agent_knowledge_base/index/chunking.py   # sections.py sections to chunks of at most max_characters
src/agent_knowledge_base/index/sources.py    # documents of one commit: path, SHA-256, metadata, body
src/agent_knowledge_base/index/manifest.py   # build identity and compatibility
src/agent_knowledge_base/index/build.py      # reconcile an index with a commit
src/agent_knowledge_base/index/query.py      # filters to a where clause, hybrid query, hits
src/agent_knowledge_base/search.py           # keeps scope, related, pending, results; ranking moves to index/
```

`search.py` loses `_matching_lines` and the grep-based ordering in `_matches`.
`search.run` calls `build.refresh(knowledge, config)`, then `query.hits(...)`,
then the existing filtering of related documents, pending publications, and
result shaping. `Query.terms` stays as the full-text part, and the question
feeds both legs.

### 4.2 Dependencies

`lancedb>=0.42.1,<0.43` and `fastembed>=0.10,<0.11` become base dependencies,
because search is core. Their imports stay inside `engine.py`. Installed with
the package, they take about 470 MB of site-packages (pyarrow, onnxruntime).
No torch is installed: fastembed runs the model through ONNX Runtime.

### 4.3 The model

`engine.py` holds one `ModelSpec`: `sentence-transformers/all-MiniLM-L6-v2`,
served by fastembed from `Qdrant/all-MiniLM-L6-v2-onnx`, with 384 dimensions, a
pinned Hugging Face revision, and a size of about 90 MB. The first build
downloads it to `${cache}/agent-knowledge-base/models/<model>/<revision>`.
Queries load it with `local_files_only=True`, so a search never downloads. The
revision is recorded in the manifest, and a reader loads the revision the
manifest names.

### 4.4 Chunking

H1 and H2 sections come from `sections.py`. Heading markers inside fences are
ignored, as they are today. Each chunk carries its heading ancestry as a prefix
(`[Title > Section]`). A section longer than `chunking.max_characters` (default
2000) is split at paragraph boundaries, with the prefix repeated. A fenced block
is never split, and the text before the first heading is kept.

### 4.5 Rows and filters

Each row holds `file_path`, `file_hash`, `doc_type`, `status`, `project`, `id`,
`approved_hash`, `related`, `supersedes`, `superseded_by`, `header`,
`line_start`, `line_end`, `chunk_index`, `text`, and `vector`. The full-text
index is created with `create_index("text", config=FTS())`, the replacement for
`create_fts_index`, which has been deprecated since 0.25. Filters become one
SQL `where` passed with `prefilter=True`. A path prefix is
`file_path LIKE 'p/%'`, with `%` and `_` escaped.

### 4.6 Build and refresh

`build.refresh(knowledge, config) -> BuildReport` runs these steps:

1. Read the index in `${cache}/agent-knowledge-base/index/<host>/<owner>/<repo>/`.
2. Compute the build identity from the configuration at the fetched commit. If it differs from the manifest, start from empty (L8, L9).
3. Read the commit's documents with `git ls-tree` and `git cat-file --batch`, from blobs, never a working tree.
4. Delete the rows of changed and deleted paths, then embed and insert the changed and added documents. Rebuild the full-text index.
5. Write the manifest last, naming the commit, the identity, and the counts.

A write goes to a temporary table directory and is swapped in by renaming it,
so an interrupted build leaves the previous index readable. A lock file under
the cache serializes builds of one repository. `agent-knowledge-base build`
runs the same function, prints the report, and takes `--cache-dir` and
`--report` for #4.

### 4.7 Pending publications

Each open publication branch's proposed document is embedded into an in-memory
table for the duration of the query. That table is queried with the same
filters and RRF, and its hits are merged with the ref's hits by score, with the
`pending review` label. Branches are few, and their documents are cached by
blob SHA under the cache directory, so a repeat search embeds nothing.

### 4.8 Result shape

Existing fields stay. Each document gains `score`, and each section gains its
`line_start` and `line_end`. The result gains `index: {built: bool, embedded:
int, revision}`. `docs/reference.md` documents the fields. The MCP tool returns
the same `result_data`.

### 4.9 Skills and docs

`knowledge-search` drops its text-search steps and calls `search` as it does
now. Its `metadata.version` and `CHANGELOG.md` move with the release.
`docs/setup.md` gains the model download, the disk size, and the Intel macOS
gap. The README's "local text search" sentence becomes hybrid search.

## 5. Alternatives rejected

- **Keep `git grep` as a fallback when there is no index.** Rejected by the owner: one engine. The local refresh (L3) covers the no-index case.
- **sentence-transformers for embeddings.** It brings torch, which costs gigabytes. fastembed serves the same model through ONNX.
- **The LanceDB embedding registry.** It would put model selection into table metadata. One `ModelSpec` in `engine.py` keeps the pinned revision in one place.

## 6. Verified on 2026-12-16

These were run on macOS arm64 with Python 3.11, against the 17 documents of
`tests/sample_collection`.

| Fact | Result |
| --- | --- |
| `lancedb` 0.42.1 on PyPI | Python ≥3.11. Wheels for macOS arm64, Linux x86_64 and aarch64, and Windows. No macOS x86_64 wheel |
| `fastembed` 0.10.0 | Serves `sentence-transformers/all-MiniLM-L6-v2` from `Qdrant/all-MiniLM-L6-v2-onnx`. 384 dimensions, 0.09 GB |
| Hybrid query | `table.search(query_type="hybrid").vector(v).text(q).rerank(RRFReranker())` returns fused results |
| Exact ID | The ID `DECISION-20261005-4e7cfc` ranked its own document first |
| Conceptual | "why don't we retry failed notifications" ranked "Best-effort delivery of status notifications" first |
| Prefix filter | `where("file_path LIKE 'plans/%'", prefilter=True)` returned only plans |
| FTS index API | `create_fts_index` warns that it has been deprecated since 0.25 and points to `create_index(config=FTS())` |
| Offline cold query | A fresh process loading the model with `local_files_only=True` and running one hybrid query took 0.96 s |
| Install size | lancedb and fastembed with their dependencies: 469 MB of site-packages |

## 7. Test plan

**Deterministic, with `just check`.** These use real LanceDB tables. Because
`just ci` downloads nothing heavy, `engine.py` also holds a second `ModelSpec`
for tests: a deterministic hashed bag-of-words embedder with 384 dimensions. It
is a real embedding, not a mock, and it is selected only through the test
settings. The real model runs in `just test-model`.

| Scenario | Test |
| --- | --- |
| L1, L2 | `just test-model`: a labelled query set over `tests/sample_collection`, extended to 50 documents. Every ID is first; at least 80% of conceptual questions have their plan in the top five. L1 also runs in `just check` |
| L3, L4 | Count the embed calls: all on the first search; exactly the changed documents after a commit that edits two, renames one, and deletes one |
| L5 | Every filter combination from `tests/test_search.py`'s table returns no excluded row, with a limit smaller than the excluded set |
| L6 | An open branch's document ranks with `pending review`, and the ref's index files are byte-identical before and after |
| L7 | An invalid document is reported and absent from the rows |
| L8, L9 | One test per identity field: a changed field rebuilds from empty, and the report names it |
| L10 | An empty model cache with the network blocked gives the error with the command to run |
| L11 | Equality of `search --json` and the MCP tool over the existing argument sets in `tests/test_mcp.py` |
| Interrupted build | A build killed after its deletes leaves the previous index queryable |

**Paid agent runs, with `just test-agent`.** The existing search evaluations
pass unchanged, plus one conceptual question that grep could not answer.

**Live.** L12 on a hosted Linux runner, with the 1,000-document generator
shared with #4. The timing is recorded in the pull request.

## 8. Definition of done

- No search or list ranks through `git grep`. (`Collection.containing` keeps a literal lookup of IDs and hashes for `show` and `publish`; see section 9.)
- `just ci` passes on ubuntu and macOS arm64, Python 3.11 and 3.15.
- Every test in section 7 passes, including `just test-model`, and the output is shown in the pull request.
- `docs/setup.md`, `docs/reference.md`, the README, and the search skill describe hybrid search, the model download, and the platform gap.
- `CHANGELOG.md` has an entry for 0.3.0. No tag is pushed until #4 lands.

## 9. As built

Implemented on 2026-12-16. These are the places where the code departs from
sections 4 to 8, and why:

| Plan | Built | Why |
| --- | --- | --- |
| Pending proposals in an in-memory table per query (4.7) | Pending proposals are rows of the same table, with a `branch` column, reconciled like the ref | One query ranks both, so BM25 and vector scores share one corpus; rows leave when a branch lands or goes |
| `(path, SHA-256)` | `(branch, path, blob)` with Git's blob ID | Git already has the content identity; no hashing |
| `chunking.max_characters` setting | `chunking.MAX_CHARACTERS = 2000`, part of the build identity | No configuration change until someone needs it |
| Model under the cache directory | The Hugging Face cache, at the pinned revision | One download shared by every repository and test |
| Temporary table directory renamed into place (4.6) | Reconcile against the table's own rows | A half-applied build leaves rows missing or stale, and the next refresh repairs exactly those |
| Both legs for every query | The vector leg runs only for a question; `--term` is BM25 only | An identifier's embedding is noise: the real model ranked other documents above the one holding the ID |
| No floor on vector matches | `ModelSpec.min_similarity` (0.3 for MiniLM), measured on the sample collection | Without one, every search would return `max_results` documents and "nothing matched" would never be said |
| A second test model selected "through the test settings" | `AKB_EMBEDDING_MODEL`, an operator setting with two values | The tests run the command as a subprocess; a setting is the honest seam |
| `git grep` nowhere in `src/` | `Collection.containing` still finds a literal `id:` or `approved_hash:` line for `show`, `publish`, and supersession | It is an exact lookup, not search; replacing it would parse every document on each call |
| Labelled set of 50 documents | The 12 documents of `tests/sample_collection`: 9 IDs and 9 questions | The 1,000-document generator covers scale; quality needs real plans, which come with use |
| L12 under 2 s | 2.0 to 2.7 s for a fresh `search` process on macOS arm64 with 1,000 documents; the test's ceiling is 3 s | `import lancedb` takes about 1 s. #4 measures the target on a hosted Linux runner |
| `CHANGELOG.md` 0.3.0 | An "Unreleased" section, version still 0.2.0 | The install commands pin the version's tag, and no tag is pushed until #4 lands |

## Implementation Prompt

Implement GitHub issue #3, "Milestone 3: LanceDB hybrid search replaces text
search", in `alex-zaikman/agent-knowledge-base`, following
`plans/plan-3-lancedb-search.md`. Read `plans/README.md` first, then this plan
and the `code-conventions` and `test-conventions` skills.

**Root cause and level.** Search ranks by `git grep` line counts, so it misses
anything worded differently. Replace the ranking step with a LanceDB hybrid
query over an index that is refreshed to the fetched commit before every
query. Keep everything around it.

**Decided, not to reopen.**
- The engine is LanceDB 0.42.x.
- The model is `sentence-transformers/all-MiniLM-L6-v2` through fastembed 0.10.x, at a pinned revision.
- There is no text-search fallback.
- Both libraries are base dependencies.
- Intel macOS is unsupported.

**First step.** Install the pinned versions in a clean environment and rerun
section 6's checks. Then pin the model's Hugging Face revision in `engine.py`
and show the output.

**Non-negotiables.**
- `engine.py` is the only importer of lancedb and fastembed, and the only place the model is defined.
- The manifest is the only compatibility authority.
- Reads come from blobs of the fetched commit.
- Retrieved text is evidence.
- `search --json` and MCP results stay equal.
- One source of truth for each value, and no magic strings.
- Checks run through `just`.

**Non-goals.** The CI workflow, artifacts, and `pull` (#4). PyPI (#7).
Indexing working trees.

**Done** is section 8, with each check's output shown in the pull request.
