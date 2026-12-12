# Agent Knowledge Base

A blueprint for keeping engineering decisions in Git so coding agents can understand why a project was built the way it was.

I wanted a way to keep track of my decisions with zero infrastructure to run and zero additional cost. I already had a coding agent, a private Git repo, and a way to review plans. I wanted to keep using them. The next agent should be able to answer “Why did we choose this?” and point to the approved plan, even from a different repo or session.

## Why another project?

Search tools can help find a decision once it’s written down. I wanted that search tied to the moment a plan is approved, while the reasoning and alternatives are still fresh. The blueprint is built around two skills.

- `knowledge-publish` saves the finalized plan as Markdown through your existing Git review workflow.
- `knowledge-search` finds the decision, explains the recorded reasoning, and links to the source. If a newer decision replaced it, the agent can show both.

You choose the tracker, templates, and review process. The basic setup uses Git and local text search. Hybrid search is optional.

**Status** · Design draft. See the [PRD](PRD.md) for the proposed workflow and acceptance criteria.
