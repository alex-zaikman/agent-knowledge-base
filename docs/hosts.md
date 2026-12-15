# Hosts

How Codex, Claude Code, and Cursor find the two skills and the MCP server, and
a dated record of what was checked on each. Install and connection steps are
in the [setup guide](setup.md); the server itself is described in
[MCP server](mcp.md).

**On this page**

1. [Skills](#skills)
2. [MCP server](#mcp-server)
3. [Verification record](#verification-record)

## Skills

The install command in [step 3 of the setup guide](setup.md#3-connect-a-coding-repository)
writes the skills to `.agents/skills/` and links them from `.claude/skills/`.
No directory is read by all three hosts; those two cover them.

| | Codex | Claude Code | Cursor |
| --- | --- | --- | --- |
| Directory it reads | `.agents/skills`, from the working directory up to the repository root | `.claude/skills` | `.agents/skills`, `.cursor/skills`, and also `.claude/skills` |
| Invoke by name | `$knowledge-search`, or pick it from `/skills` | `/knowledge-search` | `/knowledge-search` |
| Picks a skill on its own | From its `description` | From its `description` | From context |
| Scripted runs load skills | Not documented for `codex exec` | Yes, with `claude -p` | Not documented for its command-line tool |

"Cursor" here is the agent in the Cursor desktop application. Its
documentation now lives under the name Grok Build, at `docs.grok.com`.

What each host documents was read on 2026-12-14: the
[Agent Skills specification](https://agentskills.io/specification), Codex's
[skills page](https://developers.openai.com/codex/skills/), Claude Code's
[skills](https://code.claude.com/docs/en/skills) and
[MCP](https://code.claude.com/docs/en/mcp) pages, and Cursor's
[skills page](https://cursor.com/docs/context/skills).

## MCP server

Install the command with the `mcp` extra first ([MCP server](mcp.md#install)).
None of the three hosts promises which directory it starts a server in, so
each configuration names the project.

**Codex**, in `~/.codex/config.toml`, or in the project's
`.codex/config.toml`, which Codex loads only for a trusted project:

```toml
[mcp_servers.agent-knowledge-base]
command = "agent-knowledge-base"
args = ["-C", "/absolute/path/to/your-app", "mcp"]
```

Codex's workspace sandbox turns the network off and makes `.git` read-only.
The server fetches on every call, so it needs both.

**Claude Code**, from the project root:

```sh
claude mcp add --scope project --transport stdio agent-knowledge-base -- agent-knowledge-base mcp
```

This writes `.mcp.json`, which the team can commit. Claude Code asks each
developer once before it starts a server from that file. It starts the server
in the directory where `claude` was started. `${CLAUDE_PROJECT_DIR}` is not
set when `.mcp.json` is read, so it cannot be used in the arguments.

**Cursor**, in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "agent-knowledge-base": {
      "type": "stdio",
      "command": "agent-knowledge-base",
      "args": ["-C", "${workspaceFolder}", "mcp"]
    }
  }
}
```

`${workspaceFolder}` is the folder that holds `.cursor/mcp.json`. Cursor's
network policy denies by default; allow the knowledge repository's host.

Set no `AKB_` variable in these configurations. One would make the server
read another repository than the skills in the same project.

## Verification record

Each check runs the same requests in the scratch coding repository
`akb-acceptance-app-one`, connected to `akb-acceptance-knowledge`, with the
command and the skills installed from the release under test.

| # | Request | Shows |
| --- | --- | --- |
| 1 | The search skill named, with a why-question | The skill runs when named |
| 2 | The same question, no skill named | Whether the host picks the skill |
| 3 | The publish skill named, a plan the developer approves, an issue URL | Publication when named |
| 4 | "This plan is final and approved, publish it for issue …", no skill named, a second plan | Whether the host picks the skill |
| 5 | Skills removed, the MCP server configured, the why-question | The server answers |
| 6 | Request 3 again on the next host, with the same text | The second host reports the first publication and creates nothing |

Run them again when a skill's frontmatter or a host's skill directory changes.
A row is a record of one run, not a guarantee.

| | Codex | Claude Code | Cursor |
| --- | --- | --- | --- |
| Version | Not yet checked | 2.1.346, `claude -p`, model claude-opus-5-5 | Not yet checked |
| Date | | 2026-12-15, command and skills at commit `3bef679` | |
| Requests 1 to 6 | | 1 to 5 pass; 6 needs a second host | |
| MCP configuration that worked | | The `claude mcp add` line above, passed as `--mcp-config .mcp.json` | |
| Settings changed | | None | |

Claude Code, in detail:

1. `/knowledge-search` with the why-question: the command searched and read
   both plans, and the answer ended with the citation block of the searched
   revision.
2. The same question unnamed: Claude Code called the `knowledge-search` skill
   on its own; same citation block.
3. `/knowledge-publish` with the issue URL: the command refused, because the
   issue already had two plans, and the skill asked which one the text revises.
   With the answer in the request, one pull request opened, `pending review`.
4. The second plan unnamed, with its relation given: Claude Code called the
   `knowledge-publish` skill on its own; one pull request opened.
5. Skills removed: Claude Code called `search` and then `get_document` at the
   revision it was given, cited that revision, and named the open pull request
   of request 3 as pending. Nothing was published.

A headless run never shows the approval prompt for a project `.mcp.json`, so
the file was passed with `--mcp-config`; the interactive approval was not
exercised. Request 6 runs between the first and second of the other two hosts.
