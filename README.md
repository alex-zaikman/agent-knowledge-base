# Agent Knowledge Base

I’m building a way to save approved plans in Git so the next coding agent can find out why we made a decision before it starts changing the code.

Take a notification we deliberately made best effort. The code shows that a failed delivery gets logged and dropped. It may say nothing about why we chose that behavior. A new agent sees the missing retry, treats it as a bug, and can spend several rounds adding guarantees we already decided against. The same thing happens with a rare edge case we deliberately left out of scope. I want the agent to find the original reasoning before reopening the decision.

There are already tools for searching project docs and managing decision records. What I wanted was a small addition to the workflow I already use. When I approve a plan, one skill saves that exact plan as Markdown through my usual Git review process. When another agent needs the reasoning, a second skill finds the relevant passage, links to the approved revision, and checks whether a later decision replaced it. The same skills should work with your tracker, templates, and approval process.

The basic setup needs a private Git repo and the coding agent you already use. There’s no service to run or additional subscription to buy. Search runs locally on LanceDB, combining keyword and vector search, so the agent finds a plan even when it describes the problem in different words. Returning just the relevant passages can save input tokens compared with loading entire plans.

> [!NOTE]
> **Status: early.** Publishing and searching work today and are covered by tests and a live run on GitHub, and an optional MCP server serves search to agents that do not load skills. Search ranks by meaning and by words, and a knowledge repository's CI can publish the search index so a new machine does not build it. The package is on [PyPI](https://pypi.org/project/agent-knowledge-base/). See the [milestones](https://github.com/alex-zaikman/agent-knowledge-base/issues).

## How it works

You save a decision once, and any agent can find it later:

<!-- diagram: how-it-works | How a decision is saved and later found -->
```mermaid
flowchart TB
    subgraph save["Saving a decision"]
        direction LR
        A["You approve<br/>a plan"] --> B["knowledge-publish skill<br/>confirms it is approved"] --> C["publish command<br/>hashes it, opens a pull request"] --> D["You review<br/>and merge"]
    end
    subgraph find["Finding a decision"]
        direction LR
        E["An agent needs<br/>the reasoning"] --> F["knowledge-search skill<br/>or MCP server"] --> G["search command<br/>ranks passages, reads Git"] --> H["Answer with sources<br/>linked to a commit"]
    end
    save -. "merged plans are searchable" .-> find
```

There are three parts, and you own all of them:

| Part | What it is |
| --- | --- |
| **Knowledge repository** | An ordinary Git repository of Markdown files. It can be a separate private repository or the coding repository itself. |
| **`agent-knowledge-base` command** | A small program that does the exact work: it checks your configuration, saves the approved text byte for byte, opens the pull request, and searches. |
| **Two agent skills** | `knowledge-publish` and `knowledge-search`. They let your coding agent use the command and add the judgment a program cannot: is this text approved, and what does the answer mean for the task at hand. |

### Where the data lives

The plans live in Git, and everything else is derived from them:

<!-- diagram: where-the-data-lives | Where the plans, the published index, and the local cache live -->
```mermaid
flowchart TB
    subgraph github["GitHub: your knowledge repository"]
        MAIN[("Main branch<br/>approved Markdown")]
        ART[("Published index<br/>built by CI on every push")]
    end
    subgraph cache["Cache on your machine"]
        CLONE[("Local clone<br/>at the fetched commit")]
        IDX[("Local index<br/>embeds only what changed")]
    end
    MAIN -->|git fetch| CLONE
    ART -.->|first use| IDX
    CLONE -->|supplies the text| SEARCH["search command<br/>answers cite the commit"]
    IDX -->|ranks passages| SEARCH
```

Every search fetches first, then brings the local index to that commit, so an answer is never older than the repository. The index only decides which passages rank: the text of an answer is read from Git at the fetched commit. The published index is optional: a machine with no local index starts from it, and without it the first search builds the index itself.

## What it looks like

Publish a plan you approved:

```text
/knowledge-publish plan.md is final and approved, publish it for issue https://github.com/your-org/your-app/issues/42
```

```text
Publication: pending review
Document: PLAN-20261214-90b758 (plans/PLAN-20261214-90b758.md)
Approved hash: 90b758619a4ac9629de54208b492038036fcee7d683ee25753ba3469193ef3be
Link: https://github.com/your-org/your-knowledge/pull/1
```

Later, from any connected repository:

```text
/knowledge-search why are failed status notifications not retried?
```

The answer gives the decision, the reasons, and the rejected alternatives, and says whether a later plan replaced it. Every source is labelled `current`, `historical`, or `pending review` and links to the exact commit.

## Get started

You need Git, Python 3.11 or later, and [uv](https://docs.astral.sh/uv/). The [GitHub CLI](https://cli.github.com/) is optional and opens pull requests for you.

```sh
# 1. Install the command
uv tool install "agent-knowledge-base==0.3.1"

# 2. In the repository that will hold the knowledge
agent-knowledge-base init

# 3. In each coding repository
agent-knowledge-base init --repository your-org/your-knowledge --project your-app
npx skills@1.10.1 add alex-zaikman/agent-knowledge-base@v0.3.1 --skill knowledge-publish --skill knowledge-search -a claude-code -a universal -y
```

`init` only creates missing files and commits nothing, so you review what it wrote.

| Read this | When you want to |
| --- | --- |
| [Setup guide](docs/setup.md) | Install, connect repositories, set permissions, and upgrade |
| [Day-to-day use](docs/usage.md) | Save and find decisions, and fit them into your workflow |
| [Reference](docs/reference.md) | Look up a configuration field, a document field, or what a result means |
| [MCP server](docs/mcp.md) | Search from an agent that speaks MCP |
| [Hosts](docs/hosts.md) | Configure Codex, Claude Code, or Cursor, and see what was checked on each |
| [Examples](examples/README.md) | Publish from your own skill or a CI job |
| [Changelog](CHANGELOG.md) | See what a release contains |

## What you can rely on

- **The approved text is saved unchanged.** The command hashes the text you approved and refuses to publish anything that does not match.
- **Your review stays in charge.** A publication is a pull request unless you configure direct commits. The command never switches strategy or bypasses a branch rule.
- **Publishing twice is safe.** The same text always leads to the same branch and the same pull request.
- **Answers cite a commit.** A source link points at the revision that was searched, so it still shows the same text next year.
- **Your layout.** You choose the document types, their directories, and the path pattern of new files. Operators can set the connection and search preferences with `AKB_` environment variables.
- **Searching never changes anything.** The skills, the command, and the MCP server read only from a freshly fetched commit, and the MCP server has no way to publish.
- **Nothing else to run.** No service and no stored credentials. One optional workflow in the knowledge repository publishes the search index, so a new machine downloads it instead of building it.

## Further reading

- Anthropic describes how fresh coding sessions lose context and uses written handoffs. [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- OpenAI describes keeping plans and decision logs in Git so agents can recover context from the repository. [Harness engineering](https://openai.com/index/harness-engineering/)
- An EMNLP study measures the cost and quality trade-off between retrieving passages and loading long documents. [Retrieval versus long context](https://aclanthology.org/2024.emnlp-industry.66/)

## Contributing

Questions, bugs, and ideas go to the [issue tracker](https://github.com/alex-zaikman/agent-knowledge-base/issues). [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up, run the checks, and open a pull request. Report a vulnerability privately, as [SECURITY.md](SECURITY.md) describes.

## License

Copyright © 2026 Alexander Zaikman. Licensed under the [Apache License, Version 2.0](LICENSE). The development skills under `.agents/skills/` keep their [MIT license](.agents/skills/LICENSE).
