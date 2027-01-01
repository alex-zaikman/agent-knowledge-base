# <picture><source media="(prefers-reduced-motion: no-preference)" srcset="assets/banners/comic.gif"><img alt="Takdiff" src="assets/banners/comic.jpg"></picture>

[![Build and tests](https://img.shields.io/github/actions/workflow/status/alex-zaikman/agent-knowledge-base/ci.yml?branch=main&label=build%20%26%20tests)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/ci.yml)
[![Model tests](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml/badge.svg?branch=main)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml)
[![PyPI release](https://img.shields.io/pypi/v/agent-knowledge-base.svg)](https://pypi.org/project/agent-knowledge-base/)

**Record the decision. Cite it in the next change.**

Takdiff keeps your team’s approved decisions in Git. Each one says what you chose, what you ruled out, and what the next change must preserve. Before your coding agent proposes a change, it can find the decision and cite the exact revision it read.

[Get started](docs/setup.md) · [Try the prompts](docs/usage.md) · [Connect via MCP](docs/mcp.md) · [Releases](CHANGELOG.md)

## Should we add a retry?

An agent is asked to make status notifications more reliable. A failed delivery is logged and dropped, and a retry queue looks like the obvious fix. Before it plans the change, it searches the decisions.

```text
/knowledge-search We plan to retry failed status notifications. Which decisions apply?
```

> **Example answer**
>
> One constraint applies. Status notifications are best effort: a failed delivery is logged and dropped, and is never retried. A retry queue was rejected, because a retried notification can arrive after a newer one and show a stale state. What must stay true: every dropped delivery is logged at warning level with its delivery identifier.
>
> ```text
> Revision searched: 4f2a9c1e… (main)
> Matched: 1 document, 1 read in full
> Sources:
> - [current] DECISION-20261102-f34cd1, "Constraints": https://github.com/your-org/your-knowledge/blob/4f2a9c1e…/decisions/DECISION-20261102-f34cd1.md#constraints
> ```

The agent then plans around the decision, or the developer decides to replace it. The example comes from the [sample collection](tests/sample_collection/README.md) the tests use.

## How it works

A plan lives in its ticket. A reviewer [records approval](docs/setup.md#4-publish-a-first-decision) of the plan's constraints or the entire standalone decision on the knowledge repository's protected default branch. The agent shows the decision for confirmation. The command checks it against that independent record before opening a pull request.

<!-- diagram: how-it-works | An approved plan becomes a short decision that the developer confirms and the team reviews in Git. Before a later change, the agent searches the decisions and cites the one that applies at its revision. -->
```mermaid
flowchart LR
    A("Approve a plan") --> B("Confirm the drafted decision") --> C("Review and merge in Git")
    D("Plan a change") --> E("Search the decisions") --> F("Cite the revision")
    class A,D start
    class B,E action
    class C,F result
    classDef start fill:#ffda00,stroke:#100e09,color:#100e09,stroke-width:2px
    classDef action fill:#ffefc4,stroke:#100e09,color:#100e09,stroke-width:2px
    classDef result fill:#173788,stroke:#100e09,color:#ffffff,stroke-width:2px
    linkStyle default stroke:#967427,stroke-width:2px
```

## When the agent uses it

`init` adds a short section to your agent instructions. It ties a search to what a change does, not to what the task is called: the agent searches once before planning a change that alters behavior others rely on, and runs no search for a change that leaves behavior as it is. It publishes when you approve a plan, checks the decisions a plan cites before implementing it, and searches when a review disputes a design choice. [The moments](docs/setup.md#5-the-moments) has the text.

You can also ask at any time. In Claude Code and Cursor, use the slash commands below. In the Codex CLI or IDE extension, use `$knowledge-search` and `$knowledge-publish`. [Day-to-day use](docs/usage.md) has more prompts.

| When | Ask your agent |
| --- | --- |
| A plan is approved | `/knowledge-publish The plan in https://github.com/your-org/your-app/issues/42 is approved as final.` |
| Before a change | `/knowledge-search We plan to raise the upload size limit. Which decisions apply?` |
| A choice is disputed in review | `/knowledge-search Why are failed status notifications not retried?` |

## Get started

Install Takdiff as `agent-knowledge-base` on Linux or Apple silicon Macs. You need Git, Python 3.11 to 3.14, and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install "agent-knowledge-base==0.5.0"
```

1. [Create a knowledge repository](docs/setup.md#2-create-a-knowledge-repository): a Git repository of its own, set up with `agent-knowledge-base init`.
2. [Connect your coding repository and install the two skills](docs/setup.md#3-connect-a-coding-repository) for [Codex, Claude Code, or Cursor](docs/hosts.md). An agent that speaks MCP can [search through the read-only server](docs/mcp.md).
3. [Publish a first decision](docs/setup.md#4-publish-a-first-decision), merge its pull request, and ask about it in a fresh session.

The command also works without an agent:

```sh
agent-knowledge-base list
agent-knowledge-base search "Why are failed status notifications not retried?"
```

## What you control

- **Approval.** Nothing is published before you say yes to the exact text. The agent writes that text to a file, and the command guarantees that the published body is exactly the text whose hash it was given. On GitHub, the publication is a pull request your team reviews.
- **Structure.** A template names the sections a decision must have and allows any others. [Change it or remove it](docs/setup.md#change-the-template).
- **What is stored.** Decisions, by default. [Whole plans and reference documents](docs/setup.md#turn-on-whole-plans-or-reference-documents) are document types you turn on. A type that is off is not published, searched, or read.
- **Storage.** Documents stay in Git as Markdown. Search runs on your machine with a downloaded model, and no hosted service is involved. [How search works](docs/search.md).

## Evidence and limits

Studies of context files that an agent always loads found a higher cost with no significant change in success. Studies of automatic agent memory found that it helps on tasks the agent fails without it and hurts on tasks it already solves. None of them tested a searchable store of decisions a person approved, so they explain the defaults here and do not measure this tool. [The evidence, what it does not show, and how to measure it on your team](docs/search.md#why-decisions-are-the-default).

## Contributing

Questions, bugs, and ideas go to the [issue tracker](https://github.com/alex-zaikman/agent-knowledge-base/issues). See the [contributor guide](CONTRIBUTING.md) for local checks and the [Takdiff artwork and writing guide](assets/README.md) for documentation. Report a vulnerability privately, as [SECURITY.md](SECURITY.md) describes.

## License

Copyright © 2026 Alexander Zaikman. Licensed under the [Apache License, Version 2.0](LICENSE). The development skills under `.agents/skills/` keep their [MIT license](.agents/skills/LICENSE).
