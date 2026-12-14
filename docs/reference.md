# Reference

What the `agent-knowledge-base` command checks, stores, and reports. For a
first setup, start with the [setup guide](setup.md).

**On this page**

- [Commands](#commands)
- [Connection](#connection): `.knowledge.yaml`
- [Configuration](#configuration): `.knowledge/config.yaml`
- [Documents](#documents): fields, the approved hash, IDs, and branches
- [Results](#results): search labels and publication states

## Commands

| Command | What it does | Writes anything? |
| --- | --- | --- |
| `init` | Sets up a knowledge repository, or connects a coding repository with `--repository` and `--project`. | Missing files in the working tree only. Commits nothing. |
| `search` | Finds published documents by the words of a question or by exact `--term`s. | No |
| `show` | Prints one document exactly as it was committed. | No |
| `approved-text` | Fetches an approved text from a file, an issue, or a merged pull request, and prints its hash and the `publish` command to run. | The text file you name |
| `publish` | Publishes an approved text, unchanged, as a pull request or a direct commit. | A branch and a pull request, or a commit |

Run any command with `--help` for its options. A command exits with `0` when
it did what was asked and `1` when it stopped; a stop always says why and
suggests a correction.

## Connection

`.knowledge.yaml` at the root of the working repository:

| Field | Meaning |
| --- | --- |
| `repository` | Required. `owner/name` on GitHub, a Git URL, or `.` for the working repository itself. |
| `project` | Required. Letters, digits, `.`, `_`, `-`. |
| `ref` | Optional. The branch to read. Defaults to the knowledge repository's default branch. |

Every command first fetches the ref branch and the `knowledge/*` branches,
and nothing else. It then reads everything from the fetched commit of the ref
branch: configuration, instructions, templates, and documents.

> [!NOTE]
> Only committed, fetched content counts. A local edit to
> `.knowledge/config.yaml` has no effect until it is merged, and the content
> of an unmerged publication branch never changes a rule. If the fetch fails,
> the command stops; it never answers from an older copy.

A separate knowledge repository is cloned without a checkout to
`${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/<host>/<owner>/<name>`.
Temporary worktrees for a publication live under `work/` in the same cache
and are removed when the command ends.

## Configuration

`.knowledge/config.yaml` in the knowledge repository. This release supports
schema version `1`. The exact schema, with every field and default, is
[config-v1.json](../src/agent_knowledge_base/schema/config-v1.json).

Everything except `version` is optional. A file with only `version: 1`
behaves like this:

```yaml
version: 1            # required, no default
documents:
  plan:
    directory: plans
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

`documents` is replaced as a whole: a configuration
that sets it gets only the types it lists. Inside `lifecycle`, `publish`, and
`search`, each absent key takes its default.

| Field | Rule |
| --- | --- |
| `version` | Required. An integer in the supported set. |
| `documents.<type>` | The key matches `[a-z][a-z0-9-]*`. |
| `documents.<type>.directory` | Required. A relative path with no `..` segment, outside `.knowledge`, and not equal to or nested in another type's directory. |
| `documents.<type>.template` | Optional. A path under `.knowledge/` that exists on the ref branch. A text published as this type must have the template's level-two headings. |
| `documents.<type>.required_metadata` | Optional. A list of frontmatter fields a new document of this type must carry. |
| `lifecycle.statuses` | Not empty, no value twice. |
| `lifecycle.default_status` | One of `statuses`. |
| `lifecycle.current` | Not empty. Every value is in `statuses`. |
| `lifecycle.historical` | Every value is in `statuses`. No value is also in `current`. |
| `publish.strategy` | `pull_request` or `direct_commit`. |
| `search.scope` | `project` or `collection`. |
| `search.include_related` | `true` or `false`. |
| `search.max_results` | An integer of 1 or more. |

A broken rule stops every command with one line per rule:

```text
Configuration error: <field>: <what is wrong>. Suggested correction: <correction>.
```

> [!TIP]
> An unknown key is not an error. It is reported and ignored, so a later
> release can add keys without breaking this one.

Customer guidance in `.knowledge/instructions/publish.md` and `search.md`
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

States of a publication:

| State | Meaning |
| --- | --- |
| `pending review` | A pull request is open and not merged. |
| `published` | This run committed the document to the ref branch. |
| `already published` | The same approved text was on the ref branch before this run. |
| `branch pushed, no pull request` | The publication branch is pushed and no pull request is open. |
| `not published` | Nothing was published by this run. A reason follows. |
