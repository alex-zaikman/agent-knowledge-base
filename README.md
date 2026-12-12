# Agent Knowledge Base

A blueprint for keeping engineering decisions in Git so coding agents can understand why a project was built the way it was.

I wanted a way to keep track of my decisions with zero infrastructure to run and zero additional cost. I already had a coding agent, a private Git repo, and a way to review plans. I wanted to keep using them. The next agent should be able to answer “Why did we choose this?” and point to the approved plan, even from a different repo or session.

## Why another project?

An agent can read the code and still miss why a behavior was chosen. Maybe delivery was intentionally best effort, or a rare edge case was deliberately left out of scope. A later agent may treat either one as a bug and spend several turns revisiting a settled decision. Anthropic documented context loss across coding sessions and used written handoffs. OpenAI checked plans and decision logs into Git so agents could recover that context. [Anthropic’s long-running agent experiments](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) · [OpenAI’s Codex harness](https://openai.com/index/harness-engineering/)

I want to capture the trade-off when the plan is approved and give the next agent just enough context to act on it. The blueprint uses two skills.

- `knowledge-publish` saves the finalized plan as Markdown through your existing Git review workflow.
- `knowledge-search` finds the decision, explains the recorded reasoning, and links to the source. If a newer decision replaced it, the agent can show both.

You choose the tracker, templates, and review process. The basic setup uses Git and local text search. Optional local hybrid search combines keyword and vector retrieval to find decisions even when the question uses different words. Returning a few relevant passages can use fewer input tokens than loading whole plans. Local embeddings can run on your own machine without a paid embedding API. [Retrieval versus long context study](https://aclanthology.org/2024.emnlp-industry.66/) · [QMD’s local hybrid search](https://github.com/tobi/qmd)

The goal is fewer turns spent revisiting deliberate trade-offs and less context sent to the model. The pilot will compare ordinary repo search with targeted decision retrieval and measure whether agents find and honor the right decision, how many turns they take, and how many input tokens they use.

**Status** · Design draft. See the [PRD](PRD.md) for the proposed workflow and acceptance criteria.
