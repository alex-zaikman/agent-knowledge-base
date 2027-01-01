[![](../assets/mark.svg) Takdiff](../README.md) / [Setup](setup.md) · [Usage](usage.md) · [Search](search.md) · [Hosts](hosts.md) · [MCP](mcp.md) · **Reference**

# Reference

<img align="right" width="20%" src="../assets/avatars/archive-close.jpg" alt="A blueprint selected from the archive.">

Look up a Takdiff command, a configuration field, or a result label.
For a first installation, follow the [setup guide](setup.md).

- [Commands](#commands) and what they write
- [Connection](#connection) through `.knowledge.yaml` and environment variables
- [Configuration](#configuration) in `.knowledge/config.yaml`
- [Documents](#documents), including IDs, branches, and the approved hash
- [Results](#results), including labels, ranking, and publication states

## Commands

| Command | What it does | Writes anything? |
| --- | --- | --- |
| `init` | Sets up a knowledge repository, or connects a coding repository to one. | Missing files in the working tree only. Commits nothing. |
| `search` | Finds published documents for a question in plain words and for each `--term`. Updates the local index first. | The local index in the cache directory |
| `list` | Lists the published documents, one line each. | The local index in the cache directory |
| `show` | Prints one document exactly as it was committed, or one section of it. | No |
| `approved-text` | Prints the hash that identifies a text in a file, and the `publish` command to run. | No |
| `verify-approvals --base COMMIT` | Verify changed decision hashes and enforce the trusted base commit’s review policy. Run in the knowledge checkout. | No |
| `publish` | Publishes a text, unchanged, as a pull request or a direct commit. | A branch and a pull request, or a commit |
| `build` | Gets the search index and the embedding model ready, so the next search downloads and embeds nothing. Needs no `project`. | The local index in the cache directory, and the model in the Hugging Face cache |
| `prune OWNER/NAME` | Deletes all but the two newest published indexes of a knowledge repository. The index workflow runs it. | Deletes workflow artifacts on GitHub |
| `config` | Shows the settings in effect and where each one comes from. | No |
| `mcp` | Serves `search` and `get_document` to an MCP client over standard input and output. Needs the `mcp` extra; see [MCP server](mcp.md). | No |

Every command takes `--help`. Before the command name, `-C DIRECTORY` runs it
as if started in that directory, and `--version` prints the version. A
command exits with `0` when it did what was asked, `1` when it stopped, and
`2` on a usage error. A stop always says why and suggests a correction.

### `init`

| Flag | Meaning |
| --- | --- |
| none | Set up a knowledge repository in this checkout: the starter files under `.knowledge/`, the index workflow, and each type's directory. |
| `--with-plans` | In a knowledge repository that has no configuration yet, also define the `plan` type, which keeps whole plans. |
| `--with-docs` | The same for the `doc` type, which keeps reference documents. |
| `--repository REPOSITORY`, `--project PROJECT` | Connect this coding repository: write `.knowledge.yaml` and add the workflow instructions once. They go together, and not with the two flags above. |
| `--ref REF` | With `--repository`: the branch to read. |

`init` never overwrites a file. It reports each one as `created`, `kept`, or
`kept, differs from the starter`. When a configuration already exists,
`--with-plans` and `--with-docs` change nothing and say so: add the type by
hand, as [Optional types](#optional-types) shows.

### `search` and `list`

| Flag | Meaning |
| --- | --- |
| `QUESTION` | `search` only. A question in plain words. Short and common words are dropped. |
| `--term TERM` | `search` only. A word, or a phrase to match in that order. Repeatable. |
| `--limit N` | `search` only. Return this many documents at most, best first. |
| `--brief` | `search` only. One line per document, without what an agent cites. |
| `--type TYPE` | Only documents of this configured type. |
| `--status STATUS` | Also return documents with this status. Repeatable. |
| `--historical` | Also return superseded and deprecated documents. |
| `--path-prefix PATH` | Only documents under this path. |
| `--all-projects` | Every project, not only this one. |
| `--json` | Print the [search result](#search-result) as JSON. |

`search` needs a question or at least one term. Without `--brief` or
`--json`, it prints for each document its labels, ID, title, and path, a
`Type:` line, the matched terms, a `Read it:` command, and one source line
for the document and for each section that matched.

### `show`

| Argument | Meaning |
| --- | --- |
| `NAME` | The document's ID or path. |
| `--revision COMMIT` | A commit a search result named. The latest fetched commit when omitted. |
| `--section HEADING` | Print this section only: its heading, or the fragment of its link. |

A document that is pending review is found too. One whose pull request was
closed without a merge is refused, and so is a path outside the configured
directories.

### `approved-text`

`approved-text new` reserves a private temporary directory and prints a
single-use file path. Write the confirmed text there, get its hash with
`approved-text file`, then add `--temporary` to the printed publish command.

`approved-text constraints FILE` prints only the original Markdown of
the single nonempty `## Constraints` section, excluding the heading itself. It includes nested headings
and ignores headings inside code fences. It uses the same line ending
normalization as the approved text. Pass `--temporary` only for a path
reserved with `approved-text new`. Use `--hash-only` to print just the hash for review. A ticket can supply just this section.

`approved-text file FILE` reads a text from a file. It prints
`Approved hash:`, the hash that identifies the text, and a `Publish with:`
line: the `publish` command with the file and the hash, and `TYPE` and `URL`
to fill in. With `--json` it prints `file` and `approved_hash` as one object.

### `publish`

The full text must match the confirmed hash. By default that is the only
approval check. A matching hash proves text integrity, not who approved it.
When `publish.require_independent_approval` is true, decisions also require
a [reviewer record](setup.md#require-independent-approval) for the exact
source on the default branch. That record selects the constraints or full text.
`verify-approvals` uses the base configuration even if the change disables
the setting. On initial setup it uses the proposed configuration.
`--approved-by` and `--approved-at` describe the confirmation only.
Publication requires the default branch. A different ref is for reading.

| Argument | Meaning |
| --- | --- |
| `FILE` | The text to publish. |
| `--temporary` | Consume the path from `approved-text new`. The file and empty directory are removed at read time, even if publication fails. Without this flag the file is kept. |
| `--type TYPE` | Required. A document type the configuration defines. |
| `--guidance` | Print the type's template and the team's publishing guidance, and publish nothing. Needs only `--type`. |
| `--approved-hash HASH` | Required to publish. The hash `approved-text` printed. The file must still match it. |
| `--source URL` | Required to publish. The URL of the ticket the text belongs to, or of the text itself. |
| `--approved-by NAME` | Who approved it. Otherwise the signed-in GitHub account, else the Git user name. |
| `--approved-at DATE` | The approval date, `YYYY-MM-DD`. Today when omitted. |
| `--title TITLE` | A title, for a text with no level-one heading. |
| `--issue ID` | The ticket's identifier, when the source is not an issue URL. |
| `--tag TAG` | A tag. Repeatable. |
| `--meta KEY=VALUE` | Another frontmatter field. Repeatable. |
| `--id ID` | An ID of your own, in place of the generated one. |
| `--revises ID` | The published document this text amends. The file keeps its path and ID. |
| `--supersedes ID` | A document this text replaces. Repeatable. Not together with `--revises`. |
| `--json` | Print the result as JSON. |

A type the configuration does not define is refused with the configured
types, and nothing is published. That holds for `--guidance` too.

### `build`

| Flag | Meaning |
| --- | --- |
| `--from FILE` | Start from a zip of an index directory another build made, not from the index published on GitHub. |
| `--json` | Print the report as JSON, with `directory` and `artifact_name` for a workflow to upload. |

## Connection

`.knowledge.yaml` at the root of the working repository:

| Field | Meaning |
| --- | --- |
| `repository` | Required. `owner/name` on GitHub, or a Git URL. A repository of its own: the working repository is refused, whether it is named as `.`, as `owner/name`, by URL, or by path. Only `build` accepts it, in a checkout of the knowledge repository, as the index workflow runs it. |
| `project` | Required. Letters, digits, `.`, `_`, `-`. |
| `ref` | Optional. The branch to read. Defaults to the knowledge repository's default branch. |

### Environment variables

An operator can set these per machine or per run, for example in CI. A
variable wins over the connection file.

| Variable | Sets | Default |
| --- | --- | --- |
| `TAKDIFF_REPOSITORY` | The knowledge repository | `repository` in `.knowledge.yaml` |
| `TAKDIFF_PROJECT` | The project | `project` in `.knowledge.yaml` |
| `TAKDIFF_REF` | The branch to read | `ref` in `.knowledge.yaml`, else the default branch |
| `TAKDIFF_CACHE_DIR` | Where the clone, the index, and temporary worktrees are kept | `${XDG_CACHE_HOME:-$HOME/.cache}/takdiff` |
| `TAKDIFF_SEARCH_SCOPE` | `project` or `collection` | `search.scope` in the configuration |
| `TAKDIFF_SEARCH_INCLUDE_RELATED` | `true` or `false` | `search.include_related` |
| `TAKDIFF_SEARCH_MAX_RESULTS` | A whole number of 1 or more | `search.max_results` |
| `TAKDIFF_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2`, or `hashed-words`, a word-hashing embedder for offline tests | `sentence-transformers/all-MiniLM-L6-v2` |

With `TAKDIFF_REPOSITORY` and `TAKDIFF_PROJECT` set, no connection file is needed.
`build` needs only the repository. A wrong value stops the command and names
the variable.

> [!IMPORTANT]
> The team's rules cannot be set from the environment: document types,
> directories, required fields, statuses, and the publication strategy come
> only from `.knowledge/config.yaml` in the knowledge repository. Whoever runs
> the command can choose what to search, but not what is stored or how a
> publication is reviewed.

Run `takdiff config` to see every value in effect and where it
comes from.

Every command first fetches the ref branch and the `knowledge/*` branches,
and nothing else. It then reads everything from the fetched commit of the ref
branch: configuration, instructions, templates, and documents.

> [!NOTE]
> Only committed, fetched content counts. The content of an unmerged
> publication branch never changes a rule. If the fetch fails, the command
> stops; it never answers from an older copy.

The knowledge repository is cloned without a checkout into the cache
directory, under `<host>/<owner>/<name>`. Temporary worktrees for a
publication live under `work/` in the same cache and are removed when the
command ends. The cache is disposable.

## Configuration

`.knowledge/config.yaml` in the knowledge repository. This release supports
schema version `1`. The models in
[config.py](../src/takdiff/config.py) define every field,
allowed value, and default.

Everything except `version` is optional. A file with only `version: 1`
behaves like this:

```yaml
version: 1            # required, no default
documents:
  decision:
    directory: decisions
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

The configuration `init` writes also gives `decision` a template and required
fields:

```yaml
documents:
  decision:
    directory: decisions
    template: templates/decision.md
    required_metadata: [project, status]
```

`documents` is replaced as a whole: a configuration that sets it gets only
the types it lists. Inside `lifecycle`, `publish`, and `search`, each absent
key takes its default.

| Field | Rule |
| --- | --- |
| `version` | Required. An integer in the supported set. |
| `documents.<type>` | The key matches `[a-z][a-z0-9-]*`. |
| `documents.<type>.directory` | Required. A relative path with no `..` segment, outside `.knowledge`, and not equal to or nested in another type's directory. |
| `documents.<type>.path` | Optional. Where a new document goes inside the directory; see [File layout](#file-layout). |
| `documents.<type>.template` | Optional. A path under `.knowledge/` that exists on the ref branch. A text published as this type must have the template's level-two headings, and may have others. A section that does not apply still needs its heading; its body may be `n/a`. A type with no template accepts any text. |
| `documents.<type>.required_metadata` | Optional. A list of frontmatter fields a new document of this type must carry. A field may be recorded as `n/a` when the developer says to record `n/a`. |
| `lifecycle.statuses` | Not empty, no value twice. |
| `lifecycle.default_status` | One of `statuses`. |
| `lifecycle.current` | Not empty. Every value is in `statuses`. |
| `lifecycle.historical` | Every value is in `statuses`. No value is also in `current`. |
| `publish.strategy` | `pull_request` or `direct_commit`. |
| `publish.require_independent_approval` | Boolean, default `false`. Require a separate reviewer record for decisions. |
| `search.scope` | `project` or `collection`. |
| `search.include_related` | `true` or `false`. |
| `search.max_results` | An integer of 1 or more. |

### Optional types

A type is on when `documents` defines it. Only documents of a configured type
are published, indexed, listed, shown, or returned by the MCP tools; a file
in any other directory is ignored. `init --with-plans` and `init --with-docs`
write these two definitions into a new configuration, and you can add them,
or a type of your own, by hand:

```yaml
documents:
  plan:
    directory: plans
    required_metadata: [project, issue, status]
  doc:
    directory: docs
```

Changing `documents` starts the search index over on each machine.

### File layout

You choose the directory of each type and the path of new documents inside
it. `path` is a pattern; these placeholders are filled in at publication:

| Placeholder | Value | Example |
| --- | --- | --- |
| `{id}` | The document's ID | `DECISION-20261214-90b758` |
| `{slug}` | The title in lower case, with hyphens | `notifications-are-delivered-at-most-once` |
| `{year}`, `{month}` | The approval date | `2026`, `12` |
| `{project}` | The project that publishes | `agent-mesh` |

```yaml
documents:
  decision:
    directory: engineering/decisions
    path: "{year}/{id}-{slug}.md"
  adr:
    directory: engineering/adr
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
id: DECISION-20261212-50d858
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

`issue` is taken from a `source` that is an issue URL, or from `--issue`. Any
other field is customer metadata. A revision keeps it, with its order and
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
contains its hash in a document of the type the branch proposes. The check
holds after a squash merge and after later revisions, so a branch that is
kept after its merge is never reported as pending. The same text landed under
another type does not count: a decision stays `pending review` while its text
is on the ref branch as a plan.

### One publication per text and type

A publication is identified by its text's hash within its type. Publishing a
text again under the same type returns the earlier publication: the document
on the ref branch, or its open pull request. The same text under another type
is a publication of its own.

A new document whose `source` and project match a published document of the
same type is refused until `--revises` or `--supersedes` says how the two
relate. Documents of other types do not count, so a ticket can have a
decision and, where plans are on, its plan.

## Results

### Labels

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
  documents: each document's type, labels, and link, and only the sections
  that matched, each with one line of its text. `show` returns the text.

### The published index

Whenever the index would be built from empty, the command first looks for one
the knowledge repository's CI published, and brings that one up to the
fetched commit instead. The [setup guide](setup.md#publish-the-search-index-from-ci)
shows the workflow.

- **Where.** The newest workflow artifact named `takdiff-index`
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
| `labels` | See [Labels](#labels). |
| `revision`, `link` | The commit the document was read at, and its permanent link when the host's link format is known. |
| `matched_terms` | The terms found in the document. |
| `sections` | The sections that hold a term or a passage the index ranked: each one's `heading`, `lines`, `anchor`, and `excerpt`, one line of its text cut at 240 characters. A section's link is the document's `link`, `#`, and the `anchor`; the command's text output prints it whole. Empty for `list` and for a document that matched only in its frontmatter. |
| `score` | The document's Reciprocal Rank Fusion score; `null` for a document reached through a link or listed. |
| `superseded_by` | Documents that replace this one. |
| `reached_through` | `null` for a match; for a document reached through a link, the link field and the document it came from. |
| `branch`, `pull_request` | For a document awaiting review, its publication branch and pull request. |

### Publication states

`publish` prints a result block, and with `--json` the same values as one
object:

```text
Publication: <state>
Document: <id> (<path>)
Approved hash: <hash>
Base revision: <short commit> (<branch>)
Commit: <commit, or none>
Link: <link, or none>
```

A `Reason:` line follows when nothing was published, and a `Note:` line when
the command has something to add.

| State | Meaning |
| --- | --- |
| `pending review` | A pull request is open and not merged. |
| `published` | This run committed the document to the ref branch. Only with `publish.strategy: direct_commit`. |
| `already published` | The same text was on the ref branch, under this type, before this run. |
| `branch pushed, no pull request` | The publication branch is pushed and no pull request is open. Open it from the link. |
| `not published` | Nothing was published by this run. A reason follows. |

On GitHub, the `pull_request` strategy opens the pull request through the
signed-in `gh`. Without it, the result is `branch pushed, no pull request`
with a link that opens one. On another Git host, the branch is pushed and no
link is known.
