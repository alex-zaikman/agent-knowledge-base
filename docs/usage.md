[![](../assets/mark.svg) Takdiff](../README.md) / [Setup](setup.md) · **Usage** · [Search](search.md) · [Hosts](hosts.md) · [MCP](mcp.md) · [Reference](reference.md)

# Day-to-day use

Once you [connect a repository](setup.md#3-connect-a-coding-repository), your agent can record a new decision or find an earlier one.

| [Record a decision](#record-a-decision) | [Find a decision](#ask-what-was-decided) |
| :--- | :--- |
| [![A drafter checks a blueprint under a desk lamp.](../assets/drafting.jpg)](#record-a-decision) | [![A mechanical arm retrieves a plan from the archive.](../assets/archive.jpg)](#ask-what-was-decided) |
| Turn an approved plan into a decision your team can review. | See what a change must preserve and cite the source. |

Claude Code and Cursor use the slash commands below. In the Codex CLI or
IDE extension, use `$knowledge-publish` and `$knowledge-search`.
You can also [use the CLI directly](#at-the-command-line).

## Record a decision

Approve one `## Constraints` section in the ticket with the plan. Include
every rule a later change must preserve. The decision copies it exactly.
If the plan has no such section, review the proposed constraints with
the decision before confirming it.

If your team [requires independent approval](setup.md#require-independent-approval), have a reviewer record it first. Tell the agent:

```text
/knowledge-publish The plan in https://github.com/your-org/your-app/issues/42 is approved as final.
```

The agent reads the plan from the ticket, where it may be the description or
a comment, drafts the decision, shows you the exact text once, and waits. When
it cannot read the ticket, it asks you to paste the plan.

| You answer | What happens |
| --- | --- |
| Yes | That text is published, unchanged, as a pull request in the knowledge repository. |
| A change, such as "clarify the reason for the retry limit" | The agent shows the changed text and asks again. |
| No | Nothing is published. |

Other requests go through the same one confirmation:

```text
/knowledge-publish Publish this decision for https://github.com/your-org/your-app/issues/57: <your text>
```

```text
/knowledge-publish The plan in issue 61 is final. Its decision replaces DECISION-20261102-f34cd1: the outcome changed.
```

```text
/knowledge-publish The plan in issue 63 is final. Its decision amends DECISION-20261102-f34cd1: same outcome, one more constraint.
```

- A draft, a text with open questions, or a plan nobody called final is never
  published. The agent says so and asks.
- When a required field does not apply, say to record `n/a`. The agent never
  fills in a value on its own.
- A decision you wrote is stored as you wrote it. When it lacks a section the
  template names, the agent shows it with that section added and asks.
- To change or retire a published decision, see
  [Change or retire a decision](setup.md#change-or-retire-a-decision).
- "Publish the whole plan" and "publish this as a reference document" work
  only where the knowledge repository
  [turned those types on](setup.md#turn-on-whole-plans-or-reference-documents).

The result names one of the [publication states](reference.md#publication-states).
Review and merge the pull request as usual; until then search labels the
decision `pending review`.

## Ask what was decided

Ask why a choice was made, or describe a proposed change to find the
constraints it must preserve.

```text
/knowledge-search Why are failed status notifications not retried?
```

```text
/knowledge-search We plan to raise the upload size limit. Which decisions apply?
```

```text
/knowledge-search Include historical decisions. Why did we move from HTTP long polling to NATS?
```

```text
/knowledge-search Search every project. Does the gateway's retry policy cover tool calls?
```

The answer says what was decided, why, which alternatives were rejected, and
which constraints still apply. For a planned change it lists each constraint
with the reason it applies, and names the matched decisions that do not. It
ends with the commit it searched and a source link for each section it used.
Each source carries a [label](reference.md#labels): `current`, `historical`,
`pending review`, or `no approval record`. Past decisions are left out unless
you ask about the past.

A decision's `source` is the ticket it came from. The agent gives you the
link and does not open it.

## Let the agent do it unprompted

`init` adds [the moments](setup.md#5-the-moments) to your agent instructions,
so the agent searches before a change that alters behavior others rely on and
starts a publication when you approve a plan. An agent that does not load
skills can search through the [MCP server](mcp.md).

## At the command line

The command works without an agent. Every command has `--help`, and the
[reference](reference.md#commands) lists them all.

**Find and read**

```sh
takdiff list
takdiff search "why are status notifications not retried"
takdiff search --term DECISION-20261102-f34cd1 --brief
takdiff show DECISION-20261102-f34cd1 --section Constraints
```

`list` shows every document in scope, one line each. `--brief` gives the same
short form for a search; without it, the output also carries the source lines
and guidance an agent needs to write a cited answer.

**Publish a standalone decision** after confirming its exact text.

```sh
takdiff approved-text file /tmp/decision.md
```

```sh
takdiff publish /tmp/decision.md --type decision --approved-hash <hash> --source https://github.com/your-org/your-app/issues/57
```

The first step prints the hash and the second command, filled in.

> [!WARNING]
> With independent approval enabled, the source must have a reviewer record on the protected default
> branch. For a standalone decision the entire text must match that record.

**Prepare a machine**, such as a container image or a CI runner, so that its
first search downloads and embeds nothing:

```sh
takdiff build
```

## Make it fit your team

| To change | Where |
| --- | --- |
| The sections a decision must have, and the wording the agent uses | [Change the template](setup.md#change-the-template) |
| Which document types the knowledge repository stores | [Turn on whole plans or reference documents](setup.md#turn-on-whole-plans-or-reference-documents) |
| Statuses, required fields, how a publication lands | [Configuration](reference.md#configuration) |
| Where files go and how they are named | [File layout](reference.md#file-layout) |
| When the agent searches and publishes on its own | [The moments](setup.md#5-the-moments) |
