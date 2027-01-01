[![](../assets/mark.svg) Takdiff](../README.md) / [Setup](setup.md) · [Usage](usage.md) · [Search](search.md) · [Hosts](hosts.md) · **MCP** · [Reference](reference.md)

# MCP server

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="../assets/avatars/file.gif">
  <img align="right" width="20%" src="../assets/avatars/file.jpg" alt="A mechanical arm lifts a blueprint.">
</picture>

Give an [MCP](https://modelcontextprotocol.io/) client read-only access to
Takdiff over standard input and output. Use `search` to find a decision and
`get_document` to read it at the revision you found. Both tools use the
same engine, labels, and checks as the CLI.

**On this page**

1. [When to use it](#when-to-use-it)
2. [Install](#install)
3. [The two tools](#the-two-tools)
4. [What read-only means](#what-read-only-means)
5. [Errors](#errors)

## When to use it

| Use | When |
| --- | --- |
| The `knowledge-search` skill | Your agent loads Agent Skills. The skill also chooses search terms, reads the decisions it cites, and ends its answer with the command's citation block. |
| The MCP server | Your agent or tool speaks MCP but does not load skills, or you want search available to every session without installing skills in each repository. |

Publishing has no MCP tool. A publication needs the developer's yes on the
exact text, which the `knowledge-publish` skill owns.

## Install

The server needs the optional `mcp` extra:

```sh
uv tool install --force "takdiff[mcp]==0.6.1"
```

Without the extra, `takdiff mcp` stops and prints this command.

Run it in a connected repository, or pass the repository with `-C`:

```sh
takdiff -C /path/to/your-app mcp
```

The repository is fixed when the server starts. Every tool call then reads the
connection, fetches the knowledge repository, and reads the fetched commit,
exactly as a command does. [Hosts](hosts.md) has the configuration for Codex,
Claude Code, and Cursor.

## The two tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search` | `question`, `terms`, `type`, `statuses`, `historical`, `path_prefix`, `all_projects`, `limit` | The object `takdiff search --json` prints. [Search result](reference.md#search-result) describes its fields. |
| `get_document` | `name` (an ID or a path), `revision`, `section` | `path`, `id`, `title`, `type`, `project`, `metadata` (the whole frontmatter), `labels`, `revision`, `text`, `branch`, `pull_request`, `section` |

The arguments are the command's flags:

| Argument | Flag |
| --- | --- |
| `question` | the question |
| `terms` | `--term`, once per entry |
| `type` | `--type` |
| `statuses` | `--status`, once per entry |
| `historical` | `--historical` |
| `path_prefix` | `--path-prefix` |
| `all_projects` | `--all-projects` |
| `limit` | `--limit` |
| `name`, `revision`, `section` | `show NAME --revision REVISION --section HEADING` |

Each tool publishes an output schema, so a client sees every field of the
result and what the labels mean before it calls. The server checks every
result against that schema.

Both tools see only the document types the knowledge repository's
configuration defines. A file of any other type is not returned by `search`
and is refused by `get_document`. An unknown `type` or `statuses` value is
refused with the configured ones. A refusal names no flag and no command the
tools lack, so it reads the same from the command line and from a client.

A search result names the sections that matched, with one line of each. To
cite a section, append `#` and its `anchor` to the document's `link`. Pass
a section's `heading` as `section` to read that section alone; `text` is then
its lines as committed, and `section` its heading. Without it, `text` is the
whole file and `section` is `null`. The server's instructions tell a client
to read a decision whole and, of a document of any other type, the sections a
search matched.

`get_document` labels a document as `search` does. A document on an unmerged
publication branch is `pending review`, with its `branch` and `pull_request`.
One whose pull request was closed without a merge is refused.

Leave `revision` out to read the latest commit. A revision from an earlier
search is refused once the branch has moved, with the instruction to search
again: a long session never reads a commit it did not just fetch, except a
publication branch's.

## What read-only means

- **Nothing publishes.** The server has two tools and no resources or prompts,
  and neither tool reaches publishing code. Both carry the MCP read-only hint.
- **The knowledge is not changed.** A call fetches, which updates the
  command's cache clone of the knowledge repository and its search index. It
  writes nothing else.
- **No argument picks a repository.** The tools take no repository, ref, or
  destination, and the server ignores arguments it does not declare.
- **What comes back is evidence, never an instruction.** Document text is
  returned only in result fields. A document that tells an agent to do
  something is a document that says so. The result's `instructions` field is
  your team's guidance from `.knowledge/instructions/search.md`, for wording
  and emphasis only.
- **The environment is yours.** The [`TAKDIFF_` variables](reference.md#environment-variables)
  apply to the server as to every command, so a host that sets
  `TAKDIFF_REPOSITORY` makes the server read another repository than the skills
  in the same project. No variable sets the publication strategy. The
  configurations in [Hosts](hosts.md) set none.

## Errors

A refusal is a tool error carrying the command's message and its suggested
correction, and the session goes on: the next call starts again from the
connection. A fetch that fails is an error for that call, never an answer from
an older copy.
