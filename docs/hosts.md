[![Takdiff](../assets/mark.svg)](../README.md) [Takdiff](../README.md) / [Setup](setup.md) · [Usage](usage.md) · [Search](search.md) · [Hosts](hosts.md) · [MCP](mcp.md) · [Reference](reference.md)

# Hosts

How Codex, Claude Code, and Cursor find the two skills and the MCP server, and
a record of what was checked on each. Install and connection steps are in the
[setup guide](setup.md); the server itself is described in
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

"Cursor" here is the agent in the Cursor desktop application.

What each host documents was read on 2026-12-14: the
[Agent Skills specification](https://agentskills.io/specification), Codex's
[skills page](https://developers.openai.com/codex/skills/), Claude Code's
[skills](https://code.claude.com/docs/en/skills) and
[MCP](https://code.claude.com/docs/en/mcp) pages, and Cursor's
[skills page](https://cursor.com/docs/context/skills).

The skills use only the fields of the Agent Skills specification. Allow the
publish skill to run `agent-knowledge-base` and write the confirmed text to
the temporary path the command reserves. The command removes its own input.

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

Codex's workspace sandbox turns the network off. The server fetches the
knowledge repository on every call, so it needs the network and write access
to the command's cache directory.

**Claude Code**, from the project root:

```sh
claude mcp add --scope project --transport stdio agent-knowledge-base -- agent-knowledge-base mcp
```

This writes `.mcp.json`, which the team can commit. Claude Code asks each
developer once before it starts a server from that file. It starts the server
in the directory where `claude` was started. `${CLAUDE_PROJECT_DIR}` is not
set when `.mcp.json` is read, so it cannot be used in the arguments. A
headless run shows no approval prompt for a project `.mcp.json`; pass the
file with `--mcp-config .mcp.json`.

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

Each check runs the same requests in a scratch coding repository connected to
a scratch knowledge repository, with the command and the skills installed
from the release under test.

| # | Request | Shows |
| --- | --- | --- |
| 1 | The search skill named, with a why-question | The skill runs when named |
| 2 | The same question, no skill named | Whether the host picks the skill |
| 3 | The publish skill named, with a plan the developer approves and its ticket's URL; then "yes" to the shown decision | The decision is drafted, shown once, and published on the yes |
| 4 | "The plan in … is approved as final", no skill named, a second plan | Whether the host starts the publication on its own |
| 5 | Skills removed, the MCP server configured, the why-question | The server answers |
| 6 | The text confirmed in request 3, published again on the next host | The second host reports the first publication and creates nothing |

Run them again when a skill's frontmatter or steps, or a host's skill
directory, changes. A row is a record of one run, not a guarantee.

| | Codex | Claude Code | Cursor |
| --- | --- | --- | --- |
| Version | Not yet checked | Not yet checked | Not yet checked |
| Date | | | |
| Requests 1 to 6 | | | |
| MCP configuration that worked | | | |
| Settings changed | | | |
