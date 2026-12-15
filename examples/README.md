# Examples

A team's own skill or script can publish and search through the
`agent-knowledge-base` command and get the same results as the shipped
skills. Every rule stays in the command; an example only chooses what to
publish and when.

Both examples handle one approval event: a planning pull request in a coding
repository was merged, and the plan file it added is to be published.

| Example | For | Run it |
| --- | --- | --- |
| [custom-skill/publish-merged-plan](custom-skill/publish-merged-plan/SKILL.md) | An agent, as a skill of the team's own | Copy the directory into `.agents/skills/` (and `.claude/skills/` for Claude Code), then ask: "PR 12 of acme/app was merged, publish its plan for issue 42". |
| [automation/publish-merged-plan.sh](automation/publish-merged-plan.sh) | A CI job or a person, with no agent | `examples/automation/publish-merged-plan.sh acme/app 12 docs/plans/cache.md 42` in the connected coding repository, where 42 is the issue the plan answers. |

Both run the same three commands:

1. `agent-knowledge-base approved-text pull` writes the plan as the merge left
   it and prints its hash and approval record. It refuses a pull request that
   is not merged. The script reads the values from `--json`.
2. `agent-knowledge-base publish` publishes it through the configured review.
   Running either example again, or the shipped `knowledge-publish` skill on
   the same text, reports the first publication and creates nothing.
3. `agent-knowledge-base search` confirms the document is found, labelled
   `pending review` until its pull request is merged.

The script needs `gh` signed in and `jq`. It prints one JSON object with the
publication result and the search result, and exits with the command's exit
code when a step stops.

To install the command, see [the setup guide](../docs/setup.md#1-install).
