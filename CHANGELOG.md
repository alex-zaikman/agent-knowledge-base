# Changelog

One version covers everything in this repository. Releases are Git tags
`vMAJOR.MINOR.PATCH` and follow semantic versioning: a major release drops a
supported configuration schema version or changes a documented behavior
incompatibly.

## Unreleased

- A required publication field can be recorded as `n/a` when the developer
  says to record `n/a`. A missing template section can be added with body
  `n/a` and approved again. The command still refuses a missing value or
  heading, and the agent still never invents `n/a` or adds the sections.

## 0.3.2

- The PyPI page shows the README's two diagrams as pictures. `just diagrams`
  draws them from the README, and `just ci` fails when a diagram changed
  since its picture was drawn.

## 0.3.1

- The PyPI page links to the documentation, the changelog, and the issue
  tracker, lists keywords and supported Python versions, and shows the README
  with working links.
- Install instructions, both skills, and the message for a missing `mcp`
  extra install the release from PyPI. Installing from Git stays documented
  for a commit that is not released.

## 0.3.0

- A release workflow publishes a version tag to PyPI through trusted
  publishing, after `just ci` and the maintainer's approval. A manual run
  rehearses on TestPyPI. This is the first version published to PyPI.
- `CONTRIBUTING.md`, `SECURITY.md`, and `docs/usage.md` say how to contribute,
  how to report a vulnerability privately, and how to use the tools day to
  day. `just ci` also checks that every relative link in the Markdown
  resolves.
- Search runs on LanceDB: BM25 full-text and vector search with
  `sentence-transformers/all-MiniLM-L6-v2`, fused by Reciprocal Rank Fusion.
  `git grep` no longer ranks anything. `search`, `list`, and the MCP `search`
  tool read a local index of the fetched commit, updated before every search
  by embedding only what changed.
- The index holds the values of a document's frontmatter, not the field names
  or the status. A question that contains a word such as "status" or
  "active" no longer matches every document. The index format is now 2, so
  an index built before this is rebuilt on the next search.
- The index holds each document's ID, title, approval, and links, so `list`,
  the labels, "superseded by", and followed links are answered from it. Git
  is read only for the text of the documents a search returns. On 1,000
  documents `list` went from 32 s to about 1 s. `list --json` entries have
  `metadata: null` and no `sections`. The index format is now 3.
- A `--term` of several words matches them in that order; quotes no longer
  stop the search with an error.
- The MCP tools publish an output schema, which says what each field and
  label means, and every result is checked against it. Tool descriptions say
  when to use each tool, and the evidence rule once per tool. A refusal no
  longer names a command-line flag or the `list` command; an unknown status
  is refused with the configured ones instead of matching nothing. Output
  reads "the team's guidance" where it read "customer guidance".
- The `knowledge-search` skill triggers on questions about decisions, not
  on every change to code, shows a sample of the output, and explains every
  label in one table. The `knowledge-publish` skill no longer runs `init`;
  setting up is the developer's step.
- A search result is less than half its former size as JSON. Each document
  lists only the sections that matched, each with an `excerpt`, one line of
  its text, and an `anchor` in place of its `link`; `matched` and `ancestry`
  are gone from a section, and `metadata` from a document. A term counts as
  found where a word starts with it, so `one` is no longer found in "zone". `search --limit N` and the MCP `limit` argument return fewer
  documents. `show --section HEADING` and the MCP `section` argument of
  `get_document` return one section.
- A knowledge repository can publish its index from CI. `init` creates
  `.github/workflows/knowledge.yml`, which calls the reusable workflow
  `knowledge-index.yml` of this repository: every push to the default branch
  updates the index and uploads it as the artifact
  `agent-knowledge-base-index`. A machine with no index downloads the newest
  one through `gh` and embeds only what changed since. Without one, or
  without `gh`, it builds locally and says why.
- `agent-knowledge-base build` gets the index and the model ready ahead of
  time, needs no `project`, and takes `--from FILE` to start from a zip of an
  index directory. `prune OWNER/REPO` deletes all but the two newest
  published indexes.
- An index is tied to the index format, the LanceDB and fastembed versions,
  the model, and the configuration, not to the toolkit release. `lancedb`
  0.42.1 and `fastembed` 0.10.0 are pinned exactly; a release that moves
  either pin, the model, or the format says so here, and the workflow tag in
  the knowledge repository should move with it.
- The search result gains `index`, with `published_index`, and each document
  a `score`; `ranked` is `true` for a search.
- `AKB_EMBEDDING_MODEL` selects the model; `hashed-words` needs no download.
- `lancedb` and `fastembed` are dependencies. Intel macOS is no longer
  supported, and Python 3.15 waits for onnxruntime to publish wheels for it.
- A search reads from Git only the documents it returns. It read every
  document that matched, so a question with a word most documents hold took
  27 s on 1,000 documents; it now takes 1.5 s.

## 0.2.0

Supported configuration schema versions: 1.

- `agent-knowledge-base mcp`: a local, read-only MCP server with two tools,
  `search` and `get_document`, installed with the `mcp` extra. It calls the
  same engine as the command, fetches on every call, and cannot publish.
- `approved-text --json`.
- `show` refuses a plan whose pull request was closed without a merge, as
  `search` already left it out. It used to print it as pending review.
- A revision from an earlier search, refused once the branch has moved, now
  says to search again.
- Two runs that publish the same text at once both report its pull request.
  The slower one used to report a pushed branch without one.
- Examples of a team's own skill and script in `examples/`.
- CI on Linux and macOS, through `just ci`; lint and format checks in
  `just check`; `just install-check` for an install with no credential.
- The hosts record for Codex, Claude Code, and Cursor in `docs/hosts.md`.

## 0.1.0

Supported configuration schema versions: 1.

- The `agent-knowledge-base` command: `init`, `search`, `list`, `show`,
  `approved-text`, `publish`, and `config`. It carries every rule that must
  hold exactly.
- `knowledge-publish` and `knowledge-search` skills in the Agent Skills
  format, verified on Claude Code. They call the command and keep only the
  judgment: whether a text is approved, what it is, and how to answer.
- The `.knowledge.yaml` connection file and configuration schema version 1.
- A `path` pattern per document type, so a team chooses its own file layout.
- `AKB_` environment variables for the connection, the cache directory, and
  search preferences. The team's rules are read only from the knowledge
  repository.
- Starter configuration, instructions, and templates, the setup guide, and
  the rules reference.
