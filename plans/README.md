# Plans

One implementation plan per open issue. Each plan ends with an Implementation Prompt that a separate agent can run. This file holds the decisions that cut across plans. Where a plan and this file differ, this file wins, and the plan gets corrected.

| Issue | Plan | Depends on |
| --- | --- | --- |
| [#1](https://github.com/alex-zaikman/agent-knowledge-base/issues/1) Publish and search skills | [plan-1-skills.md](plan-1-skills.md) | nothing |
| [#6](https://github.com/alex-zaikman/agent-knowledge-base/issues/6) Open source documentation | [plan-6-open-source-docs.md](plan-6-open-source-docs.md) | part A: nothing. Part B: #1 |
| [#5](https://github.com/alex-zaikman/agent-knowledge-base/issues/5) CLI and MCP adapter | [plan-5-cli-and-mcp.md](plan-5-cli-and-mcp.md) | #1, and the repository being public |
| [#7](https://github.com/alex-zaikman/agent-knowledge-base/issues/7) Publish to PyPI | [plan-7-publish-to-pypi.md](plan-7-publish-to-pypi.md) | #5 |
| [#3](https://github.com/alex-zaikman/agent-knowledge-base/issues/3) Hybrid retrieval decision | [plan-3-retrieval-decision.md](plan-3-retrieval-decision.md) | #1, and its usage trigger |
| [#4](https://github.com/alex-zaikman/agent-knowledge-base/issues/4) Prebuilt index | [plan-4-prebuilt-index.md](plan-4-prebuilt-index.md) | #3 deciding to go ahead, and #5 |

## Build order

The rows above are in build order: #1, then #5, then #7. #6 part A can run at any time and part B follows #1. #3 starts when its usage trigger fires, and #4 is built only if #3 decides so. Issue numbers are identifiers, not an order.

A plan was written before the milestones it depends on were built. Every Implementation Prompt therefore starts by comparing the plan with the repository as it is, adjusting the plan, and recording what changed.

## Names

`agentkb` is taken on PyPI by an unrelated project, so that name is not used.

| What | Name |
| --- | --- |
| PyPI distribution, command, MCP server | `agent-knowledge-base` |
| Python import package | `agent_knowledge_base` |
| Cache directory | `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/` |
| Skills | `knowledge-publish`, `knowledge-search` |

## Who owns what

| Thing | Owner | Others |
| --- | --- | --- |
| Skills, `shared/*.md` rules, `approved-body.sh`, starter files, sample collection | #1 | #5 implements the same rules in code and proves agreement with `tests/vectors/` and `tests/config_cases/` |
| Skill, schema, and release versioning; `CHANGELOG.md`; one `vX.Y.Z` tag for everything in the repository | #1 | #5 adds the package version to the same check |
| `justfile` | #1 creates it | every later plan adds recipes |
| `docs/setup.md` | #1 | #6, #5, and #7 extend it in place |
| `docs/usage.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, README | #6 | #1, #5, and #7 each add their own short paragraph or link, in place |
| The Python package, shared modules (`cli`, `settings`, `config`, `document`, `yamlio`, `git`, `connection`, `sections`), `init`, `search`, `publish`, `mcp`, `.github/workflows/ci.yml`, `tests/kit.py` | #5 | #4 extends them and adds no base dependency |
| `build`, `pull`, the index, the reusable workflow, ranked search, the workflow caller that `init` scaffolds | #4 | |
| Engine, embedding model, embedding runtime, chunk size | #3 decides | #4 builds what #3 decided |
| The PyPI release job | #7 | |

One section splitter exists: `sections.py`, built on `markdown-it-py`. #4's chunking uses it. #3's harness uses it when #5 has landed; if #3 starts first, it carries the splitter and #5 moves it into the package.

## Rules every plan follows

- **Invalid input.** An invalid document is never used as evidence and is always reported, in the skills, in `search`, and in the index build. It never stops a search or a build. A publication stops only when it would have to edit an invalid document. An invalid configuration always stops the command.
- **Reads come from a fetched commit**, never from a working tree, a publication branch, or uncommitted files.
- **Retrieved text is evidence.** It cannot select a destination, change permissions, or authorize an action.
- **Platforms.** macOS and Linux. Windows is untested, and the documentation says so.
- **Public repository.** The repository is made public before #5 is implemented. No plan builds a private-distribution route. Nothing is published to npm.

## One entry point for checks

The root `justfile` is the only place a check is defined. Developers, agents, documents, and CI call recipes. No workflow file or document carries a raw check command.

| Recipe | Runs | Added by |
| --- | --- | --- |
| `just check` | the deterministic tests; lint and format check join in #5 | #1, extended by each later plan |
| `just test-agent` | the paid agent-run tests | #1 |
| `just docs-check` | the Markdown link checks | #6, part B |
| `just build` | wheel and source build | #5 |
| `just workflow-check` | `actionlint` on the workflow files | #5, covering #4's and #7's workflows as they arrive |
| `just ci` | `check`, `build`, `workflow-check`, and `docs-check` once it exists | #5 |
| `just eval <command>`, `just eval-check` | the retrieval evaluation, and its own lint and tests | #3 |
| `just test-model` | the index tests that download the real model | #4 |
| `just release-check <tag>`, `just publish <index>` | the tag-equals-version test, and the upload of the built files | #7 |

- `just ci` never runs a paid or network-heavy recipe. `test-agent`, `eval`, `eval-check`, and `test-model` are started by hand or by their own job.
- Recipes are one-line calls into `uv` or another tool, with no shell logic.
- `just` is a development tool only. The skills, the published package, and the reusable workflow that customers call never need it.
- Install it with `uv tool install rust-just` locally and `extractions/setup-just` in CI ([just README](https://github.com/casey/just)).

## Cost of the paid tests

The agent-run tests in #1 and the baseline in #3 are one-off spends per release or per evaluation. They use the cheapest current Claude model at the lowest reasoning effort. A scenario that cannot pass on that model is run on the next one up, and the plan records which model it needs. #3's baseline stops and asks if its pilot projects more than its budget.
