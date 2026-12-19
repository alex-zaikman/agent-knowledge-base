# Day-to-day use

Once the [setup guide](setup.md) is done, you mostly talk to your agent. This
page is the map: what to ask for, what comes back, and where each detail
lives.

## Save a decision

When a plan is final, tell the agent so and ask it to publish:

```text
/knowledge-publish plan.md is final and approved, publish it for issue https://github.com/your-org/your-app/issues/42
```

- The agent publishes only a text you called final in the conversation, or
  one your instructions name an approval event for, such as a merged planning
  pull request. [What counts as approved](setup.md#what-counts-as-approved).
- It opens a pull request in the knowledge repository. Review and merge it as
  usual; until then search labels the plan `pending review`.
  [The states a publication reports](setup.md#4-publish-and-search).
- To amend or replace a published plan, say which one. To retire one, edit
  its status. [Change or retire a published document](setup.md#change-or-retire-a-published-document).
- When a required field or template section does not apply, say to record
  `n/a`. The agent never invents that value. A missing template heading still
  has to be added to the text and approved again.
  [What counts as approved](setup.md#what-counts-as-approved).

## Find a decision

Ask the question as you would ask a colleague:

```text
/knowledge-search why are failed status notifications not retried?
```

The answer says what was decided, why, and which alternatives were rejected,
and ends with the commit it searched and a source link for each passage it
used. A source carries a label:

| Label | Meaning |
| --- | --- |
| `current` | The decision in force. |
| `historical` | Superseded or deprecated. The answer names what replaced it. |
| `pending review` | Approved, with its pull request not merged yet. |
| `no approval record` | No approval is recorded. Treat it as unapproved. |

Labels are defined in the [reference](reference.md#results). Past decisions
are left out unless you ask about the past.

## Let the agent do it unprompted

`init` adds four moments to your agent instructions: before planning, after a
plan is approved, before implementing, and during review.
[When the agent uses the skills](setup.md#when-the-agent-uses-the-skills).

An agent that does not load skills can search through the
[MCP server](mcp.md).

## Search yourself

The command works without an agent. Common forms:

```sh
agent-knowledge-base search "why are status notifications not retried"
agent-knowledge-base search --term PLAN-20261102-f34cd1
agent-knowledge-base list
agent-knowledge-base show PLAN-20261102-f34cd1 --section Decision
```

Every command and flag is in the [reference](reference.md#commands).
[Use the command without an agent](setup.md#use-the-command-without-an-agent)
has more examples.

## Make it fit your team

| To change | Where |
| --- | --- |
| Document types, statuses, required fields, how a publication lands | [Configuration](reference.md#configuration) |
| Where files go and how they are named | [File layout](reference.md#file-layout) |
| The sections a plan must have, and the wording the agent uses | [Make it yours](setup.md#make-it-yours) |
| Publishing from your own skill or a CI job | [Examples](../examples/README.md) |
