# Agent Knowledge Base

[![Build and tests](https://img.shields.io/github/actions/workflow/status/alex-zaikman/agent-knowledge-base/ci.yml?branch=main&label=build%20%26%20tests)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/ci.yml)
[![Model tests](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml/badge.svg?branch=main)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml)
[![PyPI release](https://img.shields.io/pypi/v/agent-knowledge-base.svg)](https://pypi.org/project/agent-knowledge-base/)

**Give your coding agent the reasons behind the code.** Save approved plans in Git. In a fresh session, your agent can find the decision, check whether it still applies, and cite the exact revision.

[Get started](docs/setup.md) · [Try the prompts](docs/usage.md) · [Connect via MCP](docs/mcp.md) · [Releases](CHANGELOG.md)

![Coding agents depicted as scribes at the Library of Alexandria save and retrieve an approved plan in Git.](docs/images/decision-handoff.jpg)

## Should we add a retry?

A new agent spots a failed status notification that gets logged and dropped. Before changing the code, ask it to check the plan.

```text
/knowledge-search Why don’t we retry failed status notifications?
```

> **Example answer · current**
>
> Keep logging and dropping failed notifications. The console polls every ten seconds, so it catches up on its own. A delayed retry could overwrite newer status with older information.
>
> [Read the sample plan at the cited revision](https://github.com/alex-zaikman/agent-knowledge-base/blob/1378d0fb5cf4e36e5e79bd0bfc730a283c959c59/tests/sample_collection/plans/PLAN-20261102-f34cd1.md#alternatives-considered)

![Without context, the agent considers adding a retry. With the plan, it checks the delivery log.](docs/images/notification-review.jpg)

Now the reviewer can check the actual requirement. Does each dropped notification log a warning with its delivery ID?

## How it works

<!-- diagram: how-it-works | An approved plan reaches Git through review. A later question retrieves a passage with a commit link. -->
```mermaid
flowchart LR
    A("Approved plan") -->|Publish for review| B("Pull request")
    B -->|Merge| C[("Markdown<br/>in Git")]
    D("New session") -->|Search| C
    C -->|Cite| E("Decision +<br/>commit link")
    classDef git fill:#12524b,color:#fff,stroke:#12524b
    classDef result fill:#d1fae5,color:#064e3b,stroke:#059669
    class C git
    class E result
```

## Try it in your workflow

In Claude Code and Cursor, use the slash commands below. In Codex, use `$knowledge-search` and `$knowledge-publish`.

| When | Ask your agent |
| --- | --- |
| After approval | `/knowledge-publish plan.md is final and approved. Publish it for https://github.com/your-org/your-app/issues/42` |
| Before implementation | `/knowledge-search Can uploading the same file twice create a duplicate?` |
| During review | `/knowledge-search Search across projects. Does the gateway retry policy also apply to tool calls? Cite the scope of each decision.` |
| Revisiting a decision | `/knowledge-search Include historical plans. Why did we switch from HTTP long polling to NATS?` |

## Get started

Early release for Linux and Apple silicon Macs. You’ll need Git, Python 3.11–3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install "agent-knowledge-base==0.3.2"
```

1. In the Git repository that will store your plans, run `agent-knowledge-base init`. Review and merge the generated files. You can use your existing repository or a separate private one.
2. [Connect your coding repository and install the skills](docs/setup.md#3-connect-a-coding-repository) for [Codex, Claude Code or Cursor](docs/hosts.md). Agents that use MCP can [search through the read-only server](docs/mcp.md).
3. [Publish an approved plan](docs/setup.md#4-publish-and-search), merge its pull request, then ask a question in a fresh session.

Prefer the command line? From a connected repository, try a question in your own words or look up a known ID. Replace the [sample ID](tests/sample_collection/README.md) below with an ID from your list.

```sh
agent-knowledge-base list
agent-knowledge-base search "Why don’t we retry failed status notifications?"
agent-knowledge-base search --term PLAN-20261102-f34cd1
```

## What you control

- **Approval.** The publish command checks the approved text against its hash. With the GitHub CLI signed in, the default workflow opens a pull request. Otherwise, you get a branch and a link to open it yourself.
- **Storage.** Plans stay in Git as Markdown. Search runs locally with a downloaded model. No hosted search service is required. [How search works](docs/search.md)
- **Evidence.** The index ranks passages. Git supplies the text. [Result labels](docs/reference.md#results) distinguish current decisions, historical ones, pending reviews and missing approval records.

## How well does search work?

In a [test run with the real model](https://github.com/alex-zaikman/agent-knowledge-base/actions/runs/50029109908), all nine document IDs ranked their own plan first. For at least eight of nine questions phrased differently from the titles, the expected plan appeared in the first five results. The [test at that revision](https://github.com/alex-zaikman/agent-knowledge-base/blob/1378d0fb5cf4e36e5e79bd0bfc730a283c959c59/tests/test_model.py) measures retrieval. Answer accuracy and time saved remain unmeasured.

[Research and limitations](docs/search.md#why-save-the-reasoning) · [Configuration reference](docs/reference.md) · [Automation examples](examples/README.md)

## Contributing

Questions, bugs, and ideas go to the [issue tracker](https://github.com/alex-zaikman/agent-knowledge-base/issues). [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up, run the checks, and open a pull request. Report a vulnerability privately, as [SECURITY.md](SECURITY.md) describes.

## License

Copyright © 2026 Alexander Zaikman. Licensed under the [Apache License, Version 2.0](LICENSE). The development skills under `.agents/skills/` keep their [MIT license](.agents/skills/LICENSE).
