# Agent Knowledge Base

[![Build and tests](https://img.shields.io/github/actions/workflow/status/alex-zaikman/agent-knowledge-base/ci.yml?branch=main&label=build%20%26%20tests)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/ci.yml)
[![Model tests](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml/badge.svg?branch=main)](https://github.com/alex-zaikman/agent-knowledge-base/actions/workflows/model.yml)
[![PyPI release](https://img.shields.io/pypi/v/agent-knowledge-base.svg)](https://pypi.org/project/agent-knowledge-base/)

**Give your coding agent the reasons behind the code.** Save approved plans in Git. In a fresh session, your agent can find the decision, check whether it still applies, and cite the exact revision.

[Get started](docs/setup.md) · [Try the prompts](docs/usage.md) · [Connect via MCP](docs/mcp.md) · [Releases](CHANGELOG.md)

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

Now the reviewer can check the actual requirement. Does each dropped notification log a warning with its delivery ID?

## How it works

The default workflow uses a pull request. A later search can also find unmerged plans, labelled `pending review`.

<!-- diagram: how-it-works | An approved plan reaches Git through review. A later question retrieves a passage with its Git revision. -->
```mermaid
flowchart LR
    A("Approve a plan") --> B("Push a branch") --> C("Review and merge")
    D("Ask a question") --> E("Search the plans") --> F("Check the citation")
    class A,D start
    class B,E action
    class C,F result
    classDef start fill:#102846,stroke:#397799,color:#fff4d6,stroke-width:2px
    classDef action fill:#e1ebf8,stroke:#7294bb,color:#132945,stroke-width:2px
    classDef result fill:#cff5eb,stroke:#399788,color:#073b40,stroke-width:2px
    linkStyle default stroke:#58869a,stroke-width:2px
```

## Try it in your workflow

In Claude Code and Cursor, use the slash commands below. In the Codex CLI or IDE extension, use `$knowledge-search` and `$knowledge-publish`.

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

- **Approval.** The publish command checks the approved text against its hash. On GitHub, the default workflow opens a pull request through the signed-in GitHub CLI. Without it, you get a branch and a link to open the PR yourself. Other Git hosts get the branch only.
- **Storage.** Plans stay in Git as Markdown. Search runs locally with a downloaded model. No hosted search service is required. [How search works](docs/search.md)
- **Evidence.** Search ranks documents by their matching passages. Git supplies the text. [Result labels](docs/reference.md#results) distinguish current decisions, historical ones, pending reviews and missing approval records.

## How well does search work?

In a [test run with the real model](https://github.com/alex-zaikman/agent-knowledge-base/actions/runs/50029109908), all nine document IDs ranked their own plan first. For at least eight of nine questions phrased differently from the titles, the expected plan appeared in the first five results. The [test at that revision](https://github.com/alex-zaikman/agent-knowledge-base/blob/1378d0fb5cf4e36e5e79bd0bfc730a283c959c59/tests/test_model.py) measures retrieval. It doesn’t measure answer accuracy or time saved.

[Research and limitations](docs/search.md#why-save-the-reasoning) · [Configuration reference](docs/reference.md) · [Automation examples](examples/README.md)

## Contributing

Questions, bugs, and ideas go to the [issue tracker](https://github.com/alex-zaikman/agent-knowledge-base/issues). [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up, run the checks, and open a pull request. Report a vulnerability privately, as [SECURITY.md](SECURITY.md) describes.

## License

Copyright © 2026 Alexander Zaikman. Licensed under the [Apache License, Version 2.0](LICENSE). The development skills under `.agents/skills/` keep their [MIT license](.agents/skills/LICENSE).
