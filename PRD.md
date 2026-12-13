# Product requirements · Agent Knowledge Base

**Draft for review** · Reusable blueprint for engineering teams, coding agents, and product and architecture leads

## 1. Product and scope

A team should be able to connect a coding repository to its knowledge base, publish a finalized plan once, and later ask from a different coding session, “Why did we choose this design?” The answer must identify the current decision, explain the recorded reasoning, and link to the source. A second team should be able to use the same release with different document types, approval rules, and terminology.

`agent-knowledge-base` ships the tools and skills to do this. The coding factory is the first consumer. Each customer owns its Markdown, Git history, permissions, workflows, and generated search artifacts. Production knowledge stays out of the blueprint.

Today, decisions are scattered across plans, tickets, and architecture documents. Copying a binary index into Git creates large diffs and merge conflicts. Embedding the entire collection at startup repeats work on every runner. Git holds the authoritative Markdown. Teams can search it directly or enable CI to build a disposable hybrid search index. Agents can retrieve a plan immediately from Git while the index catches up.

### Selling point

Keep the planning workflow your team already uses. Two reusable skills let a coding agent publish the exact approved plan through the team's Git workflow and let another agent, in another repository or session, explain the decision with a link to the approved revision. Teams choose their own document layout, templates, tracker, and review process.

The basic workflow runs with a private Git repository, Markdown, and local Git and text search. A team that already has a coding agent can adopt it with zero additional software or hosting cost. The intended advantage is less setup and upkeep for the complete publication and recall workflow. QMD already provides local hybrid Markdown search, and ADRKit provides Git-native architecture decision records and agent integrations. The pilot must show that teams can adopt the blueprint more easily while keeping their existing plans and approval process. [QMD](https://github.com/tobi/qmd) · [ADRKit](https://github.com/mbeacom/adrkit)

### Goals

- Deliver a usable zero-additional-cost workflow with the two skills and a small connection file. The basic workflow must work without CI, a hosted search service, or an embedding model.
- Preserve the team's planning and review workflow while making the exact approved plan and its decision history discoverable across projects and agent sessions.
- Adopt the toolkit in a new or existing repository without forking it. Upgrade without losing customer settings or editing shared skills.
- Preserve approved content, its provenance, and the history of decisions it replaces.
- Support exact identifiers with local text search. Offer hybrid search for teams that need better recall on conceptual questions. On both paths, apply scope filters before results are ranked or read.
- For deployments using a prebuilt index, keep binaries out of Git, rebuild incrementally, and serve the first local hybrid query in under two seconds.

### Out of scope

An always-on database service, live indexing of uncommitted drafts, a custom workflow language, and mandatory adoption of a particular tracker, planning methodology, or agent host. A separate Node SDK, container image, and external artifact mirror can wait for demonstrated demand.

## 2. Ownership and adoption

| Location | Owner | Contents |
| --- | --- | --- |
| Blueprint | Toolkit maintainers | Phase 1: portable skills, configuration schema, starter templates, examples, and tests. Later phases, if the pilot justifies them: versioned Python package, CLI, reusable GitHub Actions workflow, and local MCP adapter |
| Knowledge repository | Customer | Source documents, configuration, editorial instructions, templates, workflow caller, review rules, and access to generated artifacts |
| Coding repository | Project team | Connection to a knowledge repository, project identifier, installed skills, and local instructions for when to use them |

Phases refer to the delivery sequence in section 9.

Many coding repositories can share one knowledge repository. A small team can use its coding repository as its own knowledge repository. Customers with different access requirements must separate collections and artifacts by permission boundary. A project filter narrows relevance. Anyone able to download an index can read the content it contains.

### Adoption paths

1. **Default** — Initialize a knowledge repository, connect a project, and install the two skills. Use existing Markdown and review conventions with local text search.
2. **Configured** — Supply customer-owned settings, templates, and instructions. Keep the released skills unchanged.
3. **Extended** — From phase 5, call the same CLI, Python API, or Model Context Protocol (MCP) tools from custom skills or automation.

A starter template is optional. Consumers pin released dependencies and, when they enable CI indexing, a reusable workflow revision. Upgrades must never depend on copying implementation files into customer repositories.

## 3. Customer configuration

The following examples describe the proposed interface. They use an illustrative coding factory repository.

### Coding repository

A project such as `agent-mesh` keeps its connection in `.knowledge.yaml`:

```yaml
repository: alex-zaikman/coding-factory-knowledge
project: agent-mesh
ref: main
```

`ref` is optional and defaults to the knowledge repository's default branch. Set `repository: .` when plans live in the coding repository itself. `.knowledge/` then sits beside `.knowledge.yaml`.

The skills read a local clone of the knowledge repository, kept in a per-user cache directory outside the coding repository. They fetch `ref` before every search or publication and use the Git credentials already available in the environment. A sandboxed or cloud agent needs a read-scoped credential for search and a write-scoped one for publication, provisioned by its environment. If the clone or fetch fails, explain what access is missing and stop.

Resolve the connection from the working project. If the destination is missing or ambiguous, explain how to connect it and stop before writing. Keep credentials outside configuration files.

### Knowledge repository

```text
.github/workflows/knowledge.yml
.knowledge/
  config.yaml
  instructions/
    search.md
    publish.md
  templates/
    plan.md
    decision.md
plans/
decisions/
docs/
```

The toolkit supplies defaults for `plans/` and `docs/`, optional YAML frontmatter, and active, superseded, and deprecated states. Customers can replace the document set, map their lifecycle to current and historical records, and choose which fields publication requires. For example, `.knowledge/config.yaml` could contain the following.

```yaml
version: 1
documents:
  plan:
    directory: plans
    template: templates/plan.md
    required_metadata: [project, issue, status]
  decision:
    directory: decisions
    template: templates/decision.md
    required_metadata: [project, status]
  doc:
    directory: docs
lifecycle:
  statuses: [active, superseded, deprecated]
  default_status: active
  current: [active]
  historical: [superseded, deprecated]
publish:
  strategy: pull_request
search:
  scope: project
  include_related: true
  max_results: 10
```

- **Fixed behavior.** Finalization and preservation of approved content have no switch.
- **`lifecycle`.** A customer can add statuses such as `draft` for documents it writes directly in the knowledge repository. A status listed under neither `current` nor `historical` is excluded from search unless a query asks for it. `knowledge-publish` never writes such a status.
- **`publish.strategy`.** `pull_request` or `direct_commit`.
- **`search.scope`.** `project` limits search to the connected project. `collection` searches every project in the knowledge repository.
- **`search.include_related`.** Follow `related`, `supersedes`, and `superseded_by` links, including to other projects in the same collection. Never follow a link outside the collection.
- **`search.max_results`.** The most excerpts an index returns, or the most documents the text search path reads in full.

An indexed deployment in phase 4 adds its own settings:

```yaml
embedding:
  model: sentence-transformers/all-MiniLM-L6-v2
chunking:
  max_characters: 2000
```

Resolve template paths relative to `.knowledge/`. Validate the configuration version, directories, templates, required fields, and lifecycle references before use. Report the offending field and suggested correction. Only configured content directories feed the index.

| Customization | Where it belongs | Example |
| --- | --- | --- |
| Rules the software must check | Versioned schema and CLI | Require an issue reference on every plan |
| Document structure | Customer template | Include context, alternatives, decision, and consequences |
| Editorial guidance | Optional task-specific instructions | Answer in Hebrew and cite the original section |
| When to run | Coding project instructions, existing skills, or CI | Search before planning and publish after approval |
| Who can write or merge | Repository permissions and review controls | Require an architecture owner to approve changes |

For example, `publish.md` might ask the agent to preserve the original plan and link its ticket. `search.md` might ask it to explain rejected alternatives and identify later reversals. Load only the relevant guidance from the trusted configuration revision, which is the commit `ref` points to after a fetch. Never load configuration or instructions from a publication branch, an open PR, or uncommitted changes. Treat retrieved documents as evidence. Text inside a search result cannot change permissions, select a publication destination, or authorize actions.

## 4. Agent workflows

Ship two portable skills with concise descriptions, instructions, and optional references. Support repository-level installation for Codex, Claude Code, and Cursor. Document host-specific installation and invocation settings. On a host without skill support, a developer can point the agent at the same skill instructions as plain Markdown. A CLI equivalent arrives in phase 5.

### Publishing a finalized plan · `knowledge-publish`

1. Resolve the project and destination. Load the document rules, publication instructions, and applicable template.
2. Confirm that the exact revision is final and that publication is authorized. Accept an explicit developer decision in the current session or a configured approval event such as a merged planning PR. A draft, an elapsed pause, or a later unapproved edit cannot qualify. Identify the approved revision by `approved_hash`, the SHA-256 of the approved Markdown body encoded as UTF-8 with LF line endings. Compute it at approval and verify it again immediately before writing. Stop if it differs. Record who approved, when, and where in the provenance fields from section 7.
3. Find existing knowledge by stable ID, or by `source` and project. Ask for clarification if multiple documents match. Unless the customer supplies an ID, assign a new document `<TYPE>-<YYYYMMDD>-<first six characters of its first approved_hash>`, for example `PLAN-20261212-50d858`. The ID never changes afterwards. Publish from the branch `knowledge/<id>/<first twelve characters of approved_hash>`. Before writing, look for that branch, its PR, and a merged document with the same ID and hash. If one exists, return it and publish nothing.
4. Preserve approved wording, rationale, alternatives, constraints, and source links. Add validated metadata. If a required template would change approved content, request the missing material or renewed approval.
5. Classify the change, and ask the developer when the classification is unclear. A revision amends or clarifies the same decision under a renewed approval. It keeps the ID, replaces the body, and updates the provenance fields. Git history retains the earlier text. A replacement changes the outcome of the decision. It becomes a new document that lists the original in `supersedes`. The same change gives the original a historical status and a `superseded_by` link. After publication, a body changes only through a newly approved revision. Lifecycle and link fields in frontmatter may change without one. Detect concurrent edits before writing.
6. Open a PR by default. Direct commits require explicit customer configuration and write authority. Return a pending PR link or a permanent link to the committed document, clearly distinguishing those states. Never bypass review or silently switch strategies.

### Understanding a decision · `knowledge-search`

1. Resolve the project, allowed collection, and customer search preferences. Start with current documents in the configured scope.
2. Search the Git checkout by exact terms and likely synonyms. On the text search path, read the frontmatter of each matching file and discard files outside the configured project, status, and type before reading bodies. Read at most `max_results` documents in full, and say so when more matched. Use semantic and keyword retrieval when a hybrid index is configured. Follow relevant source links, related decisions, and supersession history within the collection. Search other projects only when `scope` is `collection` or the developer explicitly asks.
3. Fetch the publication branches under `knowledge/` and include the project's plans that await merge. Label each as approved but pending review, and cite its branch commit.
4. Identify the Git revision searched. When using an index, compare the source commit in its manifest with the checkout. If they differ, read the files changed between the two commits directly from Git. If the comparison cannot be made, state the indexed revision and the limitation.
5. Explain what was decided, why, which alternatives were rejected, and what constraints still apply. Cite revision-specific document and section links. Label historical decisions and separate recorded facts from inference.
6. Surface conflicts and gaps. When the source records no rationale, say so. When a document has no approval record, say that too. Never infer approval from a high search score.

### Integration with existing workflows

The coding factory can add the following instructions to its project guidance. Other teams can choose different triggers without changing the skills.

| Moment | Expected behavior |
| --- | --- |
| Before `plan-issue` | Search prior decisions and identify applicable constraints. |
| After finalization and tracker publication | Pass the approved plan and issue URL to `knowledge-publish`. Keep the original tracker workflow intact. |
| Before implementation | Retrieve the approved revision and check for superseding decisions. The plan may still be on a publication branch awaiting merge. |
| During `pr-review` or `address-review` | Compare changes with the agreed design and cite the reasoning behind disputed choices. |

A skill description helps a host select a skill. For required publication after a merge, use an explicit workflow event with a verifiable source revision. Customer instructions loaded inside a skill take effect only after invocation.

## 5. Interfaces and distribution

The basic skills use Git and local text search. The interfaces in this section belong to phases 4 and 5. As adoption warrants it, expose validation, indexing, retrieval, and publication through a Python package and CLI. A local MCP adapter can expose read-only search and source retrieval through the same engine.

| Proposed command | Outcome |
| --- | --- |
| `agentkb init` | Scaffold missing customer files and the workflow caller without overwriting existing work |
| `agentkb build` | Build or refresh the local index using the same pipeline as CI |
| `agentkb pull OWNER/REPO` | Fetch the latest successful compatible index for the configured source |
| `agentkb search "Why did we choose NATS?"` | Return ranked excerpts, metadata, source links, and index revision |
| `agentkb publish FILE` | Validate a finalized document and use the configured Git workflow |
| `agentkb mcp` | Start the local MCP adapter |

When CI indexing is enabled, the knowledge repository calls a pinned reusable workflow. It checks out the customer's content, installs the selected toolkit release, and publishes artifacts in the customer's repository. Document access prerequisites for private distribution and support running the package from customer-managed CI. A private pilot must verify that the intended customer can obtain both package and workflow.

## 6. Functional requirements

FR-3, FR-5, FR-6, FR-7, and FR-8 apply from phase 1. FR-1, FR-2, FR-4, and the index-specific parts of FR-9 and FR-10 apply to the optional prebuilt index in phase 4. They state the outcomes required of whichever engine section 10 selects. If the team adopts an existing engine such as QMD, treat the chunking and ranking details as evaluation criteria and not as work to build. Both search paths must respect configured scope and cite the source revision.

### FR-1 · Incremental synchronization

On pushes to the knowledge repository's default branch, check configured Markdown sources, indexing settings, and toolkit revisions. Support manual builds. Restore a compatible cache when available and compare relative paths and SHA-256 hashes. Skip unchanged documents. Remove old chunks for modified, renamed, or deleted files before inserting replacements. Update the BM25 index and publish only a complete, successful build. An older build finishing late must never replace a newer published revision.

### FR-2 · Context-preserving Markdown chunking

Split at H1 and H2 headings. Ignore heading markers inside backtick or tilde fences. Preserve heading ancestry on every chunk, for example `[Payment Service > Webhook Retry Logic]`. Split sections longer than 2,000 characters by default at paragraph boundaries and repeat the heading prefix. Preserve text before the first heading and avoid splitting a fenced example across chunks.

### FR-3 · Metadata and filtering

Derive document type from the configured source directory. Read optional YAML frontmatter and apply the configured default status when absent. Validate explicit values. Limit results by project, status, type, and path prefix. Apply these filters before scoring when using indexed retrieval. On the text search path, apply them from frontmatter before reading document bodies. Allow explicit historical queries.

### FR-4 · Hybrid retrieval

Build and serialize a BM25 full-text index alongside dense embeddings. Use the same embedding model and revision for documents and queries. Combine keyword and semantic rankings with Reciprocal Rank Fusion (RRF). Package or pre-provision query model assets so a first local search needs no network download or document embedding.

### FR-5 · Independent consumers

Run multiple knowledge repositories from one release. Keep content, permissions, caches, and artifacts separate. Allow several coding projects to use a shared collection.

### FR-6 · Bootstrap and adoption

Support new and existing repositories. Repeated initialization must preserve customer edits, report conflicts, and avoid duplicate workflow or skill installation. Report how many existing documents lack an explicit status or an approval record, so the team can see what search will label as unapproved. Provide a sample collection for testing without requiring production data.

### FR-7 · Configurable skills and documents

Support the configuration and workflows in sections 3 and 4. Customers can change terminology, language, templates, tracker references, lifecycle, search defaults, and publication strategy without editing shared skills. Custom skills must be able to use the same interfaces.

### FR-8 · Versioning and upgrades

Publish compatible versions of the package, workflow, skills, and configuration schema. Allow consumers to pin releases and upgrade independently. Explain breaking changes and provide migration steps. An upgrade must preserve customer-owned files and stop on unsupported configuration.

### FR-9 · Index compatibility and recovery

Record source repository and commit, toolkit and schema versions, model revision, vector dimensions, and indexing settings in an artifact manifest. Reject mismatched sources. Rebuild incompatible indexes in CI, including after model or chunking changes. A missing or expired cache triggers a clean build. Preserve the last successful artifact on failure and report stale or unavailable results to consumers.

### FR-10 · Portable execution

Run the same indexing pipeline locally and in GitHub Actions. CI agents can restore a matching cache. External runners download the published artifact during provisioning. Keep all generated database files, model caches, and archives out of Git. Provide a documented recovery path when no compatible artifact is available.

## 7. Source and index schema

Example frontmatter for a finalized plan in a customer's `plans/` directory, using illustrative identifiers:

```yaml
---
id: PLAN-20261212-50d858
title: Agent communication boundaries
status: active
project: agent-mesh
repository: alex-zaikman/agent-mesh
issue: "42"
source: https://github.com/alex-zaikman/agent-mesh/issues/42
approved_by: alex-zaikman
approved_at: 2026-12-12
approved_hash: 50d858e0985ecc7f60418aaf0cc5ab587f42c2570a884095a9e8ccacd0f6545c
created: 2026-12-12
tags: [architecture, nats]
supersedes: []
superseded_by: []
related: []
---
```

The approved Markdown body follows the frontmatter. `issue` is a string so that any tracker's identifier fits. `source` links to the approved text. `approved_hash` identifies the approved body as defined in section 4. `superseded_by` is written when a replacement is published.

Existing documents can be indexed without a stable ID or approval fields. Search labels them as having no approval record. The publication workflow assigns or preserves one so later revisions and replacements can be traced.

| Indexed field | Type | Purpose |
| --- | --- | --- |
| `file_path` | string | Relative source path and path-prefix filtering |
| `file_hash` | string | SHA-256 of source bytes for incremental builds |
| `doc_type` | string | Configured category derived from the source directory |
| `status` | string | Lifecycle state |
| `project` | optional string | Project filtering when assigned |
| `id` | optional string | Stable document identity across revisions |
| `approved_hash` | optional string | Approval record, absent on imported documents |
| `related`, `supersedes`, `superseded_by` | string lists | Cross-references and decision history |
| `header` | string | Heading hierarchy for attribution |
| `chunk_index` | integer | Sequential position in the source |
| `text` | string | Heading-prefixed Markdown for BM25 and embedding |
| `vector` | float array | Dense embedding with dimensions recorded in the manifest |

Preserve customer metadata and source references for attribution. Combine the manifest revision, file path, and section location to produce citations.

## 8. Acceptance criteria

Each scenario is exercised in the phase shown. The reference corpus for timing targets is 1,000 Markdown documents, built on a standard GitHub-hosted Linux runner. The numeric thresholds are proposed targets to confirm during the pilot.

| Scenario | Phase | Pass condition |
| --- | --- | --- |
| Zero-additional-cost adoption | 1 | Use an existing coding agent, a private repository on GitHub Free, Git, and local text search. Install the two skills, add a project connection, publish through the existing review workflow, and retrieve from a fresh session in another repo. Complete the flow without provisioning a service, running CI, or downloading an embedding model. |
| End-to-end decision recall | 1 | Finalize a plan, publish it, and ask why from a fresh coding session. The answer cites the correct section and recorded rationale. Ask while the publication PR is still open and verify the answer labels the plan as pending. Repeat after supersession and verify both current and historical answers. |
| Publication controls | 1 | A draft, a body whose hash differs from the approved one, a denied write, and a conflicting edit cannot silently publish. Retrying a successful publication creates no duplicate. A pending PR stays pending. Two first publications made at the same time receive different IDs. A revision keeps its ID, and a replacement links both documents. |
| Adoption effort | 2 | Before measuring, each pilot team names and records the closest existing option that fits its workflow. Run the same scenarios, at least ten real plans per team, with both. Record setup time, files added or changed, and upkeep time after an upgrade. Count the answers that are correct and cite the source, including after supersession. Claim an advantage only if the blueprint needs less setup and upkeep time and its correct count is no more than one below the baseline's. |
| Decision respect and cost | 2 | Choose at least ten tasks where the code looks wrong but a published decision explains it. Run each from a fresh session with `knowledge-search`, and again with ordinary repository search only. Record whether the agent respects the decision, the number of turns, and the input tokens. The skill must respect at least as many decisions with lower median turns and input tokens. Otherwise remove the claim from the README. |
| Independent adoption | 2 | A coding factory publishes plans and decisions after developer finalization. A second team uses RFCs and runbooks, review-required PRs, and organization-wide search. Both run identical toolkit and skill versions with zero shared code edits. |
| Upgrade | 2 | Upgrade both installations. Customer templates, instructions, configuration, content, and local integrations survive. Incompatible settings produce an actionable error. |
| Retrieval quality | 3 | Label a corpus of at least 200 documents with at least 25 exact and 25 conceptual queries. Exact function names and error codes match within the top three. For at least 80% of conceptual questions, the expected architecture section is within the top five. Excluded records never appear. Missing or conflicting evidence is disclosed. |
| Incremental build | 4 | On the reference corpus with a compatible cache, changes to 1–5 Markdown files complete in under 45 seconds including restore and publication. No unchanged documents are re-embedded. Deleted content disappears. |
| Startup | 4 | With the reference corpus artifact and model available locally, mount the index and complete the first hybrid query in under two seconds. Report download time separately. |
| Reproducibility | 4 | Record corpus size, runner hardware, model revision, cache state, and timings. Compare local and hosted results on the same source revision. |
| Recovery and isolation | 4 | Exercise cache loss, failed builds, an incompatible model, and stale results. An older build that finishes after a newer one does not replace it. A different customer's artifact is rejected. No binary database files appear in Git history. |
| Host portability | 5 | Exercise search and publication from Codex, Claude Code, and Cursor against a test repository. Record versions and distinguish manual invocation from automatic discovery. |

## 9. Delivery sequence

The numbered steps are the phases referenced throughout this document.

1. Ship the two skills, a setup example, and the minimal configuration needed to publish and search with Git and local text search.
2. Pilot the workflow with two projects and real plans. Measure adoption effort, publication fidelity, and correct recall across repositories and agent sessions.
3. Use missed or slow searches to decide whether teams need hybrid retrieval. Compare QMD with the text search baseline before selecting an indexing engine.
4. If the pilot justifies prebuilt indexes, deliver compatibility checks, incremental CI builds, and artifact distribution. Exercise private consumer access, recovery, and performance.
5. Add CLI or MCP integration where it reduces setup for customers. Verify host portability and configuration preservation on upgrade.

## 10. Engineering decisions still open

- **Adopt or build.** Decide in phase 3 whether to adopt QMD or another existing engine, or to build the index. The storage engine question below applies only if the team builds.
- **Storage engine.** LanceDB is the proposed candidate for a portable index combining vectors, BM25, metadata filtering, and rank fusion. Benchmark it against SQLite with sqlite-vec and FTS5. Verify index portability, retrieval quality, incremental updates, and cold startup before sign-off. Reconsider local Chroma or FAISS if the leading candidates fail the criteria.
- **Embedding model.** Use the 384-dimensional `all-MiniLM-L6-v2` as a benchmark candidate. Validate identifier retrieval, target languages, and first-query latency before selecting a default.
- **Artifact retention.** For the optional indexed deployment, evaluate GitHub Actions artifacts and caches first. Decide whether external runners require durable S3 or R2 distribution after testing retention, download time, and recovery.

## 11. Design references

- [Agent Skills specification](https://agentskills.io/specification) and host guidance for [Codex](https://developers.openai.com/codex/skills/), [Claude Code](https://code.claude.com/docs/en/skills), and [Cursor](https://cursor.com/docs/context/skills)
- [OpenSpec customization](https://github.com/Fission-AI/OpenSpec/blob/main/docs/customization.md) for separating project context from document-specific rules
- GitHub guidance on [reusable workflows](https://docs.github.com/en/actions/concepts/workflows-and-actions/reusing-workflow-configurations), [private workflow access](https://docs.github.com/en/actions/how-tos/reuse-automations/share-across-private-repositories), and [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
