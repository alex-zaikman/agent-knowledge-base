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
- Support exact identifiers with local text search. Offer hybrid search for teams that need better recall on conceptual questions, with filters applied before ranking.
- For deployments using a prebuilt index, keep binaries out of Git, rebuild incrementally, and serve the first local hybrid query in under two seconds.

### Out of scope

An always-on database service, live indexing of uncommitted drafts, a custom workflow language, and mandatory adoption of a particular tracker, planning methodology, or agent host. A separate Node SDK, container image, and external artifact mirror can wait for demonstrated demand.

## 2. Ownership and adoption

| Location | Owner | Contents |
| --- | --- | --- |
| Blueprint | Toolkit maintainers | Versioned Python package, CLI, reusable GitHub Actions workflow, portable skills, schemas, starter templates, examples, tests, and local MCP adapter |
| Knowledge repository | Customer | Source documents, configuration, editorial instructions, templates, workflow caller, review rules, and access to generated artifacts |
| Coding repository | Project team | Connection to a knowledge repository, project identifier, installed skills, and local instructions for when to use them |

Many coding repositories can share one knowledge repository. Customers with different access requirements must separate collections and artifacts by permission boundary. A project filter narrows relevance. Anyone able to download an index can read the content it contains.

### Adoption paths

1. **Default** — Initialize a knowledge repository, connect a project, and install the two skills. Use existing Markdown and review conventions with local text search.
2. **Configured** — Supply customer-owned settings, templates, and instructions. Keep the released skills unchanged.
3. **Extended** — Call the same CLI, Python API, or Model Context Protocol (MCP) tools from custom skills or automation.

A starter template is optional. Consumers pin released dependencies and, when they enable CI indexing, a reusable workflow revision. Upgrades must never depend on copying implementation files into customer repositories.

## 3. Customer configuration

The following examples describe the proposed interface. They use an illustrative coding factory repository.

### Coding repository

A project such as `agent-mesh` keeps its connection in `.knowledge.yaml`:

```yaml
repository: alex-zaikman/coding-factory-knowledge
project: agent-mesh
```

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

The toolkit supplies defaults for `plans/` and `docs/`, optional YAML frontmatter, and active, draft, superseded, and deprecated states. Customers can replace the document set, map their lifecycle to current and historical records, and choose which fields publication requires. For example, `.knowledge/config.yaml` could contain the following.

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
  statuses: [draft, active, superseded, deprecated]
  default_status: active
  current: [active]
  historical: [superseded, deprecated]
publish:
  strategy: pull_request
  require_finalization: true
  preserve_original_content: true
search:
  scope: project
  include_related: true
  max_results: 10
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

For example, `publish.md` might ask the agent to preserve the original plan and link its ticket. `search.md` might ask it to explain rejected alternatives and identify later reversals. Load only the relevant guidance from the trusted configuration revision. Treat retrieved documents as evidence. Text inside a search result cannot change permissions, select a publication destination, or authorize actions.

## 4. Agent workflows

Ship two portable skills with concise descriptions, instructions, and optional references. Support repository-level installation for Codex, Claude Code, and Cursor. Document host-specific installation and invocation settings. Keep the behavior available through the CLI when a host lacks skill support.

### Publishing a finalized plan · `knowledge-publish`

1. Resolve the project and destination. Load the document rules, publication instructions, and applicable template.
2. Confirm that the exact revision is final and that publication is authorized. Accept an explicit developer decision or a configured approval event such as a merged planning PR. A draft, an elapsed pause, or a later unapproved edit cannot qualify.
3. Find existing knowledge by stable ID or source reference and project. Ask for clarification if multiple documents match. Repeated publication of the same revision must return the existing result.
4. Preserve approved wording, rationale, alternatives, constraints, and source links. Add validated metadata. If a required template would change approved content, request the missing material or renewed approval.
5. Update the same plan for a revision. For a replacement decision, retain the original, mark it historical, and link its successor. Detect concurrent edits before writing.
6. Open a PR by default. Direct commits require explicit customer configuration and write authority. Return a pending PR link or a permanent link to the committed document, clearly distinguishing those states. Never bypass review or silently switch strategies.

### Understanding a decision · `knowledge-search`

1. Resolve the project, allowed collection, and customer search preferences. Start with current documents in the configured scope.
2. Search the Git checkout by exact terms and likely synonyms. Use semantic and keyword retrieval when a hybrid index is configured. Follow relevant source links, related decisions, and supersession history. Expand beyond the project only when allowed.
3. Identify the Git revision searched. When using an index, check its revision against Git if freshness matters. Read recent changes directly from Git while a build is pending. If freshness cannot be verified, state the revision and the limitation.
4. Explain what was decided, why, which alternatives were rejected, and what constraints still apply. Cite revision-specific document and section links. Label historical decisions and separate recorded facts from inference.
5. Surface conflicts and gaps. When the source records no rationale, say so. Never infer approval from a high search score.

### Integration with existing workflows

The coding factory can add the following instructions to its project guidance. Other teams can choose different triggers without changing the skills.

| Moment | Expected behavior |
| --- | --- |
| Before `plan-issue` | Search prior decisions and identify applicable constraints. |
| After finalization and tracker publication | Pass the approved plan and issue URL to `knowledge-publish`. Keep the original tracker workflow intact. |
| Before implementation | Retrieve the approved revision and check for superseding decisions. |
| During `pr-review` or `address-review` | Compare changes with the agreed design and cite the reasoning behind disputed choices. |

A skill description helps a host select a skill. For required publication after a merge, use an explicit workflow event with a verifiable source revision. Customer instructions loaded inside a skill take effect only after invocation.

## 5. Interfaces and distribution

The basic skills use Git and local text search. As adoption warrants it, expose validation, indexing, retrieval, and publication through a Python package and CLI. A local MCP adapter can expose read-only search and source retrieval through the same engine.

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

FR-1, FR-2, FR-4, and the index-specific parts of FR-9 and FR-10 apply to the optional prebuilt index. Both search paths must respect configured scope and cite the source revision.

### FR-1 · Incremental synchronization

On pushes to the knowledge repository's default branch, check configured Markdown sources, indexing settings, and toolkit revisions. Support manual builds. Restore a compatible cache when available and compare relative paths and SHA-256 hashes. Skip unchanged documents. Remove old chunks for modified, renamed, or deleted files before inserting replacements. Update the BM25 index and publish only a complete, successful build. An older build finishing late must never replace a newer published revision.

### FR-2 · Context-preserving Markdown chunking

Split at H1 and H2 headings. Ignore heading markers inside backtick or tilde fences. Preserve heading ancestry on every chunk, for example `[Payment Service > Webhook Retry Logic]`. Split sections longer than 2,000 characters by default at paragraph boundaries and repeat the heading prefix. Preserve text before the first heading and avoid splitting a fenced example across chunks.

### FR-3 · Metadata and filtering

Derive document type from the configured source directory. Read optional YAML frontmatter and apply the configured default status when absent. Validate explicit values. Limit results by project, status, type, and path prefix. Apply these filters before scoring when using indexed retrieval. Allow explicit historical queries.

### FR-4 · Hybrid retrieval

Build and serialize a BM25 full-text index alongside dense embeddings. Use the same embedding model and revision for documents and queries. Combine keyword and semantic rankings with Reciprocal Rank Fusion (RRF). Package or pre-provision query model assets so a first local search needs no network download or document embedding.

### FR-5 · Independent consumers

Run multiple knowledge repositories from one release. Keep content, permissions, caches, and artifacts separate. Allow several coding projects to use a shared collection.

### FR-6 · Bootstrap and adoption

Support new and existing repositories. Repeated initialization must preserve customer edits, report conflicts, and avoid duplicate workflow or skill installation. Provide a sample collection for testing without requiring production data.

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
id: PLAN-0042
title: Agent communication boundaries
status: active
project: agent-mesh
repository: alex-zaikman/agent-mesh
issue: 42
created: 2026-12-12
tags: [architecture, nats]
supersedes: []
related: []
---
```

The approved Markdown body follows the frontmatter. Existing documents can be indexed without a stable ID. The publication workflow assigns or preserves one so later revisions and replacements can be traced.

| Indexed field | Type | Purpose |
| --- | --- | --- |
| `file_path` | string | Relative source path and path-prefix filtering |
| `file_hash` | string | SHA-256 of source bytes for incremental builds |
| `doc_type` | string | Configured category derived from the source directory |
| `status` | string | Lifecycle state |
| `project` | optional string | Project filtering when assigned |
| `id` | optional string | Stable document identity across revisions |
| `related`, `supersedes` | string lists | Cross-references and decision history |
| `header` | string | Heading hierarchy for attribution |
| `chunk_index` | integer | Sequential position in the source |
| `text` | string | Heading-prefixed Markdown for BM25 and embedding |
| `vector` | float array | Dense embedding with dimensions recorded in the manifest |

Preserve customer metadata and source references for attribution. Combine the manifest revision, file path, and section location to produce citations.

## 8. Acceptance criteria

| Scenario | Pass condition |
| --- | --- |
| Zero-additional-cost adoption | Use an existing coding agent, a private repository on GitHub Free, Git, and local text search. Install the two skills, add a project connection, publish through the existing review workflow, and retrieve from a fresh session in another repo. Complete the flow without provisioning a service, running CI, or downloading an embedding model. |
| Adoption effort | Run the same real-plan scenarios with the blueprint and the closest existing option that fits each team's workflow. Record setup time, configuration and workflow changes, and upkeep after an upgrade. Compare correct answers with source citations, including after supersession. Demonstrate lower setup and upkeep with comparable results before claiming an advantage. |
| Independent adoption | A coding factory publishes plans and decisions after developer finalization. A second team uses RFCs and runbooks, review-required PRs, and organization-wide search. Both run identical toolkit and skill versions with zero shared code edits. |
| Upgrade | Upgrade both installations. Customer templates, instructions, configuration, content, and local integrations survive. Incompatible settings produce an actionable error. |
| End-to-end decision recall | Finalize a plan, publish it, and ask why from a fresh coding session. The answer cites the correct section and recorded rationale. Repeat after supersession and verify both current and historical answers. |
| Publication controls | A draft, changed approval revision, denied write, and conflicting edit cannot silently publish. Retrying a successful publication creates no duplicate. A pending PR stays pending. |
| Host portability | Exercise search and publication from Codex, Claude Code, and Cursor against a test repository. Record versions and distinguish manual invocation from automatic discovery. |
| Retrieval quality | In a labeled corpus, exact function names and error codes match within the top three. Conceptual questions retrieve the expected architecture sections. Excluded records never appear. Missing or conflicting evidence is disclosed. |
| Incremental build | With a compatible cache, changes to 1–5 Markdown files complete in under 45 seconds including restore and publication. No unchanged documents are re-embedded. Deleted content disappears. |
| Startup | With the artifact and model available locally, mount the index and complete the first hybrid query in under two seconds. Report download time separately. |
| Reproducibility | Record corpus size, runner hardware, model revision, cache state, and timings. Compare local and hosted results on the same source revision. |
| Recovery and isolation | Exercise cache loss, failed builds, an incompatible model, and stale results. A different customer's artifact is rejected. No binary database files appear in Git history. |

## 9. Delivery sequence

1. Ship the two skills, a setup example, and the minimal configuration needed to publish and search with Git and local text search.
2. Pilot the workflow with two projects and real plans. Measure adoption effort, publication fidelity, and correct recall across repositories and agent sessions.
3. Use missed or slow searches to decide whether teams need hybrid retrieval. Compare QMD with the text search baseline before selecting an indexing engine.
4. If the pilot justifies prebuilt indexes, deliver compatibility checks, incremental CI builds, and artifact distribution. Exercise private consumer access, recovery, and performance.
5. Add CLI or MCP integration where it reduces setup for customers. Verify host portability and configuration preservation on upgrade.

## 10. Engineering decisions still open

- **Storage engine.** LanceDB is the proposed candidate for a portable index combining vectors, BM25, metadata filtering, and rank fusion. Benchmark it against SQLite with sqlite-vec and FTS5. Verify index portability, retrieval quality, incremental updates, and cold startup before sign-off. Reconsider local Chroma or FAISS if the leading candidates fail the criteria.
- **Embedding model.** Use the 384-dimensional `all-MiniLM-L6-v2` as a benchmark candidate. Validate identifier retrieval, target languages, and first-query latency before selecting a default.
- **Artifact retention.** For the optional indexed deployment, evaluate GitHub Actions artifacts and caches first. Decide whether external runners require durable S3 or R2 distribution after testing retention, download time, and recovery.

## 11. Design references

- [Agent Skills specification](https://agentskills.io/specification) and host guidance for [Codex](https://developers.openai.com/codex/skills/), [Claude Code](https://code.claude.com/docs/en/skills), and [Cursor](https://cursor.com/docs/context/skills)
- [OpenSpec customization](https://github.com/Fission-AI/OpenSpec/blob/main/docs/customization.md) for separating project context from document-specific rules
- GitHub guidance on [reusable workflows](https://docs.github.com/en/actions/concepts/workflows-and-actions/reusing-workflow-configurations), [private workflow access](https://docs.github.com/en/actions/how-tos/reuse-automations/share-across-private-repositories), and [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
