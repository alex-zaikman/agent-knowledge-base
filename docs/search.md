# How search works

A search fetches the knowledge repository and updates the local index to match the fetched commit. LanceDB combines keyword and vector search to rank passages. The command reads the text from Git at that commit, so a citation still points to the version the agent read after the branch moves on.

```mermaid
flowchart LR
    A("Git repository") --> B("Fetch a revision") --> C("Cite the commit")
    D("CI index<br/>(optional)") -.-> E("Update index") --> F("Rank passages")
    B --> E
    F --> C
    class A,D start
    class B,E action
    class C,F result
    classDef start fill:#102846,stroke:#397799,color:#fff4d6,stroke-width:2px
    classDef action fill:#e1ebf8,stroke:#7294bb,color:#132945,stroke-width:2px
    classDef result fill:#cff5eb,stroke:#399788,color:#073b40,stroke-width:2px
    linkStyle default stroke:#58869a,stroke-width:2px
```

On a new machine, the first search can use an [index published by CI](setup.md#publish-the-search-index-from-ci). Without one, the command builds the index locally. Later searches embed only changed documents. See [setup](setup.md#before-you-start) for the model download and platform requirements.

## Why save the reasoning?

In an [observational study of 17 developers](https://www.microsoft.com/en-us/research/publication/information-needs-in-collocated-software-development-teams/), Ko, DeLine and Venolia found that developers often put off investigating why code had been written a certain way. Saving the rationale at approval time gives the next person or agent a place to look.

For an example, read the [notification plan](../tests/sample_collection/plans/PLAN-20261102-f34cd1.md). A reviewer can check that dropped messages log a warning with a delivery ID. Adding a retry queue would conflict with the decision.

[Anthropic](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) describes written handoffs across agent sessions. [OpenAI](https://openai.com/index/harness-engineering/) describes keeping plans and decision history in the repository. These are engineering examples. Neither evaluates this package.

## When to read the whole plan

[Li et al. (EMNLP 2024)](https://aclanthology.org/2024.emnlp-industry.66/) found that retrieval cost less on their benchmarks, while models given long context performed better on average with sufficient resources. A short passage can miss a constraint elsewhere in the document. Open the cited revision before changing a guarantee.

To evaluate this on your team, collect questions from recent reviews and record the plan and constraint you expect for each one. Check whether search surfaces the right plan, then check whether the agent explains the constraint correctly. These are separate outcomes.
