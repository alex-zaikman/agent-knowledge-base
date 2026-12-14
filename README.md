# Agent Knowledge Base

I’m building a way to save approved plans in Git so the next coding agent can find out why we made a decision before it starts changing the code.

Take a notification we deliberately made best effort. The code shows that a failed delivery gets logged and dropped. It may say nothing about why we chose that behavior. A new agent sees the missing retry, treats it as a bug, and can spend several rounds adding guarantees we already decided against. The same thing happens with a rare edge case we deliberately left out of scope. I want the agent to find the original reasoning before reopening the decision.

There are already tools for searching project docs and managing decision records. What I wanted was a small addition to the workflow I already use. When I approve a plan, one skill saves that exact plan as Markdown through my usual Git review process. When another agent needs the reasoning, a second skill finds the relevant passage, links to the approved revision, and checks whether a later decision replaced it. The same skills should work with your tracker, templates, and approval process.

The basic setup needs a private Git repo, local text search, and the coding agent you already use. There’s no service to run or additional subscription to buy. Optional local vector search can help when the agent describes a problem in different words from the plan. Returning just the relevant passages can save input tokens compared with loading entire plans.

**Status** · Design draft. The pilot will measure whether agents respect earlier decisions with fewer turns and less context than ordinary repo search. [Milestones](https://github.com/alex-zaikman/agent-knowledge-base/issues)

## Getting started

Install the `agent-knowledge-base` command, then the two skills, `knowledge-publish` and `knowledge-search`, in a coding repository. [Setup guide](docs/setup.md) · [Rules reference](docs/reference.md)

## Further reading

- Anthropic describes how fresh coding sessions lose context and uses written handoffs. [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- OpenAI describes keeping plans and decision logs in Git so agents can recover context from the repository. [Harness engineering](https://openai.com/index/harness-engineering/)
- An EMNLP study measures the cost and quality trade-off between retrieving passages and loading long documents. [Retrieval versus long context](https://aclanthology.org/2024.emnlp-industry.66/)

## License

Copyright © 2026 Alexander Zaikman. Licensed under the [Apache License, Version 2.0](LICENSE).

## Development skills

This repo uses `plan-issue`, `code-conventions`, and `test-conventions` from [alex-zaikman/skills](https://github.com/alex-zaikman/skills). The versions are pinned in [skills-lock.json](skills-lock.json). Codex and Claude Code share the same installed copies, which retain their [MIT license](.agents/skills/LICENSE).
