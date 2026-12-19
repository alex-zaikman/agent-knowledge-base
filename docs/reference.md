# Reference

What the `agent-knowledge-base` command checks, stores, and reports. For a
first setup, start with the [setup guide](setup.md).

**On this page**

- [Commands](#commands)
- [Connection](#connection): `.knowledge.yaml` and environment variables
- [Configuration](#configuration): `.knowledge/config.yaml`
- [Documents](#documents): fields, the approved hash, IDs, and branches
- [Results](#results): search labels, the search result, and publication states

## Commands

| Command | What it does | Writes anything? |
| --- | --- | --- |
| `init` | Sets up a knowledge repository, or connects a coding repository with `--repository` and `--project`. | Missing files in the working tree only. Commits nothing. |
| `search` | Finds published documents for a question in plain words, ranked by meaning and by words, and by each `--term`. `--limit N` returns fewer documents. Updates the local index first. | The local index in the cache directory |
| `list` | Lists the published documents, one line each. | The local index in the cache directory |
| `build` | Gets the search index and the embedding model ready, so the next search downloads and embeds nothing. `--from FILE` starts from a zip of an index directory instead of the index published on GitHub. Needs no `project`. | The local index in the cache directory, and the model in the Hugging Face cache |
| `prune OWNER/REPO` | Deletes all but the two newest published indexes of a knowledge repository. The index workflow runs it; you rarely need to. | Deletes workflow artifacts on GitHub |
| `show` | Prints one document exactly as it was committed, by ID or path, or one section of it with `--section HEADING`. A plan that is pending review is found too; one whose pull request was closed without a merge is refused. | No |
| `approved-text` | Fetches an approved text from a file, an issue, or a merged pull request, and prints its hash and the `publish` command to run. With `--json`, prints `file`, `approved_hash`, `source`, `approved_by`, and `approved_at` as one object. | The text file you name |
| `config` | Shows the settings in effect and where each one comes from. | No |
| `publish` | Publishes an approved text, unchanged, as a pull request or a direct commit. | A branch and a pull request, or a commit |
| `mcp` | Serves `search` and `get_document` to an MCP client over standard input and output. Needs the `mcp` extra; see [MCP server](mcp.md). | No |

Run any command with `--help` for its options. A command exits with `0` when
it did what was asked, `1` when it stopped, and `2` on a usage error; a stop
always says why and suggests a correction.

## Connection

`.knowledge.yaml` at the root of the working repository:

| Field | Meaning |
| --- | --- |
| `repository` | Required. `owner/name` on GitHub, a Git URL, or `.` for the working repository itself. |
| `project` | Required. Letters, digits, `.`, `_`, `-`. |
| `ref` | Optional. The branch to read. Defaults to the knowledge repository's default branch. |

### Environment variables

An operator can set these per machine or per run, for example in CI. A
variable wins over the connection file.

| Variable | Sets | Default |
| --- | --- | --- |
| `AKB_REPOSITORY` | The knowledge repository | `repository` in `.knowledge.yaml` |
| `AKB_PROJECT` | The project | `project` in `.knowledge.yaml` |
| `AKB_REF` | The branch to read | `ref` in `.knowledge.yaml`, else the default branch |
| `AKB_CACHE_DIR` | Where clones and temporary worktrees are kept | `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base` |
| `AKB_SEARCH_SCOPE` | `project` or `collection` | `search.scope` in the configuration |
| `AKB_SEARCH_INCLUDE_RELATED` | `true` or `false` | `search.include_related` |
| `AKB_SEARCH_MAX_RESULTS` | A whole number of 1 or more | `search.max_results` |
| `AKB_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2`, or `hashed-words`, a word-hashing embedder for offline tests | `sentence-transformers/all-MiniLM-L6-v2` |

With `AKB_REPOSITORY` and `AKB_PROJECT` set, no connection file is needed.
`build` needs only the repository. A wrong value stops the command and names
the variable.

> [!IMPORTANT]
> The team's rules cannot be set from the environment: document types,
> directories, required fields, statuses, and the publication strategy come
> only from `.knowledge/config.yaml` in the knowledge repository. Whoever runs
> the command can choose what to search, but not how a publication is
> reviewed.

Run `agent-knowledge-base config` to see every value in effect and where it
comes from.

Every command first fetches the ref branch and the `knowledge/*` branches,
and nothing else. It then reads everything from the fetched commit of the ref
branch: configuration, instructions, templates, and documents.

> [!NOTE]
> Only committed, fetched content counts. A local edit to
> `.knowledge/config.yaml` has no effect until it is merged, and the content
> of an unmerged publication branch never changes a rule. If the fetch fails,
> the command stops; it never answers from an older copy.

A separate knowledge repository is cloned without a checkout into the cache
directory, under `<host>/<owner>/<name>`. Temporary worktrees for a
publication live under `work/` in the same cache and are removed when the
command ends. The cache is disposable.

## Configuration

`.knowledge/config.yaml` in the knowledge repository. This release supports
schema version `1`. The models in
[config.py](../src/agent_knowledge_base/config.py) define every field,
allowed value, and default.

Everything except `version` is optional. A file with only `version: 1`
behaves like this:

```yaml
version: 1            # required, no default
documents:
  plan:
    directory: plans
    path: "{id}.md"
  doc:
    directory: docs
    path: "{id}.md"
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

`documents` is replaced as a whole: a configuration
that sets it gets only the types it lists. Inside `lifecycle`, `publish`, and
`search`, each absent key takes its default.

| Field | Rule |
| --- | --- |
| `version` | Required. An integer in the supported set. |
| `documents.<type>` | The key matches `[a-z][a-z0-9-]*`. |
| `documents.<type>.directory` | Required. A relative path with no `..` segment, outside `.knowledge`, and not equal to or nested in another type's directory. |
| `documents.<type>.path` | Optional. Where a new document goes inside the directory; see [File layout](#file-layout). |
| `documents.<type>.template` | Optional. A path under `.knowledge/` that exists on the ref branch. A text published as this type must have the template's level-two headings. A section that does not apply still needs its heading; its body may be `n/a`. |
| `documents.<type>.required_metadata` | Optional. A list of frontmatter fields a new document of this type must carry. A field may be recorded as `n/a` when the developer says to record `n/a`. |
| `lifecycle.statuses` | Not empty, no value twice. |
| `lifecycle.default_status` | One of `statuses`. |
| `lifecycle.current` | Not empty. Every value is in `statuses`. |
| `lifecycle.historical` | Every value is in `statuses`. No value is also in `current`. |
| `publish.strategy` | `pull_request` or `direct_commit`. |
| `search.scope` | `project` or `collection`. |
| `search.include_related` | `true` or `false`. |
| `search.max_results` | An integer of 1 or more. |

### File layout

You choose the directory of each type and the path of new documents inside
it. `path` is a pattern; these placeholders are filled in at publication:

| Placeholder | Value | Example |
| --- | --- | --- |
| `{id}` | The document's ID | `PLAN-20261214-90b758` |
| `{slug}` | The title in lower case, with hyphens | `notifications-are-delivered-at-most-once` |
| `{year}`, `{month}` | The approval date | `2026`, `12` |
| `{project}` | The project that publishes | `agent-mesh` |

```yaml
documents:
  plan:
    directory: engineering/plans
    path: "{year}/{id}-{slug}.md"
  adr:
    directory: engineering/decisions
    path: "{project}/{slug}.md"
```

A pattern must end in `.md`, stay inside the directory, and use only these
placeholders. It applies to new documents only: a revision stays at its
document's path, and existing files are found wherever they are under the
directory, whatever their names. A pattern without `{id}` can produce a path
that is already taken; the command then stops and never overwrites a file.

These locations are fixed, so that the command always knows where to start:
`.knowledge.yaml` at the root of a coding repository, and
`.knowledge/config.yaml` and `.knowledge/instructions/` in the knowledge
repository.

### Errors

A broken rule stops every command with one line per rule:

```text
Configuration error: <field>: <what is wrong>. Suggested correction: <correction>.
```

> [!TIP]
> An unknown key is not an error. It is reported and ignored, so a later
> release can add keys without breaking this one.

The team's guidance in `.knowledge/instructions/publish.md` and `search.md`
shapes wording, language, and emphasis. It cannot relax a rule, define an
approval, select a destination, or change permissions.

## Documents

A document is a `.md` file inside a configured directory. Its type is the key
of that directory. Frontmatter is an optional YAML block between two `---`
lines; the approved body follows it.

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

Any other field is customer metadata. A revision keeps it, with its order and
comments.

- A document with no frontmatter, or no `status`, has the status
  `lifecycle.default_status`.
- A document with no `approved_hash` has **no approval record**, and search
  labels it so.
- A document with no `project` belongs to the whole collection and is in
  scope for every project.
- A document is **invalid** when `status` is not a configured status,
  `approved_hash` is not 64 hexadecimal characters, or a date is not
  `YYYY-MM-DD`. An invalid document is reported and never used as evidence.
- An entry in `supersedes`, `superseded_by`, or `related` is the `id` of
  another document, or its path when it has no `id`. Anything else, such as a
  URL, points outside the collection and is never followed.

### Approved hash

The canonical form of a text has every carriage return removed and ends with
exactly one line feed. `approved_hash` is the SHA-256 of that form in UTF-8,
so the same text gives the same hash however it was fetched. A published file
is the frontmatter block followed by the canonical text.
[tests/vectors](../tests/vectors) holds the expected values.

### ID and branch

A new document gets `<TYPE>-<YYYYMMDD>-<hash6>`: the type in upper case, the
approval date, and the first six characters of its first `approved_hash`. A
customer-supplied ID is used instead when given. An ID never changes.

A publication is pushed as the branch `knowledge/<id>/<hash12>`. The push is
made under an empty lease, so Git refuses it when the branch already exists;
that is what makes publishing the same text twice converge on one branch.

A publication branch has **landed** when the history of the ref branch
contains its hash. The check holds after a squash merge and after later
revisions, so a branch that is kept after its merge is never reported as
pending.

## Results

Labels in a search result:

| Label | Meaning |
| --- | --- |
| `current` | On the ref branch, with a status under `lifecycle.current`. |
| `historical` | On the ref branch, with a status under `lifecycle.historical`. |
| `pending review` | Only on an unmerged publication branch. |
| the status itself, such as `draft` | A status under neither list. Returned only when asked for. |
| `no approval record` | Has no `approved_hash`. Added next to one of the labels above. |

### How search ranks

Search reads a local LanceDB index of the fetched commit, kept under the cache
directory. Before every search the command brings it up to that commit and
to the open publication branches, embedding only the documents that changed;
a change of model, engine version, index format, `documents`,
`lifecycle.statuses`, or `lifecycle.default_status` starts it over. Invalid
documents are never indexed.

The index also holds each document's ID, title, status, approval hash, and
links. `list`, the labels, "superseded by", and the links a search follows
are answered from it. Git is read only for the text of the documents a
search returns.

- The project, type, status, and path filters apply first, so an excluded
  document never takes a place in the result.
- Every word of the question and every `--term` feeds a BM25 full-text search.
  It reads the title, the text, and the values of the frontmatter. Field
  names and the status are not searched: use `--status` for a status.
- A `--term` of several words matches them next to each other and in that
  order. Case and word endings are ignored, so `retry policy` also finds
  "Retry policies". Quotes and other punctuation are not syntax.
- The question also feeds a vector search with the embedding model. A passage
  counts from a cosine similarity of 0.3 up. A `--term` alone is matched by
  its words only.
- A document matches when either search finds it. Documents are ordered by
  Reciprocal Rank Fusion of the two rankings (k = 60), then cut at
  `search.max_results`, or at `--limit` when that is lower.
- A result carries what an agent needs to choose what to read, not the
  documents: each document's labels and link, and only the sections that
  matched, each with one line of its text. `show` returns the text.

### The published index

Whenever the index would be built from empty, the command first looks for one
the knowledge repository's CI published, and brings that one up to the
fetched commit instead. The [setup guide](setup.md#publish-the-search-index-from-ci)
shows the workflow.

- **Where.** The newest workflow artifact named `agent-knowledge-base-index`
  of a repository on `github.com`, read through `gh`.
- **Trust.** Only an artifact that has not expired, from a run on the default
  branch of the repository itself. A branch or a fork cannot supply one.
- **Compatibility.** The index records the repository, the index format, the
  LanceDB and fastembed versions, the model and its revision, and the
  configuration values listed above. One that differs in any of them is not
  installed. The toolkit version is not among them, so a release that changes
  none of them keeps using the index an older release published.
- **Never required.** No `gh`, no login, no artifact, a failed download, or
  an incompatible index each cost only the time of a local build. `index` in
  the result, and the notice under a search, say which index was used or why
  none was.
- **Evidence only.** Rows of an index decide which documents match and in
  what order. The text of every result is read from Git at the fetched
  commit, so an index cannot put words into an answer.

Once the index and the model are in place, a first search in a fresh process
over 1,000 documents takes 1.5 to 2.0 s on a GitHub-hosted Linux runner and
1.6 to 1.8 s on macOS arm64, about half of it loading LanceDB. The
[MCP server](mcp.md) loads it once and answers later searches without that
cost.

### Search result

`search --json` and `list --json` print one object, and the MCP `search` tool
returns the same object. Fields are added in minor releases; a removal or a
rename is a major release.

| Field | Meaning |
| --- | --- |
| `revision`, `ref` | The fetched commit that was searched, and its branch. |
| `total_matched` | Documents that matched before the cut at `search.max_results` or `--limit`. |
| `truncated` | `true` when matches were left out by that cut. |
| `documents` | The documents returned; see below. |
| `invalid_documents` | `[path, reason]` pairs: documents that failed validation and were not used. |
| `unresolved_links` | Links that name no document of the repository, not followed. |
| `closed_publications` | Publication branches left out because their pull request was closed without a merge. |
| `instructions` | The team's guidance from `.knowledge/instructions/search.md`, for wording and emphasis only. |
| `unknown_keys` | Configuration keys this release does not know, ignored. |
| `ranked` | `true` for a search: documents are in the order of their fused score. `false` for `list`, ordered by path. |
| `index` | What the search had to do to the local index first: `revision`, `rebuilt` (why it was built from empty, or `null`), `embedded` and `removed` document counts, `invalid` documents, and `published_index` (one sentence on the published index it started from or why it used none; `null` when the local index was already usable). |

`build --json` prints the `index` object alone, with two more fields for a
workflow: `directory`, the index directory to upload, and `artifact_name`.

Each entry of `documents`:

| Field | Meaning |
| --- | --- |
| `path`, `id`, `title`, `type`, `project` | Where the document is and what it is. `id` and `project` can be `null`. `project` is text, also when the frontmatter holds a number. |
| `labels` | See the labels above. |
| `revision`, `link` | The commit the document was read at, and its permanent link when the host's link format is known. |
| `matched_terms` | The terms found in the document. |
| `sections` | The sections that hold a term or a passage the index ranked: each one's `heading`, `lines`, `anchor`, and `excerpt`, one line of its text cut at 240 characters. A section's link is the document's `link`, `#`, and the `anchor`; the command's text output prints it whole. Empty for `list` and for a document that matched only in its frontmatter. |
| `score` | The document's Reciprocal Rank Fusion score; `null` for a document reached through a link or listed. |
| `superseded_by` | Documents that replace this one. |
| `reached_through` | `null` for a match; for a document reached through a link, the link field and the document it came from. |
| `branch`, `pull_request` | For a plan awaiting review, its publication branch and pull request. |

States of a publication:

| State | Meaning |
| --- | --- |
| `pending review` | A pull request is open and not merged. |
| `published` | This run committed the document to the ref branch. |
| `already published` | The same approved text was on the ref branch before this run. |
| `branch pushed, no pull request` | The publication branch is pushed and no pull request is open. |
| `not published` | Nothing was published by this run. A reason follows. |
