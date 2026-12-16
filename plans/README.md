# Plans

One implementation plan per open issue. Each plan ends with an Implementation Prompt that a separate agent can run. This file holds the decisions that cut across plans. Where a plan and this file differ, this file wins, and the plan gets corrected.

| Issue | Plan | Depends on |
| --- | --- | --- |
| [#1](https://github.com/alex-zaikman/agent-knowledge-base/issues/1) Publish and search skills | [plan-1-skills.md](plan-1-skills.md) | nothing |
| [#6](https://github.com/alex-zaikman/agent-knowledge-base/issues/6) Open source documentation | [plan-6-open-source-docs.md](plan-6-open-source-docs.md) | part A: nothing. Part B: #1 |
| [#5](https://github.com/alex-zaikman/agent-knowledge-base/issues/5) CLI and MCP adapter | [plan-5-cli-and-mcp.md](plan-5-cli-and-mcp.md) | #1, and the repository being public |
| [#3](https://github.com/alex-zaikman/agent-knowledge-base/issues/3) LanceDB hybrid search | [plan-3-lancedb-search.md](plan-3-lancedb-search.md) | #5 |
| [#4](https://github.com/alex-zaikman/agent-knowledge-base/issues/4) Index built in CI | [plan-4-prebuilt-index.md](plan-4-prebuilt-index.md) | #3 |
| [#7](https://github.com/alex-zaikman/agent-knowledge-base/issues/7) Publish to PyPI | [plan-7-publish-to-pypi.md](plan-7-publish-to-pypi.md) | #3 and #4 |

## Build order

The rows above are in build order: #1, then #5, then #3, then #4, then #7. #1 and #5 are done. #3 and #4 come next, as soon as possible, and nothing is published to PyPI and no release is tagged until both have landed. #6 part A can run at any time and part B follows #1. Issue numbers are identifiers, not an order.

A plan was written before the milestones it depends on were built. Every Implementation Prompt therefore starts by comparing the plan with the repository as it is, adjusting the plan, and recording what changed.

## LanceDB is the search engine

Decided by the owner on 2026-12-16. It overrides every plan where they
differ, including plans 1 and 5 and the PRD history.

- **LanceDB is required, and it is a go.** The conditional milestone 3, which
  was to measure usage and decide whether hybrid retrieval was needed, is
  replaced. #3 now builds LanceDB hybrid search, and #4 builds the index in CI.
- **No text search.** `git grep` leaves the product. `search`, `list`, and the
  MCP `search` tool answer only through LanceDB, with BM25 full-text and
  vectors fused by Reciprocal Rank Fusion. No path falls back to text search.
- **The index is refreshed, never bypassed.** Before every query the command
  reconciles the index with the fetched commit, embedding only the documents
  that changed. #4's CI artifact is the fast starting point; a local cache or
  an empty index is a slower but equally correct one.
- **The model.** `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions),
  run through fastembed and ONNX Runtime at a pinned revision. No torch.
- **Base dependencies.** `lancedb` and `fastembed` join the package's base
  dependencies; there is no `index` extra. Intel macOS is unsupported, because
  LanceDB publishes no wheel for it.
- **No release until it lands.** #7 (PyPI) and the next tag wait for #3 and #4.

| Before | Now |
| --- | --- |
| #3 measures usage and decides | #3 builds the local LanceDB engine, `build`, and search on it |
| #4 conditional on #3 | #4 builds the CI index right after #3 |
| Search ranks by `git grep` line counts | Search is a LanceDB hybrid query of the fetched commit |
| An index is optional; text search covers its gaps | The index is always used, refreshed to the fetched commit first |
| Engine and model chosen by an evaluation | LanceDB 0.42.x and all-MiniLM-L6-v2, decided |
| `index` extra | Base dependencies |

## Engine first

Decided while implementing #1, and it overrides plans 1 and 5 where they
differ: the deterministic engine that plan 5 scheduled for later is built in
#1, and the two skills call it.

The first implementation of #1 followed plan 1: the skills carried the whole
Git protocol as instructions. Over eight full runs of 68 agent scenarios, one
to twelve failed each time, in different places, and one run rebased a direct
commit over a competing edit of the same document. Every step moved into a
script stopped failing. An agent follows a long exact protocol most of the
time, not every time, so no rule that must hold exactly is left to prose.

| Before | Now |
| --- | --- |
| Skills carry the protocol; `approved-body.sh` hashes | The `agent-knowledge-base` command carries every exact rule; the skills keep the judgment (is the text approved, what is it, how to answer) |
| Rules are normative in `shared/*.md`, and #5 implements them a second time | One executable form: the package and its pydantic models. `docs/reference.md` describes it |
| Milestone 1 works with nothing installed | The skills need the command (Python 3.11 or later) |
| Setup is an agent run that pushes a `knowledge-setup/…` branch | `agent-knowledge-base init` writes missing files to the working tree and commits nothing |
| The sample collection is shipped in `examples/sample-collection/` | It is a test fixture in `tests/sample_collection/`, so invented plans are not mistaken for this project's |
| Rules validated with JSON Schema files and `jsonschema` | Rules are pydantic models in `config.py`; operator settings are `pydantic-settings` with `AKB_` variables. Plan 5's `jsonschema` choice is dropped |
| New files are always `<directory>/<id>.md` | Each type has a `path` pattern |
| About 55 paid agent scenarios | The scenarios are deterministic tests against real local Git remotes; the paid tier covers only judgment |

What #5 still owns: the MCP adapter, the checks on Codex and Cursor, the
`[mcp]` extra, CI and `just ci`, lint and format, the example custom skill
and script, the install check from a public tag, and `docs/mcp.md` and
`docs/hosts.md`. It writes no `docs/cli.md`, `docs/distribution.md`, or
`docs/upgrading.md`: `docs/reference.md` is the command reference, and
`docs/setup.md` owns install and upgrade. #3, #4, and #7 extend those two.
What #5 no longer builds: the package itself, `init`, `search`, and `publish`,
which exist. Its differential test against `approved-body.sh` is dropped with
the script.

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
| Skills, the Python package with `init`, `search`, `list`, `show`, `approved-text`, `publish`, and `config`, starter files, sample collection, `docs/reference.md`, `tests/kit.py` | #1 | #5 adds the MCP adapter on the same engine; `tests/vectors/` and `tests/config_cases/` stay the shared proof |
| Skill, schema, and release versioning; `CHANGELOG.md`; one `vX.Y.Z` tag for everything in the repository | #1 | The package version is in the same check from #1 |
| `justfile` | #1 creates it | every later plan adds recipes |
| `docs/setup.md` | #1 | #6, #5, and #7 extend it in place |
| `docs/usage.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, README | #6 | #1, #5, and #7 each add their own short paragraph or link, in place |
| `mcp`, the `[mcp]` extra, `.github/workflows/ci.yml`, lint and format, host verification, the examples | #5 | #3 adds `lancedb` and `fastembed` as base dependencies; #4 adds none |
| The LanceDB engine, the model, chunking, the manifest, `build`, and search, `list`, and MCP `search` on the index | #3 | #4 adds `build --from`, and takes the toolkit version out of the index identity |
| The published artifact and starting from it when the local index is empty, `prune`, the reusable workflow, the workflow caller that `init` scaffolds | #4 | There is no `pull` command |
| The PyPI release job | #7 | |

One section splitter exists: `sections.py`, built on `markdown-it-py`. #3's chunking uses it.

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
| `just check` | the deterministic tests; `just lint` and `just format-check` join in #5 | #1, extended by each later plan |
| `just test-agent` | the paid agent-run tests | #1 |
| `just docs-check` | the Markdown link checks | #6, part B |
| `just build` | wheel and source build | #5 |
| `just workflow-check` | `actionlint` on the workflow files | #5, covering #4's and #7's workflows as they arrive |
| `just ci` | `check`, `build`, `workflow-check`, and `docs-check` once it exists | #5 |
| `just install-check <ref>` | the install of a public tag or commit with no credential, through `scripts/install-check.sh` | #5 |
| `just test-model` | the search tests that download the real model, including the retrieval-quality set | #3 |
| `just release-check <tag>`, `just publish <index>` | the tag-equals-version test, and the upload of the built files | #7 |

- `just ci` never runs a paid or network-heavy recipe. `test-agent` and `test-model` are started by hand or by their own job.
- Recipes are one-line calls into `uv`, another tool, or a script under `scripts/`, with no shell logic of their own.
- `just` is a development tool only. The skills, the published package, and the reusable workflow that customers call never need it.
- Install it with `uv tool install rust-just` locally and `extractions/setup-just` in CI ([just README](https://github.com/casey/just)).

## Cost of the paid tests

The agent-run tests are one-off spends per release. They use the cheapest current Claude model at the lowest reasoning effort. A scenario that cannot pass on that model is run on the next one up, and the plan records which model it needs.
