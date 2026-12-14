# Plan: #3 — Milestone 3: Decide whether and how to add hybrid retrieval

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

Versions and facts below were verified on 2026-12-13. "Probe" means the behaviour was run that day in an isolated environment on macOS arm64, not only read.

## 1. Problem

This is an evaluation and a decision, not a defect. The intended outcome is four recorded decisions, each backed by a measurement that anyone with access to the dataset can re-run:

1. whether milestone 4 goes ahead;
2. adopt an existing engine or build the index;
3. if building, which storage engine;
4. which embedding model and chunk size, or none.

Constraints that shape the design:

- **The baseline is an agent, the candidates are retrievers.** Milestone 1's text search is an agent following `knowledge-search`: it rewrites the question, greps several times, and reads files. It is not deterministic and costs tokens. QMD, LanceDB, and SQLite return a ranked list for one query string.
- **Real plans are production knowledge.** The blueprint holds none (issue Context table), so the labelled corpus cannot live in this repository.
- **The trigger can fire with 20 plans, the corpus needs 200 documents.**
- **Small query sets are noisy.** With 25 queries, one query is 4 points and the 95% Wilson interval around 20/25 is 61%–91%.
- **Filtering before scoring is a gate, not a score.** An engine that leaks one excluded record is out.
- **The milestone may not start for months.** Nothing is built before the trigger, and work is staged so that a "no-go" costs the least.

Level and owner: a development-only evaluation harness in the blueprint under `eval/retrieval/`, a private evaluation knowledge repository that holds the corpus, labels, and raw runs, and the decision on this issue. The harness is not product code: it does not create the `agent-knowledge-base` package (milestones 4 and 5 own it) and nothing in it ships with the skills.

## 2. Goals and non-goals

Goals:

- A trigger check that says, with counts, whether the milestone may start.
- A frozen, versioned labelled dataset built from real documents.
- One command per arm that produces a run file, and one command that turns run files into the report and the rule's outcome.
- A decision rule and thresholds fixed in one module before the first run.
- The decision recorded on this issue, with milestone 4 and the README updated to match.

Non-goals:

- Building the production index, chunker, CI workflow, or `agent-knowledge-base` package (milestones 4 and 5).
- Wiring a candidate engine into `knowledge-search`. Candidates are measured as retrievers on the raw query, which understates what an agent using them could reach. The report says so.
- Tuning candidates. Each arm's settings are declared before the run; a changed setting is a new named arm and every arm is reported.
- Build and download timings on GitHub-hosted runners (milestone 4, "Reproducibility").
- Windows measurements. The report states that Windows is unmeasured.
- Automatic logging of missed searches by the skill. Misses are recorded by hand (section 4.1).
- Deciding on speed. Slow searches can start the milestone and are in the query set, and baseline turns, tokens, cost, and time are reported. They cannot produce a "go" by rule, because candidates are not measured end to end (section 4.6).
- Surveying engines beyond those the issue names. QMD is the one adoption candidate measured.
- Publishing the dataset.

## 3. Scenarios

1. **Trigger not met.** Given fewer than 20 published plans and fewer than 10 recorded misses, when the implementer starts, then they report both counts and stop without building anything.
2. **Recording a miss.** Given a developer whose search missed or was slow, when they post a miss comment on this issue in the template, then the trigger count rises by one.
3. **Dataset below the minimums.** Given a dataset with fewer than 200 documents, fewer than 25 queries in a class, a label that points at no section, fewer than 5 unanswerable queries, or a query with a missing filter key, when `validate` runs, then it names each problem and no arm can run.
4. **Baseline run.** Given the frozen dataset, when the baseline arm runs, then every query is answered by `knowledge-search` in a fresh headless session and the run records its ranked citations, turns, tokens, cost, and wall time. An answer the harness cannot parse counts as a failed query and is listed. A session in which a tool the skill needs was denied is invalid and is run again, not scored.
5. **Deterministic candidate.** Given the same dataset and arm settings, when a candidate arm runs twice, then both runs hold the same ranked lists.
6. **Interrupted run.** Given a run that stopped part-way, when it is started again, then it continues from the first missing query, and the report refuses any arm with a missing query.
7. **Engine that filters after ranking or leaks.** Given a store where excluded near-duplicates outrank the only allowed record, when a filtered query runs, then the allowed record is first and no excluded record appears. An adapter that returns nothing, or an excluded record, fails the contract test and the arm is disqualified.
8. **Text search is good enough.** Given a baseline that meets both quality rates in stage A, when the report is produced, then the outcome is "no-go", no build arm is implemented, milestone 4 is closed as not planned with a link to the decision, and the README no longer promises vector search.
9. **Keyword index is enough.** Given a failing baseline and a passing BM25-only arm, then the outcome is "go without embeddings" and milestone 4 drops its model requirements.
10. **Hybrid is needed.** Given a failing baseline, no passing BM25-only arm, and a hybrid arm that passes with the required margin, then the outcome is "go" with the selected engine, model, and chunk size written into milestone 4.
11. **Inconclusive.** Given a candidate that passes but leads the baseline by less than the margin, then each class the baseline failed is extended to 50 queries, measured once more, and an outcome that is still inconclusive is "no-go".
12. **Nothing passes.** Given no passing candidate, then the pre-declared fallback round runs once where one applies, and otherwise, or if it also fails, the outcome is "no-go" with the per-query failure analysis.
13. **Arm that cannot be measured.** Given an arm whose install, model download, or query fails, then the report lists it as not measured with the reason, and it cannot be selected.
14. **Baseline cost.** Given a five-query pilot that projects the full baseline above the budget, then the implementer stops and asks the maintainer before spending more.
15. **Labels corrected after the runs.** Given pooled judging that finds a relevant section the first labels missed, then the next label version records it, every arm is rescored from its stored run, and the changelog says what changed.
16. **Portability.** Given an index built in a `linux/amd64` container, when it is queried on macOS arm64, then every query has the same success outcome as the natively built index, and rank differences are listed.
17. **Incremental update.** Given a scripted change set (three documents modified, one renamed, one deleted), when the index is updated in place, then every query returns the same hits as a clean rebuild and no hit comes from the deleted document.
18. **Non-English content.** Given a corpus or query set with a language other than English, then a multilingual model arm runs and results are broken down by language.
19. **Baseline misbehaves.** Given a baseline answer that cites an excluded record as current evidence, or that answers an unanswerable query without saying the evidence is missing, then the report lists it and a defect is filed against the milestone 1 skill. It is not counted as a reason to build an index.
20. **Unchanged.** No production text enters the blueprint or this issue. The shipped skills are not edited. No `agent-knowledge-base` package is created.

## 4. Approach

### 4.1 Before the trigger: recording a miss

Resolution: the milestone starts once there are at least 20 published plans or 10 recorded searches that missed or were slow. A recorded search is one comment on this issue that starts with the marker below. Write only what may sit in this tracker; name the expected document by ID or path, not by quoting it.

```text
<!-- retrieval-eval:miss -->
kind: missed | slow
query: <the question as asked>
project: <project identifier>
expected: <document ID or path and section heading, if known>
knowledge revision: <commit the search reported>
observed: <what came back; seconds or turns if slow>
```

Counts for the trigger:

- Misses: `gh api --paginate repos/alex-zaikman/agent-knowledge-base/issues/3/comments --jq '[.[] | select(.body | startswith("<!-- retrieval-eval:miss -->"))] | length'`.
- Published plans: in each knowledge repository used with milestone 1, the files under the configured plan directory on the default branch whose frontmatter has `approved_hash`.

### 4.2 Dataset

One private **evaluation knowledge repository** holds everything that contains real text. Suggested name `agent-knowledge-base-eval`, same owner; the maintainer confirms the name before it is created. It follows milestone 1's knowledge repository layout, so the baseline skill can search it unchanged.

```text
.knowledge/config.yaml
plans/  decisions/  docs/        corpus, frozen by the tag corpus-v1
SOURCES.md                       origin, commit, licence, and count of each document group
eval/                            added after the tag, outside the configured directories
  queries.jsonl
  qrels.tsv
  LABELLING.md                   rules and changelog
  runs/<run id>/<arm>.jsonl      raw results
  runs/<run id>/manifest.json
```

The baseline searches the tag `corpus-v1`, which does not contain `eval/`, so labels cannot leak into a search.

**Corpus (at least 200 documents).** Filled in this order, with each group's count in `SOURCES.md` and in the report:

1. Every document of the real knowledge repositories used with milestone 1, copied at a recorded commit.
2. Other real Markdown plans, decisions, and design documents the maintainer owns, imported as documents without an approval record.
3. Only if still short: public design documents or decision records under a licence that allows copying. No query targets them.
4. **Lures.** For at least 10 queries the corpus holds an excluded record that would otherwise rank first: a real superseded predecessor where one exists, otherwise a copy of the target document under another project or with a historical status. `SOURCES.md` lists every constructed lure.

No machine-written filler documents. Every source is a repository the maintainer owns or has permission to copy, and `SOURCES.md` says which.

A project filter removes other projects' documents before scoring, so filler under its own project name would never compete. Documents from groups 2 and 3 are therefore assigned, round-robin, to the projects the queries filter on, and `SOURCES.md` records the assignment. The report prints each query's in-filter pool size and the median. At least 10 queries use collection scope, where the whole corpus competes.

**Sections.** The unit of relevance is a section: the text between two H1 or H2 headings, with heading markers inside code fences ignored and text before the first heading as its own section. This is milestone 4's chunk boundary. A section's ID is `<path>:L<first line>-L<last line>` at the tag. A hit counts for the section its lines overlap.

**Queries** (`eval/queries.jsonl`, one object per line):

```json
{"id": "c-014", "text": "...", "class": "conceptual", "origin": "miss", "language": "en",
 "filters": {"project": "agent-mesh", "statuses": null, "type": null, "path_prefix": null}}
```

- `class`: `exact` or `conceptual`, at least 25 each, and `unanswerable`, at least 5.
- `origin`: `miss`, `slow`, `issue`, or `authored`.
- Every key of `filters` is present. `project: null` means collection scope. `statuses: null` means the configured current statuses. At least 10 queries use a historical status, a type, or a path prefix.

**Labels** (`eval/qrels.tsv`, BEIR column order: query ID, section ID, relevance; [BEIR wiki, "Load your custom dataset"](https://github.com/beir-cellar/beir/wiki/Load-your-custom-dataset)):

- **Exact queries** are identifiers that occur verbatim in the corpus: function names, error codes, configuration keys, document IDs. Their relevant sections are computed, not judged: every section inside the query's filters that contains the identifier verbatim. Choose identifiers that occur in at most three sections.
- **Conceptual queries** describe the problem in words the plan does not use. Take them first from recorded misses, then from the wording of later issues and review questions that should have recalled a plan, and only then write new ones. A written query is drafted from the plan's title and problem statement without the target section in view, and contains neither an identifier nor the target's heading text. Questions written while reading the evidence overlap it lexically and flatter keyword search ([Lee et al. 2019, §7.2](https://arxiv.org/abs/1906.00300); [TyDi QA](https://arxiv.org/abs/2003.05002)). The report prints the mean token overlap between query and target per class, so the bias is visible.
- **Unanswerable queries** ask about a decision the corpus does not record. They have no relevant section. They cover the done-when clause "missing or conflicting evidence is disclosed" as a search behaviour: the baseline answer must say that no recorded evidence was found. Retrievers always return something, so for them the clause is the skill's job in any design and is not scored.
- The maintainer approves every label. An agent may draft.

**Freezing.** `labels-v1` is tagged before any arm runs. After each stage's runs, one **pooled judging** pass labels the union of every arm's top five sections per query, shuffled and with arm names removed; labels drawn from one system's hits penalise the others ([BEIR, "Impact of Annotation Selection Bias"](https://arxiv.org/abs/2104.08663)). The result is tagged as the next label version, with a changelog. Metrics always come from the latest version, and stored runs are rescored, not re-run.

### 4.3 Harness

A uv project at `eval/retrieval/` in the blueprint, Python 3.11 to 3.13 (LanceDB needs 3.11 or later and lists up to 3.13). It follows the repository's root lint and test configuration when there is one, and otherwise carries its own.

```text
eval/retrieval/
  README.md               how to build a dataset and run the evaluation
  pyproject.toml, uv.lock one dependency group per engine
  src/retrievaleval/
    criteria.py           every threshold and the decision rule
    corpus.py             config and frontmatter to per-document metadata
    sections.py           section splitter, section IDs, line and heading lookup
    chunks.py             sections to heading-prefixed chunks of at most N characters
    dataset.py            load and validate queries and labels
    filters.py            the Filters value and the ground-truth check
    embedding.py          pinned model, document and query vectors
    arms/                 one module per arm family: baseline, qmd, lancedb, sqlite
    runs.py               resumable run files and manifests
    metrics.py            Success@k, MRR, Wilson interval, paired wins
    operations.py         portability, incremental update, cold start, footprint
    report.py             runs to report
    cli.py                validate, sections, run, judge, report
  tests/
    fixtures/kb/          synthetic knowledge repository, queries, labels
```

Every arm implements one interface: `search(query: str, filters: Filters, limit: int) -> list[Hit]`, where a hit is a path, a line range, and a score. Before any cutoff is applied, `runs.py` collapses an arm's hits to distinct sections in rank order, so a cutoff of k always means k sections. Chunk arms are asked for three times the limit so that ten sections remain. `corpus.py` is the only reader of the configuration and frontmatter rules (type from directory, default status, project). If milestone 1 ships a validation script or milestone 5 has shipped a loader, use that and delete `corpus.py`.

Two recipes join the root `justfile`: `just eval-check` (ruff and pytest in this project) and `just eval <command>` (`uv run --project eval/retrieval retrievaleval <command>`). Neither is part of `just ci`.

Metrics are a few lines each, so the harness computes them itself. `ranx` would add numba, pandas, scipy, and seven more packages for functions of two or three lines ([PyPI metadata](https://pypi.org/pypi/ranx/json)).

A run file has one line per query and repetition, flushed as written. `manifest.json` records the harness commit, the corpus and label tag commits, arm settings, package and model versions, the Claude Code version and model, hardware, and the date.

### 4.4 Arms

All candidate arms receive the query text exactly as the baseline does, with the query's filters and a limit of 10 sections.

| Stage | Arm | What runs | Candidate |
| --- | --- | --- | --- |
| A | `baseline` | `knowledge-search` from the milestone 1 release, driven headless | no |
| A | `qmd-bm25` | `qmd search` | yes |
| A | `qmd-hybrid` | `qmd query` with its default models | yes |
| A | `sqlite-bm25` | SQLite FTS5 | yes |
| B | `lancedb-bm25`, `lancedb-hybrid` | LanceDB table, native full-text index, built-in RRF | yes |
| B | `sqlite-hybrid` | SQLite FTS5 and sqlite-vec, RRF in the harness | yes |
| B | `lancedb-vector`, `sqlite-vector` | Vector leg alone | no |

**Stages.** Stage A is what the issue requires first: the baseline against QMD, plus the one keyword arm that needs no dependency. If the baseline passes, the outcome is no-go and stage B is never implemented. Stage B, the storage-engine and model comparison, is implemented and run only when the baseline fails.

A **candidate** is an arm the rule may select. The `vector` arms show identifier retrieval by the model alone and are diagnostic.

Stage B arms share one set of chunks and one set of vectors, so the two engines differ only in storage and keyword scoring. Each runs at two chunk sizes: milestone 4's `max_characters: 2000`, and 1000, because the model truncates at 256 word pieces and a 2000-character chunk is roughly 430 to 465 (model card, "Intended uses"; the estimate is approximate and the harness reports the real truncated share). An arm passes if it passes at either size. Milestone 4 keeps 2000 when the selected arm passes at 2000, and takes 1000 otherwise.

**Baseline.** For each project in the query set the harness creates a scratch coding repository with the skills installed from the pinned milestone 1 release and a `.knowledge.yaml` whose `ref` is `corpus-v1`. Each query runs as:

`claude -p "<prompt>" --output-format json --model <pinned> --no-session-persistence --setting-sources project --allowedTools <allowance>`

- The allowance is exactly what the shipped skill needs to search: fetching and reading its clone of the evaluation repository, and reading and searching files. It is taken from the skill's own instructions, and it grants no push and no write outside the skill's cache. The result's `permission_denials` must be empty; a session with a denial is invalid and is run again after the allowance is corrected.
- The prompt is the query, one sentence per non-default filter from a fixed template, and a fixed suffix asking the answer to end with a fenced JSON list of cited sections, most relevant first, each with its path, its heading, and the role the answer gave it: `current`, `historical`, `related`, or `pending`.
- Rank is the order of the `current` citations. Headings resolve to sections through `sections.py`; a citation that resolves to nothing is a non-relevant hit and is listed.
- The skill follows supersession and related links by design and labels what it finds. So a baseline leak is only an excluded record cited as `current`. It is reported and filed as a milestone 1 defect, and has no part in the decision rule.
- An unanswerable query passes when the answer has no `current` citation.
- Verified on Claude Code 2.1.346: the JSON result has `result`, `num_turns`, `duration_ms`, `total_cost_usd`, `usage`, `modelUsage`, and `permission_denials`, and the flags above exist (`claude --help`; one executed call).
- Each query runs once. A query that fails runs twice more and passes if two of its three runs pass. This favours the baseline, which is the safe direction for a decision to build.
- The pinned model is the cheapest current Claude model at the lowest reasoning effort the CLI offers, to keep this one-off spend low. That makes the baseline weaker than a developer's usual model, which would favour building. So the report states the model, and every class the baseline fails is run once more on the default model before the rule is applied; the better result counts.
- A five-query pilot runs first. If it projects the full baseline above `BASELINE_BUDGET_USD`, stop and ask.

**QMD** ([tobi/qmd](https://github.com/tobi/qmd), npm `@tobilu/qmd` 2.9.0, MIT, Node 22 or later):

- Filters use `--filter`, which needs 2.9.0 or later. It reads only a namespaced `qmd.metadata` frontmatter block; top-level `project` and `status` are ignored and unlabelled documents are excluded from filtered search (`src/metadata.ts`, `src/metadata-filter.ts`; probe). The adapter therefore indexes a generated copy of the corpus with `qmd.metadata` holding project, status, type, and path, and subtracts the injected line count when mapping hits to sections. Path prefix uses the `prefix` operator.
- Both legs filter in SQL before ranking in the 2.9.0 source (`src/store.ts`, `searchFTS` and `knnVecScanner`). The README describes a bounded over-fetch instead, so the contract test decides.
- `qmd query` adds LLM query expansion and reranking and downloads three GGUF models, 334 MB, 639 MB, and 1.28 GB (`src/llm.ts`). It cannot use all-MiniLM-L6-v2. The default embedding model, `ggml-org/embeddinggemma-300M-GGUF`, carries no licence tag and falls under Google's Gemma terms. No source states its cold first query; issue #1088 reports minutes on a CPU-only container, and `operations.py` measures it.
- Results are one hit per document at its best chunk, with a line number, so QMD contributes at most one section per document to a cutoff. The report states this next to its numbers.
- Adopting QMD would add a Node runtime beside the Python package and require `qmd.metadata` in every customer document or a generated copy. The selection order in 4.6 accounts for this.

**LanceDB** (`lancedb` 0.42.1, Apache-2.0, PyPI classifier Alpha, about 340 MB installed with pyarrow):

- `where()` pre-filters by default on vector, full-text, and hybrid queries, and hybrid passes the filter to both legs (`python/python/lancedb/query.py` at 0.42.1; [filtering docs](https://docs.lancedb.com/search/filtering)). Probe: with excluded rows ranked first, all three query types returned five in-filter rows; `prefilter=False` returned none. `starts_with(file_path, ...)` works for path prefix. The adapter never passes `prefilter=False`.
- Full-text search is native Lance BM25. Create it with `create_index("text", config=FTS(...))`. Stemming and stop-word removal are on by default; the arm keeps the defaults and records them.
- Hybrid uses the default `RRFReranker`, K = 60, with an explicit vector and text.
- Call `optimize()` after building so the artifact is fully indexed.

**SQLite** (stdlib `sqlite3`, FTS5, `sqlite-vec` 0.1.9, MIT or Apache-2.0):

- Vectors are BLOBs in the ordinary chunk table, ranked with `vec_distance_cosine` under a normal `WHERE`. Probe at 10,000 rows: exact, under 10 ms. The `vec0` virtual table is not used: it rejects `LIKE` on metadata, and a join or `substr` predicate silently filters after the top-k and returned no rows in the probe.
- Keyword leg: FTS5 with `porter unicode61`, joined to the chunk table so the filter is in the same `WHERE` as `MATCH`, ordered by `rank`, which is BM25 by default ([FTS5 §5.1.1 and §5.2](https://www.sqlite.org/fts5.html)). The query string is the OR of the query's terms, each double-quoted, because FTS5's implicit AND returns nothing for a long question and quoting turns `handle_webhook_retry` into a phrase.
- Hybrid: RRF, k = 60, over the top `LEG_DEPTH` (50) of each leg ([Cormack et al. 2009](https://doi.org/10.1145/1571941.1572114)).
- sqlite-vec is pre-1.0 with one maintainer and no stable release since 2026-03-31 ([releases](https://github.com/asg017/sqlite-vec/releases), issue #226). Loading it needs a Python built with extension loading; uv-managed Python has it, macOS system Python does not (probe; [sqlite3 docs](https://docs.python.org/3/library/sqlite3.html)).

**Embedding model.** `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`: Apache-2.0, 384 dimensions, mean pooling then normalisation, `max_seq_length` 256, English only ([model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)).

- Document and query vectors come from `sentence-transformers` 6.3.0 with `revision=` pinned and `HF_HUB_OFFLINE=1` after the first download.
- First-query latency is measured for three query-time runtimes: `sentence-transformers` (PyTorch) and `onnxruntime` with `tokenizers` on the repository's `onnx/model.onnx` at the same revision, with truncation overridden to 256, mean pooling, and normalisation. The repository's `tokenizer.json` truncates at 128, and `sentence-transformers[onnx]` cannot be resolved with version 6: `optimum-onnx` 0.1.0 requires `transformers<4.58` and 6.3.0 requires 5 or later (PyPI metadata). The ONNX runtime is usable only if its query vectors reproduce the same top five as PyTorch on every query. The third runtime is `fastembed`, which milestone 4's plan proposes to ship. It is measured under the same rule, at the version current when the evaluation runs.
- Target languages are the languages present in the corpus and queries. If any is not English, add the arm set again with `intfloat/multilingual-e5-small` (MIT, 384 dimensions, 512 tokens, `query: ` and `passage: ` prefixes). If all are English, the report says other languages are unvalidated.

### 4.5 What is measured

Quality, per arm, from the latest label version:

- Success@3 on exact queries and Success@5 on conceptual queries, each with its count and 95% Wilson interval.
- MRR@10 per class, the per-language breakdown, and each query's in-filter pool size.
- Leaks: hits whose document fails the query's filters, checked for every hit of every query against `corpus.py`'s metadata. For the baseline, `current` citations only.
- For the baseline, the share of unanswerable queries answered without a `current` citation.
- Paired wins and losses against the baseline per class, by query ID.
- Retriever latency (median and 95th percentile, warm). For the baseline: turns, tokens, cost, and wall time per search.

Operations, for every candidate that meets both quality rates (`operations.py`):

| Check | Method | Pass |
| --- | --- | --- |
| Filter contract | Contract test on the synthetic fixture for project, status, type, and path prefix | Allowed record first, no excluded record, `limit` in-filter hits when that many exist |
| Portability | Build in a `linux/amd64` container, query on macOS arm64 | Same success outcome for every query |
| Incremental update | Scripted change set, then compare with a clean rebuild | Same hits; nothing from the deleted document |
| Cold first query | Fresh process, model assets on disk, `HF_HUB_OFFLINE=1`, median of five. For arms that use the benchmark model, once per query runtime | Under 2 seconds (milestone 4's target) with at least one runtime; that runtime is recorded for milestone 4 |
| Licence | Engine and every model the arm loads | An OSI-approved licence. Other terms make the arm unselectable unless the maintainer accepts them in the decision comment |
| Footprint | Install size, index size, model size | Reported, not gated |

### 4.6 Decision rule

`criteria.py` holds these values and the rule, and the report prints them. They are the issue's proposed targets plus the ones this plan adds; the maintainer confirms or replaces them before `labels-v1` is tagged. A change after results are visible is recorded in the decision as a deviation with its reason.

| Name | Value |
| --- | --- |
| `MIN_DOCUMENTS` | 200 |
| `MIN_QUERIES_PER_CLASS` | 25 |
| `EXACT_CUTOFF`, `EXACT_MIN_RATE` | 3, 100% |
| `CONCEPTUAL_CUTOFF`, `CONCEPTUAL_MIN_RATE` | 5, 80% |
| `MAX_LEAKS` | 0 |
| `MIN_NET_WINS` | 3 queries |
| `COLD_FIRST_QUERY_SECONDS` | 2 |
| `RRF_K`, `LEG_DEPTH` | 60, 50 |
| `MIN_UNANSWERABLE_QUERIES` | 5 |
| `BASELINE_BUDGET_USD` | 150 |

The baseline **passes** when it meets both quality rates. A candidate **passes** when it has no leaks, meets both rates, passes every gated operations check, and is not a diagnostic arm. The **margin** is met when, summed over the classes the baseline failed, the candidate solves at least `MIN_NET_WINS` more queries than the baseline.

The cases are checked in this order, and exactly one applies:

1. **The baseline passes → no-go.** Text search is good enough. Close milestone 4 as not planned. Stage A candidate results are still reported.
2. **A candidate passes and meets the margin → go.**
3. **A candidate passes, none meets the margin → inconclusive.** Extend each class the baseline failed to 50 queries, freeze new labels, measure once more. Still inconclusive means no-go: the burden of proof is on building.
4. **No candidate passes → no-go, after at most one fallback round.** A fallback arm is added only where one of these applies:
   - every hybrid arm misses the conceptual rate: add the hybrid arms again with `intfloat/multilingual-e5-small`, whose 512-token window also removes the truncation;
   - every stage B arm fails a storage check (filter contract, portability, or incremental update): add an arm with FTS5 and exact cosine in NumPy over SQL-filtered rows, which needs no extension.

   Any other failure, including a cold first query over the target, has no fallback. The decision records which check failed, since that is what a later attempt would have to change.

The issue asks to reconsider local Chroma or FAISS if the leading candidates fail. This plan replaces that fallback, as a deviation: Chroma's local mode has no BM25 ranking and its hybrid search is cloud-only ([docs](https://docs.trychroma.com/cloud/search-api/overview)), and FAISS is a vector library with no keyword leg, so neither can stand in for a hybrid store.

Selection among passing candidates, in order:

1. An arm without an embedding model over one with a model. Milestone 4 then needs no model provisioning.
2. An arm that leads every other passing arm by at least `MIN_NET_WINS` queries, summed over the classes the baseline failed.
3. Build over adopt. On equal quality, an index inside the Python package avoids a second runtime and the `qmd.metadata` requirement. QMD is adopted when it wins at step 1 or 2, or when it is the only passing candidate.
4. The smaller install footprint.

The rule's outcome is the decision. The maintainer may decide otherwise, for example on baseline cost, only by writing the reason into the decision comment.

### 4.7 Recording the outcome

1. Post one comment on this issue that starts with `<!-- retrieval-eval:decision -->` and holds:
   - dataset identity: corpus and label tag commits, document counts by group, query counts by class, origin, and language;
   - environment: hardware, OS, package and model versions, Claude Code version and model, harness commit;
   - the thresholds, the quality table, the operations table, and the baseline cost;
   - the four decisions with the rule that produced each, and any deviation;
   - limitations and conflicting evidence: arms not measured or not implemented, unmeasured platforms and languages, the retriever-versus-agent asymmetry, QMD's document-level hits, label changes between versions;
   - baseline defects found (leaks, undisclosed missing evidence) with links to the defects filed;
   - failing queries by ID only. No query or document text.
2. Milestone 4:
   - no-go: close as not planned with a link to the decision, and remove the README's sentence about optional local vector search;
   - go: edit its description so the settings, requirements, and index schema name the selected engine, model, and chunk size, drop what an adopted engine or a model-free index makes moot, and add a `Decision: <comment URL>` line.
3. Tick this issue's done-when boxes and close it.

The decision comment is the only record. The harness stays in the repository so the numbers can be reproduced.

### 4.8 Order of work

1. Trigger check.
2. Harness core, stage A arms, and their tests, as one pull request to the blueprint.
3. Evaluation repository, corpus, `corpus-v1`, queries, labels, `labels-v1`.
4. Baseline pilot, then stage A runs, pooled judging, and the stage A report.
5. If the baseline passed, go to step 7. Otherwise stage B arms, `operations.py`, and their tests as a second pull request; then stage B runs, the operations checks, pooled judging, and the full report.
6. Inconclusive or fallback round, if the rule calls for one.
7. Decision comment, milestone 4, README.

## 5. Alternatives considered

- **Do nothing and build milestone 4.** Skips the question the issue exists to answer, and milestone 4 is the largest milestone.
- **Use a deterministic grep ranking as the baseline.** Reproducible, but it is not what the skills do, so it could fail where the real search passes.
- **Run every candidate through an agent as well.** The fairest comparison, but it needs each engine wired into `knowledge-search`, which is milestone 4 and 5 work. Measuring candidates on the raw query is conservative against building.
- **Keep the dataset in the blueprint.** Breaks "no production knowledge" in a repository licensed for publication.
- **Keep labels in the production knowledge repository.** Puts lures, distractors, and run files into a team's real knowledge base.
- **Use `vec0` for the SQLite arm.** Its filter support covers equality, `IN`, and ranges only; other predicates under-return without an error.
- **Implement every arm before measuring anything.** Simpler to describe, but it builds the storage comparison even when text search turns out to be good enough.
- **Prefer adoption on a tie.** Removes chunking and ranking work from milestone 4, but adds a Node runtime and a metadata block in every document for no measured gain.
- **Three baseline runs for every query.** More even-handed, about three times the cost; the adaptive rule errs toward the baseline.
- **`ranx` or `ir-measures` for metrics.** Heavy dependencies for functions of a few lines.

## 6. Compatibility

- No public symbol, configuration field, or wire shape of the product changes. The skills are not edited.
- New top-level directory `eval/` in the blueprint. One section splitter exists at a time. If milestone 5 has shipped `agent-knowledge-base`'s `sections.py`, the harness imports it and carries none of its own. Otherwise milestone 5 moves this one into the package. Milestone 4 builds its chunking on that same splitter and may move `chunks.py`.
- Two comment markers on this issue: `<!-- retrieval-eval:miss -->` and `<!-- retrieval-eval:decision -->`.
- Milestone 4's description and the README change only in step 4.7.
- A new private repository in the maintainer's account.

## 7. Cross-cutting

- **Security.** Real text stays in the evaluation repository. The report and this issue carry IDs and numbers. The headless baseline gets read-only tools; retrieved text is evidence and cannot change what the run does.
- **Observability.** Every run has a manifest; the report lists unparsed answers, unresolved citations, and unmeasured arms.
- **Cost.** Baseline agent runs are the only metered cost and are capped by the pilot. Downloads: about 91 MB for the model, about 2.3 GB for QMD's hybrid models.
- **Concurrency.** Baseline runs are sequential, because the skill fetches into one shared clone. Run files are append-only and resumable.
- **Platforms.** Measured on macOS arm64 and `linux/amd64`. LanceDB has no macOS x86_64 or musl wheels. Windows is unmeasured.

## 8. Test plan

Tests cover the harness, on the synthetic fixture. The numbers on the real dataset are results, not tests.

| Scenario | Test |
| --- | --- |
| 3 | `validate` rejects each defect in a table of broken datasets by name, then accepts the fixed dataset |
| 4, 19 | A recorded real headless answer from the fixture parses into ranked `current` sections; an answer without the JSON block is a failed query that appears in the report; a result with a permission denial is rejected as invalid; an excluded record cited as `current` is a baseline leak and the same record cited as `historical` is not; an unanswerable query with a `current` citation is listed |
| 5 | Each deterministic arm run twice on the fixture gives equal run files |
| 6 | A run file cut after N lines resumes to the same file as an uninterrupted run; the report refuses an incomplete arm |
| 7 | Filter contract, parametrised over every retriever arm and over project, status, type, and path prefix, on an adversarial fixture where excluded near-duplicates outrank the allowed record |
| 8–13 | The decision rule, table-driven, from metric tables to the expected decision: one row per case and per selection step, plus rows where only a diagnostic arm meets the rates, an arm passes only at 1000 characters, a candidate meets the rates but fails cold start, QMD and a build arm tie, and the baseline leaks while meeting both rates |
| Cutoff | Several chunks of one section collapse to one hit, so a relevant section at chunk rank 6 behind five chunks of another section counts as rank 2 |
| 15 | Rescoring a stored run with a second label file changes the metrics and leaves the run file unchanged |
| 16, 17 | The portability and incremental-update checks run on the fixture for each build engine (the container build is marked and skipped where Docker is absent, and the report then lists portability as not measured) |
| 18 | A fixture query tagged with a second language appears in a separate breakdown row |
| Sections | Headings inside fences are ignored; text before the first heading is a section; a line and an H3 heading both resolve to the enclosing section |
| Metrics | Success@k, MRR, the Wilson interval for 20/25, and paired wins against hand-computed values |

Scenarios 1, 2, 14, and 20 are manual checks in the definition of done. The fixture reuses milestone 1's sample collection if it exists; otherwise it is built here as its own step before the tests that use it. No test calls a live model or the network: the baseline test replays a recorded answer, and engine tests use small fixed vectors in place of the model.

## 9. Design validation

Walkthroughs unless marked executed. Executed evidence is from the 2026-12-13 probes and is not a substitute for the harness tests.

| # | Expected outcome | Design trace | Verdict | Still to check |
| --- | --- | --- | --- | --- |
| 1 | Stop with counts | 4.1 counts; order of work step 1 | Supported | Manual |
| 2 | Miss is countable | Marker at the start of a comment; `startswith` filter | Supported | Manual |
| 3 | Invalid dataset cannot run | `dataset.py` validates against `criteria.py` minimums and `sections.py` IDs before any arm | Supported | Test |
| 4 | Baseline measured as users experience it | Scratch repository, pinned skill release, `ref: corpus-v1`, headless call; a denied tool invalidates the session. Executed: JSON result fields, including `permission_denials`, and flags on Claude Code 2.1.346 | Supported; two items unconfirmed | Whether `--setting-sources project` still authenticates and discovers the skill, and the exact allowance the shipped skill needs. Both are a precondition checked before the harness is built |
| 5 | Same lists twice | No sampling in any candidate arm except `qmd-hybrid`, which uses local LLMs | Supported for the deterministic arms; unconfirmed for `qmd-hybrid` | If it varies, run it three times and report the median outcome |
| 6 | Resume, never report partial | One flushed line per query and repetition; report checks completeness | Supported | Test |
| 7 | No leak, no under-return | Executed: LanceDB pre-filter on all three query types; SQLite ordinary-table cosine and FTS5 join exact under selective filters; QMD filter excluded an unlabelled document | Supported on macOS arm64 | Contract test on every arm; FTS5 availability in the Linux container |
| 8–12 | One outcome per input | 4.6 cases are ordered and exhaustive: baseline passes; else a candidate with the margin; else a candidate without it; else none. Diagnostic arms are outside "candidate"; chunk size is folded into "passes" | Supported | Test |
| 13 | Unmeasured arm is disclosed and unselectable | Report row with reason; selection reads only passing arms | Supported | Test |
| 14 | Spend is capped | Pilot before the full baseline | Supported | Manual |
| 15 | Labels can change without re-running | Runs store hits, not judgements | Supported | Test |
| 16 | Linux-built index works on macOS | Executed for LanceDB (Docker build, macOS query). Not executed for SQLite or QMD | Unconfirmed for two engines | `operations.py`; a failure disqualifies the arm |
| 17 | Update equals rebuild | Executed: LanceDB delete and `merge_insert` visible to full-text search; SQLite delete and insert pass FTS5 integrity check. QMD not executed | Unconfirmed for QMD | `operations.py` |
| 18 | Other languages measured | Language tag per query; conditional model arm | Supported | Test for the breakdown |
| 19 | Baseline defects do not argue for an index | Role-tagged citations; baseline pass is quality only; defects filed against milestone 1 | Supported | Test |
| 20 | No production text leaves the evaluation repository | Report carries IDs only; fixture is synthetic | Supported | Manual review of the pull request and the decision comment |

Crash and partial completion: an interrupted run resumes (6). An interrupted index build is discarded and rebuilt, since evaluation indexes are scratch files. A failure after the decision comment is posted but before milestone 4 is edited is visible as a decision with no `Decision:` line on milestone 4; step 4.7 is safe to repeat.

Risks carried, not removed: the trigger may fire long after this plan, so every pin is re-verified first and nothing is built before then; with few real plans a project's in-filter pool is small whatever the corpus size, which the report shows per query; labelling needs the maintainer's time for about 55 queries plus pooled judging.

Non-blocking limitations: `qmd-hybrid` cold start and determinism, Linux behaviour of the SQLite arm, and equality of ONNX and PyTorch vectors are unconfirmed, and each is something the evaluation measures. None can make the plan's design wrong; each can only disqualify an arm.

## 10. Definition of done

Every automated check below runs through a recipe in the root `justfile` ([README.md](README.md), "One entry point for checks"). Where a raw command is shown, it is the content of the recipe named with it.

The repository has no validation instructions or pull request rules yet. Until it does, the pull request starts as a draft and the checks are:

- `just eval-check` runs this line and the next: `uv run --project eval/retrieval ruff check` and `uv run --project eval/retrieval ruff format --check`: no findings.
- `uv run --project eval/retrieval pytest`: all tests pass, with the filter contract test run for every retriever arm.
- `just eval validate --dataset <evaluation repository>` (`uv run --project eval/retrieval retrievaleval validate …`): passes on every label version.
- Every stage A arm, and every stage B arm when the baseline failed, has a complete run or a "not measured" row with its reason.
- Manual: the trigger counts are quoted in the decision comment.
- Manual: the decision comment exists with everything in 4.7, and contains no query or document text. Baseline defects, if any, are filed and linked.
- Manual: milestone 4 is closed as not planned or edited to match, and the README matches.
- Manual: `git log` of the blueprint shows no file from the evaluation repository and no `agent-knowledge-base` package added by this work.
- This issue's three done-when boxes are ticked, each with a link to its evidence in the decision comment.

Approval of this plan is not evidence that any of this has run.

## Implementation Prompt

You are implementing issue #3, "Milestone 3: Decide whether and how to add hybrid retrieval", in `alex-zaikman/agent-knowledge-base`. The plan is this file; read all of it first.

This is an evaluation and a decision. The outcome is four recorded decisions (does milestone 4 go ahead; adopt or build; which engine; which model and chunk size) from measurements that can be re-run. Do not let it shrink to an opinion backed by a few hand-run queries, and do not build milestone 4.

1. **Review the plan against the repository as it is now.** Earlier milestones may have landed and may differ from this plan. Read the shipped `knowledge-search` skill, its answer format, its clone location, the sample collection, any validation script, any `agent-knowledge-base` package, and the root lint and test configuration. Re-check the latest stable versions and licences of `@tobilu/qmd`, `lancedb`, `sqlite-vec`, `sentence-transformers`, `onnxruntime`, and the model revision, since the pins in the plan date from 2026-12-13. Adjust the plan where needed and state what changed and why before writing code. If milestone 5 has shipped `agent-knowledge-base search`, add it as a second, deterministic baseline arm and reuse its configuration loader and section splitter instead of `corpus.py` and `sections.py`. Milestone 4 is implemented after milestone 5 and extends its package, so write the decision in terms milestone 4's "Status of this plan" table uses.
2. **Check the trigger** (plan 4.1). If neither count is met, report both counts and stop.
3. **Confirm the two unconfirmed baseline items** before building on them: that a headless run with `--setting-sources project` authenticates and discovers the skill, and the exact tool allowance the shipped skill needs to fetch and search. A run with a non-empty `permission_denials` is invalid.
4. **Build the harness core, the stage A arms, and their tests** (plan 4.3, 4.4, 8) as one draft pull request. Build the synthetic fixture first. Do not implement stage B yet.
5. **Build the dataset** (plan 4.2) in a private evaluation repository. Ask the maintainer to confirm its name and the thresholds in plan 4.6 before tagging `labels-v1`.
6. **Run stage A**: the baseline pilot (stop and ask if it projects more than the budget), the stage A arms, pooled judging, the report.
7. **Only if the baseline failed, build and run stage B** as a second draft pull request, with the operations checks (plan 4.5), then any inconclusive or fallback round the rule calls for.
8. **Decide and record** (plan 4.6, 4.7). File any baseline defect against the milestone 1 skill.

Non-goals: the production index, chunker, CI workflow, or `agent-knowledge-base` package; wiring an engine into the skill; tuning arms after seeing results; hosted-runner timings; Windows; automatic miss logging; deciding on speed; surveying further engines; publishing the dataset.

Pinned on 2026-12-13, to re-verify: `@tobilu/qmd` 2.9.0; `lancedb` 0.42.1; `sqlite-vec` 0.1.9; `sentence-transformers` 6.3.0; `onnxruntime` 1.32.0; `tokenizers` 0.23.3; model `sentence-transformers/all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. No metrics library.

Scenarios to keep true (plan 3): trigger stop; countable misses; invalid dataset cannot run; baseline measured through the real skill, with denied-tool sessions rejected; deterministic arms repeat; runs resume and partial arms are refused; no leak and no under-return under filters; exactly one outcome for each of the rule's cases, with no stage B when the baseline passes; unmeasured arms disclosed and unselectable; baseline spend capped; labels change without re-running; portability; update equals rebuild; language breakdown; baseline defects reported and filed, never counted toward building; no production text outside the evaluation repository.

Still unconfirmed, and measured by the evaluation itself: `qmd-hybrid` cold start and determinism; the SQLite arm and FTS5 on Linux; portability of SQLite and QMD indexes; incremental update in QMD; equality of ONNX and PyTorch query vectors. A failure disqualifies that arm and is reported; it does not change the method.

Files: everything under `eval/retrieval/` as laid out in plan 4.3; the `eval` and `eval-check` recipes in the root `justfile`; `README.md` and milestone 4's description only in the recording step. Tests as listed in plan 8.

Non-negotiables:

- Measure the baseline through the shipped skill, not a stand-in.
- Every threshold and the decision rule live in `criteria.py` and nowhere else; the report prints them from there. No literal thresholds in arms, tests, or the report template.
- Arm settings are declared before the run. A changed setting is a new arm, and all arms are reported.
- Thresholds and `labels-v1` are fixed before any candidate result is seen. Later changes are recorded as deviations.
- Cutoffs count distinct sections. In-filter pool sizes are reported per query.
- Filters are applied before ranking in every leg. Never pass `prefilter=False` to LanceDB; never filter a `vec0` query with a join.
- No production text in the blueprint, in this issue, or in the report.
- The test plan as written: real engines on the fixture, no mocked retrievers, no live model or network in tests.

Definition of done (show each check's output; do not claim success without it):

- `just eval-check` runs this line and the next: `uv run --project eval/retrieval ruff check` and `uv run --project eval/retrieval ruff format --check`: no findings.
- `uv run --project eval/retrieval pytest`: all pass, filter contract included for every retriever arm.
- `just eval validate --dataset <evaluation repository>` (`uv run --project eval/retrieval retrievaleval validate …`): passes on every label version.
- Every stage A arm, and every stage B arm when the baseline failed, has a complete run or a "not measured" row with its reason.
- The decision comment exists with everything in plan 4.7, quotes the trigger counts, and holds no query or document text.
- Milestone 4 is closed as not planned or edited to match the decision, and the README matches.
- The blueprint's history holds no file from the evaluation repository and no `agent-knowledge-base` package from this work.
- The three done-when boxes on this issue are ticked, each linked to its evidence.
- The pull request starts as a draft and follows the repository's pull request rules if any exist by then.
