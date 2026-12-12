# Product Requirements Document (PRD): Automated Knowledge Base for Coding Factory

**Status:** Draft for Review  
**Target Users:** Autonomous Coding Agents, Engineering Team, Product/Architecture Leads

## 1. Executive Summary & Problem Statement

### Problem

Our coding factory relies on Markdown (`.md`) plans, architecture specs, and documentation stored in GitHub. Currently, giving coding agents access to this knowledge presents a trade-off:

- Committing binary vector databases directly to Git causes rapid repository bloat, unreadable binary diffs, and unresolvable merge conflicts when multiple agents run concurrently.
- Building vector embeddings at agent startup introduces unacceptable latency and redundant compute costs every time a container or runner spins up.

### Solution

Treat plain-text Markdown files in Git as the single source of truth, and use GitHub Actions CI to incrementally compile a pre-indexed, serverless knowledge base artifact. Coding agents mount this ready-to-use database in milliseconds with zero startup embedding overhead.

## 2. Goals & Non-Goals

### Goals

- **Zero-Lag Agent Startup:** Agents must mount and query the knowledge base in under 2 seconds without running local embedding generation on boot.
- **Clean Git History:** Only human-readable `.md` files and indexing scripts are committed to Git. All binary database artifacts remain gitignored.
- **Fast Incremental Builds:** CI pipelines must only re-embed new or modified Markdown files rather than rebuilding the entire index on every commit.
- **High-Precision Retrieval:** Agents must be able to find both broad conceptual plans (semantic search) and exact code symbols/identifiers (keyword search), scoped by document status and type.

### Non-Goals

- Hosting or maintaining an external, always-on vector database server or managed SaaS instance.
- Real-time sub-second index updates prior to a Git commit/push.

## 3. Suggested Storage Engine: LanceDB (Proposed)

To meet the zero-infrastructure and fast-startup goals, LanceDB is suggested as the underlying storage and retrieval engine, subject to engineering sign-off.

### Rationale for Suggestion

- **Serverless & File-Based:** Stores data in local columnar `.lance` files that can be zipped, cached in GitHub Actions, and memory-mapped directly by agents with no background daemon.
- **Built-In Hybrid Search:** Natively supports both dense vector search and BM25 Full-Text Search (FTS) with Reciprocal Rank Fusion (RRF) inside a single local directory, eliminating the need to bundle separate vector and keyword engines.
- **Pre-Filtering Support:** Supports SQL-like `.where()` metadata filtering before similarity scoring.

### Alternatives Considered

- **SQLite (sqlite-vec + FTS5):** Similar single-file portability, though hybrid rank fusion and vector indexing require more custom glue code.
- **Chroma / FAISS (Local):** Easy to prototype, but lacks native, self-contained BM25 full-text indexing without pairing an external library.

## 4. System Architecture & Data Flow

1. **Authoring Layer (Git Repository)**

   Plans and documentation live in `/plans` and `/docs` as standard Markdown files with optional YAML frontmatter (`status: active | draft | deprecated`).

2. **Build Layer (GitHub Actions CI)**

   - Triggered automatically on pushes to `main` touching `/docs/**/*.md`, `/plans/**/*.md`, or the indexing script.
   - Restores the prior database artifact folder (e.g., `.lancedb/`) via GitHub Actions Cache.
   - Computes SHA-256 file hashes to detect added, modified, or deleted files.
   - Deletes stale records, embeds only changed content, updates the Full-Text Search (FTS) index, and publishes the updated folder to GitHub Cache and Artifacts.

3. **Consumption Layer (Coding Factory Runners)**

   - CI-based agents restore the pre-built database folder directly from GitHub Actions Cache.
   - External/containerized agents download the latest index artifact during container initialization.

## 5. Functional Requirements

### FR-1: Incremental Synchronization

- The indexer must track `file_path` and `file_hash` (SHA-256) per document.
- On CI execution, any file whose hash matches the existing database record must be skipped.
- Deleted or modified files must have their previous chunks purged from the index before inserting updated chunks.

### FR-2: Context-Preserving Markdown Chunking

- Documents must be parsed and split along `#` (H1) and `##` (H2) section boundaries rather than arbitrary character counts.
- The parser must ignore `#` characters inside fenced code blocks (```` ``` ```` or `~~~`) to prevent code comments from triggering false splits.
- Each chunk must be prefixed with its parent heading hierarchy (e.g., `[Payment Service > Webhook Retry Logic]`) prior to embedding so chunks retain document-level context.
- Sections exceeding 2,000 characters must gracefully split at paragraph boundaries (`\n\n`) while preserving the heading prefix.

### FR-3: Metadata Extraction & Pre-Filtering

- Every indexed chunk must store structured metadata fields:
  - `doc_type`: Derived from the root directory (`plans` vs. `docs`).
  - `status`: Parsed from optional YAML frontmatter (`active`, `draft`, `deprecated`), defaulting to `active`.
  - `file_path` & `header`: For source attribution and path-prefix filtering.
- Agents must be able to apply metadata pre-filters (e.g., `status = 'active' AND doc_type = 'plans'`) prior to search scoring.

### FR-4: Hybrid Search & Reranking

- The CI pipeline must build and serialize a BM25 Full-Text Search (FTS) index alongside dense semantic vector embeddings (e.g., 384-dimensional vectors via `all-MiniLM-L6-v2`).
- Agent queries must execute in hybrid mode, combining dense vector similarity and BM25 keyword matching, and merge results via Reciprocal Rank Fusion (RRF).

## 6. Logical Data Schema Specification

| Field Name | Logical Type | Description |
| --- | --- | --- |
| `file_path` | `string` | Relative path to the source Markdown file (e.g., `plans/auth-v2.md`) |
| `file_hash` | `string` | SHA-256 hash of the source file for incremental diffing |
| `doc_type` | `string` | Top-level category derived from directory (`plans` or `docs`) |
| `status` | `string` | Lifecycle state from YAML frontmatter (`active`, `draft`, `deprecated`) |
| `header` | `string` | Hierarchical section heading (`H1 > H2`) |
| `chunk_index` | `integer` | Sequential order of the chunk within the source file |
| `text` | `string` | Heading-prefixed Markdown content (indexed for BM25 FTS) |
| `vector` | `float[]` | Dense semantic embedding vector |

## 7. Success Metrics & Acceptance Criteria

- **Git Hygiene:** Zero binary database files present in Git commit history.
- **CI Build Efficiency:** Incremental CI runs modifying 1–5 Markdown files complete in under 45 seconds.
- **Agent Startup Latency:** Mounting the database artifact and executing the first hybrid query takes under 2 seconds.
- **Retrieval Quality:** Queries containing exact function names or error codes return exact symbol matches in the top 3 results while conceptual queries return relevant architectural sections.

## 8. Open Questions & Decisions Needed

1. **Database Sign-Off:** Confirm LanceDB as the storage engine vs. SQLite (sqlite-vec + FTS5).
2. **Agent Interface:** Expose search as a standard Python/Node SDK import, or wrap it in a local Model Context Protocol (MCP) server so any agent framework can call it natively?
3. **Artifact Retention & Storage:** GitHub Artifacts default to a 7–90 day retention window. If the factory scales beyond GitHub runners, should CI also sync the index artifact to an S3/R2 bucket for permanent distribution?
