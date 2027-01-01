[![](../assets/mark.svg) Takdiff](../README.md) / [Setup](setup.md) · [Usage](usage.md) · **Search** · [Hosts](hosts.md) · [MCP](mcp.md) · [Reference](reference.md)

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="../assets/banners/retrieve.gif">
  <img alt="Takdiff. A mechanical arm retrieves a plan from the archive." src="../assets/banners/retrieve.jpg">
</picture>

# How search works

**Which revision supports this answer?** Each result names the commit that
supplied the text. On GitHub, the link opens the file at that commit.
For a decision marked `pending review`, the link points to the revision
on its publication branch.

Takdiff fetches the configured branch and publication branches, then updates
a local index. For a question in plain language, it combines keyword and
vector results from LanceDB. A `--term` lookup on its own uses keywords only.
The index ranks the matches. Takdiff reads the text you cite directly from Git.

```mermaid
flowchart LR
    A("Knowledge repository") --> B("Fetch branches") --> C("Read and cite")
    D("CI index<br/>(optional)") -.-> E("Update index") --> F("Rank documents")
    B --> E
    F --> C
    class A,D start
    class B,E action
    class C,F result
    classDef start fill:#ffda00,stroke:#100e09,color:#100e09,stroke-width:2px
    classDef action fill:#ffefc4,stroke:#100e09,color:#100e09,stroke-width:2px
    classDef result fill:#173788,stroke:#100e09,color:#ffffff,stroke-width:2px
    linkStyle default stroke:#967427,stroke-width:2px
```

Only the document types the knowledge repository's configuration defines are indexed, listed, and read. A file in any other directory is not part of the knowledge.

On a new machine, the first search can start from an [index published by CI](setup.md#publish-the-search-index-from-ci). Without one, the command builds the index locally. Later searches embed only new or changed documents. The [reference](reference.md#how-search-ranks) has the ranking rules, and [setup](setup.md#before-you-start) the model download and platform requirements.

## Why decisions are the default

A decision is the part of a plan that outlives the work: what was chosen, what was rejected, and what must stay true. It is short enough to read whole, so an answer never rests on a passage that leaves out an exception stated elsewhere in the document. The working detail of a plan stays in its ticket, which the decision names as its `source`.

Two more defaults follow from the published evidence below.

- **Search is tied to what a change does.** The [installed instructions](setup.md#5-the-moments) ask for one search before a change that alters behavior others rely on, and none for a change that leaves behavior as it is.
- **Whole plans and reference documents are off until you turn them on.** A long document costs more on every search that returns it, and a description of code goes stale as the code changes. [Turn a type on](setup.md#turn-on-whole-plans-or-reference-documents) when your team wants it stored.

### The evidence

| Finding | Source |
| --- | --- |
| Context files that an agent always loads raised its cost by over 20% with no significant change in success. Files a developer wrote did better than generated ones. | [Gloaguen et al., arXiv 2602.11988v3](https://arxiv.org/abs/2602.11988) |
| Neither always-loaded files nor an on-demand wiki changed pass rates on 15 to 17 tasks per agent. The study is small and reports its own low power. | [Khatri, arXiv 2607.27250](https://arxiv.org/abs/2607.27250) |
| Automatic memory helped on tasks the agent failed without it and hurt on tasks it already solved. The failures came from reusing memory without checking that it applied. | [MemDev-Bench, arXiv 2610.27524](https://arxiv.org/abs/2610.27524); [VibeMemBench, arXiv 2609.23570](https://arxiv.org/abs/2609.23570) |
| Claims that must track code go stale, with a median of 20 days. | [Ghimire and Damian, arXiv 2611.29916](https://arxiv.org/abs/2611.29916) |

### What it does not show

None of these studies tested a searchable store of human-approved decisions. They bound the default and do not measure this tool. They say that reading more on every task is not free, and that retrieved text helps only where it applies. They do not say how often a recorded decision prevents a wrong change, or what a search costs against what it saves.

Three limits are worth knowing before you rely on it:

- Publication checks the approved constraints exactly. Rules omitted from that approved section can still be lost.
- Nothing limits a decision's length or sections. Shortness rests on the draft and on your eye.
- Judging whether a change alters behavior others rely on can itself need the knowledge a search would supply. The installed instructions say to search when unsure.

## Measure it on your team

1. Collect questions from recent reviews and incidents: the places where a change broke, or nearly broke, something the team had agreed on.
2. For each one, write down the decision and the constraint you expect an answer to cite.
3. Check whether a search returns that decision. `takdiff search "<question>" --brief` lists what matched.
4. Check, separately, whether the agent states the constraint correctly and says why it applies. Retrieval and a correct answer are different outcomes.
5. To see whether the knowledge base repays its cost, run matched tasks with and without it and compare what the agent got wrong and what each run cost.

`just test-model` in this repository measures retrieval alone, on the [sample collection](../tests/sample_collection/README.md) with the real model. It does not measure answer accuracy or time saved.
