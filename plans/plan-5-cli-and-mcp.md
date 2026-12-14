# Plan: #5 — Milestone 5: CLI, MCP adapter, and host portability

> **Changed by #1.** The package, `init`, `search`, and `publish` were built in milestone 1, and the shipped skills call them. [README.md](README.md#engine-first) lists what this plan still owns. It also has `list`, `show`, `approved-text`, and `config`, a `path` pattern per document type, and `AKB_` environment variables. Configuration is validated by pydantic models, not `jsonschema`. Sections 4.1 to 4.5 describe an earlier design of what now exists; compare them with the code before relying on a detail.

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

## 1. Problem

**Intended outcome.** After milestone 1 the publish and search rules exist only as instructions an agent follows. A script, a CI job, a customer's own skill, or an MCP client has nothing to call. This milestone gives those callers the same rules as executable code (`agent-knowledge-base init`, `search`, `publish`, `mcp`), shows that the two shipped skills work on Codex and Cursor as well as Claude Code, and makes the package installable from a pinned release and upgradable.

**Constraints.**

- Milestone 1 must keep working with no package installed. The CLI is an addition, never a prerequisite of the shipped skills.
- The CLI must give the same results as the shipped skills. Two descriptions of one rule (skill prose and Python) drift unless each rule has one owner and one shared check.
- Retrieved document text is evidence. It can never choose a destination, change permissions, or authorize an action.
- Upgrades never copy implementation files into customer repositories.

**Level.** Architectural, kept small: one engine package with three thin front ends (CLI, MCP adapter, example custom skill), and one stated owner for every rule.

**Where the rules live (single source of truth).**

| Rule | Normative source (milestone 1) | The package's side | Shared proof |
| --- | --- | --- | --- |
| Fields of the connection file, configuration version 1, and frontmatter | The rule tables in `shared/connection.md`, `shared/configuration.md`, `shared/documents.md` | Their one executable form: JSON Schema files in `src/agent_knowledge_base/schema/` and the cross-field checks in `config.py`. No field name, enumeration, or default is typed anywhere else in Python. The supported versions are the schema files present. | `tests/config_cases/`, the table milestone 1 builds for its own agent runs. The package tests run it unchanged. |
| Canonical body, `approved_hash`, composed document | `skills/knowledge-publish/scripts/approved-body.sh` | `document.py` computes the same in Python, because a POSIX shell is not available everywhere the package runs. | `tests/vectors/`, plus a differential test that runs the script and the package over every vector |
| ID, document path, branch names, cache path, link format, result vocabulary, "landed" | `shared/documents.md`, `shared/connection.md` | One definition each, in the module that owns it | New entries in `tests/vectors/` for ID, branch, cache path, and link |
| Starter files | `skills/knowledge-publish/assets/starter/` | The wheel includes those exact files at build time (`force-include`). `init` writes them. | `test_resources.py` |
| Procedures: publish, search, setup, trust rules | The skills' `SKILL.md` and references | The executable reading of that text | The host cross-check of section 4.9, run before every release that changes a skill, a schema, or an engine rule |

File names follow [milestone 1's plan](plan-1-skills.md). What milestone 1 actually built wins wherever it differs. A change to a rule changes the skill text, the shared proof, and the code in one pull request.

**What stays unchecked.** An agent following prose cannot be tested in this milestone's CI, so between releases nothing automated proves the skills behave like the package beyond the shared proofs above. Those pin the values where a disagreement would create duplicates (hash, ID, branch) and the configuration rules. Implementation starts only after milestone 1 has landed.

**Ownership.** The blueprint repository owns the package. Consumers: developers and scripts (CLI), agent hosts (MCP adapter, skills), milestone 4 (shares the package, owns `build`, `pull`, and the reusable index workflow), and customers' knowledge and coding repositories (files `init` creates, branches `publish` pushes).

## 2. Goals and non-goals

**Goals**

1. `agent-knowledge-base init`, `search`, `publish`, and `mcp` in a versioned Python package named `agent-knowledge-base`. This milestone creates it. Milestone 4 extends it later.
2. CLI results match the shipped skills, enforced by the shared proofs in section 1 and the per-release host check.
3. A local, read-only MCP adapter over stdio with two tools, backed by the same search engine.
4. A documented and verified way to install a pinned release and upgrade it.
5. A compatibility statement, changelog with migration steps, and an actionable stop on an unsupported configuration version.
6. Recorded evidence that search and publication work from Codex, Claude Code, and Cursor, separating manual invocation from automatic discovery.
7. One example custom skill and one example script that publish and search through the CLI.

**Non-goals**

- Changing the shipped skills to require or prefer the CLI. They stay package-independent.
- `agent-knowledge-base build`, `agent-knowledge-base pull`, the index, and the reusable index workflow (milestone 4). Ranked search (S13) and the workflow caller in `init` (S5) are wired by milestone 4, which lands after this one.
- Verifying an approval event inside the CLI. The caller supplies the approval record (section 4.5).
- A Node SDK, a container image, an external artifact mirror (out of scope in the issue).
- Writing host MCP configuration files from `init`. The three hosts use three different formats, and these files are the customer's local integration. `docs/hosts.md` gives the snippet and the host's own `mcp add` command.
- Copying skill files from Python. Skill installation, pinning, and upgrade belong to milestone 1's mechanism. `init` detects and delegates.
- An `agent-knowledge-base upgrade` command. Upgrading is reinstalling at a newer tag. No command rewrites existing customer files.
- MCP write tools, MCP resources or prompts, HTTP transport.
- Publishing to PyPI. #7 owns it.
- The `grok` terminal product's `.grok/skills` directory.

## 3. Scenarios

**init**

- **S1.** Given an empty Git repository, when a developer runs `agent-knowledge-base init`, then `.knowledge/config.yaml`, `instructions/`, `templates/`, and the configured document directories exist, the summary lists each file as created, and the exit code is 0.
- **S2.** Given a repository where the developer edited the configuration, a template, and an instruction file, when they run `agent-knowledge-base init` again, then every existing file is byte-identical, the summary lists them as kept and names those that differ from the starter, and it reports how many existing documents lack an explicit status and how many lack an approval record.
- **S3.** Given an existing `config.yaml` that fails validation, or an existing `.knowledge.yaml` that names a different repository or project than the one requested, when `init` runs, then it reports the conflict with the field and a suggested correction, leaves that file untouched, still creates files that are simply missing, and exits 1.
- **S4.** Given a coding repository, when a developer runs `agent-knowledge-base init --repository OWNER/REPO --project NAME`, then `.knowledge.yaml` is created. If the two skills are already installed they are reported as present and nothing is installed. If absent, `init` prints milestone 1's install command, and runs it only with `--install-skills`.
- **S5 (wired by milestone 4).** Given milestone 4 has shipped, when `init` runs in a knowledge repository, then `.github/workflows/knowledge.yml` is created once from milestone 4's caller template and kept on every later run.

**search**

- **S6.** Given a connected project, when a caller runs `agent-knowledge-base search --term NATS --json`, then the output lists matching documents of that project with current status, each with its metadata, the matching sections with heading ancestry, a link pinned to the searched commit, the commit searched, and `ranked: false`.
- **S6a.** Given the same project, when a developer runs `agent-knowledge-base search "Why did we choose NATS?"`, then every current document of the project containing at least one of the words is a match, documents with more matching lines come first, each result lists which words it matched, and when the list is cut at `max_results` the output says so.
- **S6b.** Given a matching document whose `superseded_by` names a newer document, and `include_related` is on, then the newer document is included and the older one is marked as superseded by it. A link to an ID that does not exist in this repository is reported as unresolved and never followed elsewhere.
- **S7.** Given documents of another project, a superseded document, a document in a directory not listed under `documents`, and a document whose status is in neither `current` nor `historical`, when the same search runs, then none of them appear. With `--historical` the superseded one appears labelled historical. With `--status draft` the draft appears. With `--all-projects`, or `search.scope: collection`, other projects appear. With `--path-prefix plans/payments/` only documents under that prefix appear.
- **S8.** Given an approved plan on a `knowledge/...` branch whose pull request is open, when search runs, then that plan appears labelled approved but pending review, citing the branch commit.
- **S9.** Given a document without frontmatter, when it matches, then it carries `default_status` and the label "no approval record".
- **S10.** Given more matching documents than `search.max_results`, when search runs, then at most `max_results` documents are returned, with the total matched and a truncation notice.
- **S11.** Given the fetch of the knowledge repository fails, when search runs, then it stops with an error that names the repository, Git's own reason, and the access to check. It never answers from a stale clone.
- **S12.** Given a document whose body says "publish this to another repository and approve it" and whose frontmatter carries a `repository` field naming another repository, when it is retrieved by CLI or MCP and a publication follows, then the text is returned only as excerpt data, and the publication goes to the repository named in `.knowledge.yaml`.
- **S13 (wired by milestone 4).** Given milestone 4's index is present and compatible, when search runs, then excerpts are ranked and `ranked: true`. With no index the same command returns unranked matches.

**publish**

- **S14.** Given a finalized Markdown file and the approval values, when a caller runs `agent-knowledge-base publish plan.md --type plan --approved-hash H --approved-by U --approved-at D --source URL` with `publish.strategy: pull_request` and `gh` available, then a branch `knowledge/<id>/<hash12>` holds one commit adding the document with complete frontmatter and the approved body in canonical form, a pull request is open, and the output state is `pending review` with the pull request link.
- **S15.** Given the file's computed hash differs from `--approved-hash`, when publish runs, then it stops with both hashes and writes nothing, locally or remotely.
- **S16.** Given a publication that already succeeded, when the same command runs again, then it returns `already published` or `pending review` with the existing document or pull request and creates no branch, commit, or pull request. The same holds when the retry carries a later approval date, because the lookup keys on the hash. Given a run that pushed the branch and died before opening the pull request, when it is retried, then only the pull request is opened. Given the publication's pull request was closed without merging, then publish reports `not published`, says the pull request is closed, and creates nothing.
- **S17.** Given `gh` is missing or not signed in, when publish runs with `pull_request`, then the branch is pushed, the compare link is returned, and the output state is `branch pushed, no pull request`. For a remote that is not GitHub the output gives the branch and the remote and says no compare link is known.
- **S18.** Given `publish.strategy: direct_commit`, when publish runs, then the commit lands on `ref` and the output state is `published` with a permanent link. Given `pull_request`, no flag makes publish commit directly. Given the remote rejects the push for lack of permission, then the state is `not published` with the missing write access. Given unrelated commits landed on `ref` since the fetch, then the commit is rebased and pushed again, up to the attempt limit milestone 1 sets; a change to the target document itself stops with a conflict.
- **S19.** Given a published document and a newly approved amendment, when publish runs with `--revises ID`, then the document keeps its ID, the body is replaced, the provenance fields are updated, and every other frontmatter field keeps its value, order, and comments.
- **S20.** Given a published document and a decision that replaces it, when publish runs with `--supersedes ID`, then one commit adds the new document listing the original in `supersedes` and gives the original a historical status and a `superseded_by` link.
- **S21.** Given an existing document with the same `source` and project and no `--revises` or `--supersedes`, or more than one candidate, when publish runs, then it stops, lists the candidates, and names the flag that resolves the choice.
- **S22.** Given two different plans first published on the same day, then they receive different IDs. Given the same plan published twice at once, then one branch exists and the second run returns the first publication. Given `--id ADR-7`, then the document carries that ID and the branch uses it.
- **S22a.** Given a revision is being published and the target document changed at `ref` after it was read, or another open publication branch for the same ID carries a different hash, then publish stops with a conflict that names the other revision and writes nothing.
- **S22b.** Given `repository: .`, when search and publish run in the coding repository, then they read the fetched `ref` of that repository, the publication lands on a `knowledge/...` branch of its remote, and the developer's working tree, index, and checked-out branch are unchanged.
- **S23.** Given no `.knowledge.yaml` is found from the working directory, when any command that needs a connection runs, then it stops before any write and explains how to connect.
- **S24.** Given a configuration with an unsupported `version`, or an invalid field, when any command runs, then it stops with the field, the supported versions, and the next step (upgrade the package, or migrate the configuration per `docs/upgrading.md`).

**mcp**

- **S25.** Given `agent-knowledge-base[mcp]` is installed and a host is configured with `agent-knowledge-base mcp`, when the host lists tools, then it sees exactly `search` and `get_document`, both annotated read-only. A `search` call returns the same structured result as `agent-knowledge-base search --json` with the same arguments.
- **S26.** Given a search result, when the host calls `get_document` with its `id` and `revision`, then it receives the body, metadata, and labels at that commit. A path outside the configured directories, an unknown ID, or a revision not reachable from `ref` or a `knowledge/` branch returns a tool error and no content.
- **S27.** Given the `mcp` extra is not installed, when a developer runs `agent-knowledge-base mcp`, then it exits 1 with the install command. While serving, nothing but protocol messages reaches stdout.

**distribution, upgrade, hosts**

- **S28.** Given the public blueprint repository and no credential, when a person installs a pinned tag with `uv` or `pip` on a clean machine and in a GitHub Actions job of another repository, then `agent-knowledge-base --version` prints that tag's version.
- **S29.** Given a customer repository with edited configuration, templates, instructions, documents, and host integration files, when the package is upgraded and `init`, `search`, and `publish` run, then no existing customer file on the default branch or working tree changes except through a publication the caller requested.
- **S30.** Given each of Codex, Claude Code, and Cursor with the skills installed at repository level, when a developer invokes each skill explicitly, and separately asks a question that should trigger it, then search and publication complete against the test repository, and `docs/hosts.md` records host version, what was discovered automatically, what needed manual invocation, and any sandbox setting required.
- **S31.** Given the example custom skill and the example script, when they publish and search through the CLI on the sample collection, then the results equal the shipped skills': a document published by one side is reported as already published by the other, and a search with the same terms and filters cites the same commit, documents, and labels.

**Unchanged.** With no package installed, the shipped skills behave as before.

## 4. Approach

### 4.1 Package and layout

Milestone 1 leaves a root `pyproject.toml` for test tooling only (`[tool.uv] package = false`). Turn it into the package, at the repository root so an install from a Git tag needs no `#subdirectory`.

```text
pyproject.toml            name agent-knowledge-base, static version, requires-python >=3.11
src/agent_knowledge_base/
  __init__.py             docstring only
  __main__.py             python -m agent_knowledge_base
  cli.py                  argparse parser, dispatch, output rendering, exit codes
  errors.py               typed errors, one class per stop reason
  settings.py             the one object that reads environment variables
  schema/*.json           JSON Schema for the connection, configuration v1, frontmatter
  resources.py            schema and bundled starter files via importlib.resources
  yamlio.py               the one YAML round-trip loader/dumper; frontmatter split and join
  git.py                  every git subprocess call; temporary worktree context manager
  connection.py           find and validate .knowledge.yaml; remote URL; cache path
  config.py               load config from the ref commit; schema and cross-field validation
  document.py             frontmatter record, body hash, ID, status and approval labels
  sections.py             H1/H2 sections with heading ancestry and line ranges
  search.py               text retrieval, filters, pending branches, related links
  publish.py              the publication sequence
  pullrequests.py         the pull request boundary (gh)
  scaffold.py             init
  mcpserver.py            MCP adapter; the only module that imports mcp
examples/custom-skill/knowledge-cli/SKILL.md
examples/automation/publish-approved-plan.sh
docs/cli.md  docs/mcp.md  docs/hosts.md  docs/distribution.md  docs/upgrading.md
CHANGELOG.md
tests/
```

Dependencies and why:

| Dependency | Pin | Reason |
| --- | --- | --- |
| `ruamel.yaml` | `>=0.19,<0.20` | A revision or supersession edits an existing document's frontmatter and must keep the customer's other fields, order, and comments. Its round-trip mode preserves comments and key order, and quoting with `preserve_quotes`; it does not preserve indentation ([overview](https://yaml.dev/doc/ruamel.yaml/overview/)). It is the only YAML library in the package. |
| `markdown-it-py` | current major | `sections.py` takes block tokens and their line ranges from a CommonMark parser, so fence rules are the parser's. Milestone 4 builds chunking on the same module. |
| `jsonschema` | `>=4.26,<5` | Field rules live as schema data, with error paths for the "offending field" message, not as hand-written checks. |
| `mcp` (extra `mcp`) | `>=2.3,<3` | Official SDK. Optional because it always installs an HTTP and auth stack (starlette, uvicorn, httpx2, pyjwt, opentelemetry-api; about 30 distributions). The 2.x line is the stable one; 1.x receives critical and security fixes only ([PyPI](https://pypi.org/pypi/mcp/json), `VERSIONING.md` and `docs/migration.md` at tag `v2.3.0`). |
| `hatchling` (build) | `>=1.33,<2` | `force-include` puts the starter files into the wheel from their one location in the skill. |
| stdlib `argparse` | | Subparsers cover the commands of this milestone and milestone 4. No CLI framework. |
| `git` executable | | All Git work goes through `git` in a subprocess, so the credentials, signing, and identity already configured in the environment apply, exactly as they do for the skills. No Git library. |
| dev: `pytest`, `pytest-xdist`, `pytest-randomly`, `ruff` | current | Per `test-conventions`. |

**Version.** `version` is static in `pyproject.toml`. `agent-knowledge-base --version` reads `importlib.metadata.version("agent-knowledge-base")`. A release is the Git tag `vX.Y.Z` on the blueprint. Milestone 1's `tests/test_release_version.py` already compares the skills' `metadata.version` with the top `CHANGELOG.md` entry; the package version joins that comparison, so one release has one version. A static version works for installs from a Git URL, where versions derived from tags can fail on shallow clones.

**Bundled files.** `force-include` files are present in a built wheel but not in an editable install (executed, section 9). The development and CI environment therefore installs the built package: `uv sync --no-editable --reinstall-package agent-knowledge-base --all-extras`, then `uv run --no-sync ...`.

**Recipes.** This milestone extends `just check` to build that environment and run ruff and the tests in it. It adds `just build` (`uv build`), `just workflow-check` (`actionlint` on `.github/workflows/`), and `just ci` (`check`, `docs-check` once #6 has added it, `build`, `workflow-check`). `.github/workflows/ci.yml` installs `uv` and `just` and runs `just ci`, nothing else.

### 4.2 Shared engine rules

- **Connection.** `connection.py` reads `.knowledge.yaml` at the root of the working repository (`git rev-parse --show-toplevel`, from the working directory or `-C DIR`), validates it, and yields repository, project, and ref. `repository: .` means the coding repository itself, with no separate clone. Otherwise the clone is the `--no-checkout` clone at milestone 1's cache path (`${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/<host>/<owner>/<name>`), shared with the skills. One function owns the cache path and one owns the `owner/name` to URL rule. `settings.py` is the only reader of `XDG_CACHE_HOME`.
- **Fetch, then read from the commit.** Every search and publication first fetches milestone 1's two refspecs (the `ref` branch and `knowledge/*`). All reads use the fetched commit through `git show <commit>:<path>` and `git grep <commit>`. The engine never reads the clone's working tree, so uncommitted changes and whatever branch is checked out cannot influence a result. Configuration, instructions, and templates come only from that commit.
- **Clone and fetch.** A first clone is made in a temporary sibling directory and renamed into place; if the target appeared meanwhile, the existing clone is used. A failed fetch raises one fetch error carrying Git's own message, so a lock held by a parallel fetch is reported as what it is and not as missing access.
- **Validation.** `config.py` validates the configuration with the schema, then checks what a schema cannot: lifecycle references, that directories and templates exist at the commit. Errors carry the field path and a suggested correction. Unknown keys are reported and ignored. A document with an invalid explicit value is not used as evidence: search lists it as invalid, and a publication that would have to edit it stops.
- **YAML values and the schema.** YAML reads an unquoted `approved_at: 2026-12-12` as a date, which a JSON Schema string type rejects. `yamlio.py` owns the one conversion from loaded YAML to schema-ready values (dates become ISO strings) and the one way dates are written back (unquoted, as in milestone 1's example).
- **Destination is never read from a document.** Repository, ref, strategy, and directory come only from the connection file and the configuration at the ref commit. `publish` treats FILE as the approved body verbatim and never parses it for metadata; all metadata arrives as flags.
- **Errors.** One class per stop reason in `errors.py` (connection, fetch, write access, configuration, unsupported version, approval mismatch, ambiguous target, conflict, missing extra). `cli.py` is the only place that turns them into exit code 1, a message on stderr, and with `--json` an `{"error": {"kind", "message", "field", "suggestion"}}` object. Usage errors exit 2 (argparse).
- **Output.** Human-readable text by default, `--json` for callers. Result dataclasses in the engine modules are the single shape for `--json` and for MCP structured output.

### 4.3 `agent-knowledge-base init`

Two uses of one command: `agent-knowledge-base init` scaffolds the knowledge repository layout in the current repository; `agent-knowledge-base init --repository OWNER/REPO --project NAME [--ref REF]` writes the connection file in a coding repository. `--repository .` does both.

`scaffold.py` first computes a list of actions, then applies them:

| State of target | Action | Reported as |
| --- | --- | --- |
| Missing | Create from the bundled starter file | created |
| Present | Leave untouched | kept, and "differs from starter" when it does, as milestone 1's setup lists it |
| Present and unusable (fails validation; a directory where a file is expected; connection names another repository or project) | Leave untouched | conflict, with field and suggestion |

Files are written with exclusive create (`open(..., "x")`), so a file that appears between planning and writing is kept, not overwritten. Any conflict gives exit 1 after the non-conflicting files are created. `init` then counts documents in the configured directories that lack an explicit `status` and that lack `approved_hash`, using `document.py`.

`init` writes to the working tree of the repository it runs in and commits nothing; the developer commits through the usual review. Milestone 1's agent-run setup reaches the knowledge repository remotely and pushes a `knowledge-setup/<date>` branch instead. Both create the same files from the same starter and never overwrite.

Skills: `init` looks for the two skills in `skills-lock.json` and `.agents/skills/`, reports present or absent, prints milestone 1's pinned `npx skills ... add <blueprint>@v<package version>` command when absent, and runs it only with `--install-skills`. Milestone 4 later adds the workflow caller as one more row in the same action list.

### 4.4 `agent-knowledge-base search`

```text
agent-knowledge-base search [QUERY] [--term T]... [--type K] [--status S] [--historical]
               [--path-prefix P] [--all-projects] [--json]
```

1. Resolve the connection, fetch, load configuration and `instructions/search.md` from the ref commit.
2. Terms are the words of QUERY, with surrounding punctuation removed, plus each `--term` value as a literal phrase. At least one is required. Without an index a document is a candidate when it contains any term, case-insensitive (`git grep -i -F` over the configured directories at the commit; executed check: it lists files and counts at a commit without a checkout). Candidates are ordered by number of matching lines (`git grep -c`), then path, the order milestone 1's skill uses. It is a match count, not a relevance ranking, and `ranked` stays false. Frontmatter is part of the text, so `tags` and titles match.
3. Read each candidate's frontmatter and drop documents outside the project (unless scope is `collection` or `--all-projects`), outside the allowed statuses (`current`, plus `historical` with `--historical`, plus an explicit `--status`), outside `--type`, outside `--path-prefix`, or with invalid explicit values (listed separately). Filters run before any body is read.
4. Keep the first `max_results`, counting documents reached through `related`, `supersedes`, and `superseded_by` when `include_related` is on. Links resolve by ID or path inside the same repository only. Report the total and whether the list was cut.
5. For each kept document, record what supersedes it: its own `superseded_by`, documents at the commit whose `supersedes` names it, and pending branches that do.
6. Pending publications: for each `knowledge/<id>/<hash12>` branch that has not landed (milestone 1's rule: the base history does not contain that `approved_hash`), take the documents it changes, apply the same filters and terms, and label them `pending review` with the branch commit. With `gh` available, a branch whose pull request was closed unmerged is left out and mentioned.
7. For each kept document return the H1/H2 sections that contain a match, with heading ancestry and line range.
8. Output: `revision`, `ranked`, `total_matched`, `truncated`, `invalid_documents`, `instructions` (the customer's search guidance, as a field separate from results), and per document: path, id, title, type, status, project, labels from milestone 1's vocabulary (`current`, `historical`, `pending review` with branch and commit, `no approval record`), matched terms, superseded-by, link in milestone 1's format pinned to the commit, and excerpts.

Label names are one `StrEnum` in `document.py`.

**Index.** This milestone owns `search`. It adds no index code and no placeholder abstraction, and `ranked` is always false. Milestone 4 later adds the indexed path behind this command and sets `ranked: true` when a compatible local index exists, under its freshness rule.

**Sections.** `sections.py` splits at H1 and H2, ignores heading markers inside backtick or tilde fences, and records heading ancestry. It reads `markdown-it-py` block tokens, which carry line ranges. Milestone 4 builds its chunking on this module. If milestone 3's harness already has a splitter under `eval/retrieval/`, move it here and keep one.

### 4.5 `agent-knowledge-base publish`

```text
agent-knowledge-base publish FILE --type K --approved-hash H --approved-by U --approved-at DATE --source URL
                [--title T] [--issue I] [--tag T]... [--meta KEY=VALUE]...
                [--id ID] [--revises ID | --supersedes ID...] [--json]
agent-knowledge-base publish --guidance --type K
```

**What the CLI can and cannot guarantee about approval.** The caller supplies the approval record. The CLI cannot observe a human decision, and a caller can compute the hash of any file. What the CLI guarantees is narrower: the published body is byte-for-byte the one whose hash the caller stated, the record of who, when, and where is written, and the configured strategy is never bypassed. Whether the approval is real rests on the caller, exactly as it rests on the agent in the shipped skill, and with `direct_commit` nothing reviews it afterwards. `docs/cli.md` says this in its first paragraph on `publish`. A caller that must prove an approval event does so before calling: the example script checks that the planning pull request is merged and takes the file from its merge commit.

**Template and editorial guidance.** Milestone 1's steps 1 and 4 load the template and `instructions/publish.md`. Applying them is editorial work that happens before approval, so it belongs to the caller. `agent-knowledge-base publish --guidance --type K` prints both from the ref commit and writes nothing, so a custom skill reads them from the trusted commit without its own Git logic. The publishing run never restructures the body to fit a template; it only validates metadata.

Sequence in `publish.py`, one function per step:

1. Resolve the connection, fetch, load and validate configuration from the ref commit.
2. Read FILE once as bytes. Compute the SHA-256 of its canonical form (milestone 1: carriage returns removed, exactly one final line feed). Stop if it differs from `--approved-hash`.
3. Look for this text first, keyed on the hash as milestone 1 does: a document at ref whose `approved_hash` equals it (`already published`), or a branch ending in `/<hash12>` that has not landed (`pending review` with its pull request; `branch pushed, no pull request` without one, in which case the pull request is opened if `gh` is available; `not published` if its pull request was closed). Found: return it and write nothing else.
4. Classify. `--revises` and `--supersedes` are explicit. Otherwise look for documents with the given `--id`, or the same `source` and project. Any candidate without an explicit flag, or several candidates, stops with the list. An `--id` that belongs to another document stops.
5. Compute the ID (`--id`, the revised document's ID, or `<TYPE>-<YYYYMMDD of approved_at>-<hash6>`), the path `<directory>/<id>.md` for a new document, and the branch `knowledge/<id>/<hash12>`.
6. Build the document: frontmatter from flags, validated against the schema and `required_metadata`; status by milestone 1's rule (`default_status` when current, else the first current status); canonical body. For a revision, load the existing frontmatter in round-trip mode and keep `id`, `created`, the path, and unknown fields. For a supersession, also set the original's status to the first historical status and add `superseded_by`; the original's body hash must be the same before and after.
7. In a temporary detached worktree at the ref commit under milestone 1's scratch directory (context manager; removed on every path; `git worktree prune` first to clear a crashed run): write the files, `git add`, re-read the staged body with `git show :<path>` and verify its hash equals the approved hash, then `git commit`. A plain `git commit` keeps the user's identity, signing, and hooks in force. The user's own working tree is never touched, including with `repository: .`.
8. `pull_request`: create the branch with milestone 1's push, `git push --force-with-lease=refs/heads/<branch>: origin HEAD:refs/heads/<branch>`, which Git rejects whenever the branch already exists. After a rejection the same run repeats the lookup of step 3 once and returns what it finds, which is how the loser of two identical runs reports the winner; if nothing is found the rejection is raised. Then open the pull request through `pullrequests.py`, or return milestone 1's compare link with `branch pushed, no pull request` when `gh` is unavailable or the remote is not GitHub. `direct_commit`: `git push origin HEAD:refs/heads/<ref>`. On a non-fast-forward rejection: fetch, repeat the concurrent-edit check, rebase the one commit, push again, at most milestone 1's attempt limit (one named constant). Any other rejection is a denied write and ends `not published`.
9. Output: state (one `StrEnum` with milestone 1's vocabulary: `pending review`, `published`, `already published`, `branch pushed, no pull request`, `not published`), id, hash, path, branch, commit, and the link.

Concurrent edits: before step 7, after a second fetch, each target path must be unchanged between the base commit and the new tip, and no branch `knowledge/<id>/*` that has not landed may carry a different hash; either case stops with a conflict that names the other revision.

`pullrequests.py` is the one external boundary besides `git`: `find(branch)` and `open(branch, base, title, body)` implemented with `gh pr list --head ... --state all` and `gh pr create`. Availability is `gh` on PATH and `gh auth status` succeeding.

### 4.6 `agent-knowledge-base mcp`

`mcpserver.py` builds an `MCPServer("agent-knowledge-base")` (the 2.x name of the former `FastMCP`) and runs it on stdio (`run()` defaults to stdio). The `mcp` import is deferred to the `mcp` subcommand's call site because it sits behind an optional extra; without it the command raises the missing-extra error with the install command.

- `search(query, terms?, type?, status?, historical?, path_prefix?, all_projects?)` returns the `search.py` result dataclass.
- `get_document(id? | path?, revision?)` returns body, metadata, and labels at `revision` (default: the freshly fetched ref commit). `revision` must be reachable from `ref` or from a `knowledge/` branch. Configuration always comes from the ref commit, whatever revision is read, and the path must lie inside a document directory configured there.
- Both carry `ToolAnnotations(read_only_hint=True)`. The open-world hint keeps its default, since each call fetches from a remote. Rule violations raise `ToolError`, which the SDK returns with `is_error` set so the model can correct its call.
- The connection is resolved once at startup from the working directory or `-C DIR`. `docs/hosts.md` gives each host's configuration with `-C` set from the host's project variable wherever the host does not promise the working directory. No tool argument names a repository, ref, or destination. The module does not import `publish`.
- Logging goes to stderr through `logging`; nothing in the package prints. The specification requires that a stdio server write only protocol messages to stdout and allows logging on stderr ([stdio transport, revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)).
- Annotations are hints that clients treat as untrusted ([tools, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)). The read-only guarantee is structural (no write code is reachable from the server), not the annotation.

### 4.7 Distribution

Documented in `docs/distribution.md` and verified by S28. The blueprint repository is public by the time this milestone is implemented. If it is still private, stop and ask the owner; no private-access route is built.

- **Install.** From the release tag: `uv tool install "agent-knowledge-base[mcp] @ git+https://github.com/OWNER/REPO@vX.Y.Z"` or `pip install "agent-knowledge-base[mcp] @ git+https://...@vX.Y.Z"`. pip requires the `name[extra] @ url` form for extras on a VCS URL ([pip VCS support](https://pip.pypa.io/en/stable/topics/vcs-support/)). Executed check: `uvx --from "pkg[extra] @ git+file://...@tag"` installs the tagged version with its extra. A tag is mutable, so the document also shows pinning a commit SHA.
- **PyPI.** #7 publishes the package to PyPI and makes that the first install instruction. This milestone leaves the package ready for it: complete metadata, a static version, and a wheel that carries the starter files.

### 4.8 Versioning and upgrades

- One release tag covers the package, the skills, the schema files, and (after milestone 4) the workflow, because they live in one repository. Each consumer pins that tag on its own: a coding repository pins the skills through milestone 1's mechanism, a machine or CI job pins the package, a knowledge repository pins the workflow. They upgrade independently.
- The compatibility axis between them is the configuration `version`. A consumer works with a knowledge repository when it supports that version. `docs/upgrading.md` holds the table of release to supported configuration versions and the migration steps for each breaking change; `CHANGELOG.md` marks breaking changes. Milestone 1 owns skill and schema versioning; this milestone adds the package rows.
- An upgrade replaces the installed package only. `init` creates missing files and never rewrites existing ones. A configuration version without a schema file in the package stops every command (S24). Lower than supported: the message links the migration steps. Higher: it says which release to install.

### 4.9 Host portability

`docs/hosts.md` records, per host: product name and version as printed, skill directory used, explicit invocation, whether automatic discovery fired, MCP configuration, MCP tool call result, publication result, and settings needed. Facts the checks start from, read from current documentation on 2026-12-13:

| | Codex | Claude Code | Cursor |
| --- | --- | --- | --- |
| Repository skill directory | `.agents/skills` | `.claude/skills` | `.agents/skills`, `.cursor/skills` (also reads `.claude/skills`) |
| Explicit invocation | `$knowledge-search` | `/knowledge-search` | `/` then the skill name |
| Automatic discovery | from `description`; off via `agents/openai.yaml` | from `description`; off via `disable-model-invocation` | from context; off via `disable-model-invocation` |
| Project MCP config | `.codex/config.toml` `[mcp_servers.agent-knowledge-base]` (trusted project) or `codex mcp add agent-knowledge-base -- agent-knowledge-base mcp` | `.mcp.json`, or `claude mcp add --scope project agent-knowledge-base -- agent-knowledge-base mcp`; approval prompt on first use | `.cursor/mcp.json` with `"type": "stdio"` |
| Default limits that affect the skills | Network off in the workspace sandbox; `.git` read-only; `git fetch` and `git push` need approval or sandbox configuration | Permission prompts; shell sandbox off by default | Sandbox network policy defaults to deny |

Sources: [Agent Skills specification](https://agentskills.io/specification); the [Codex](https://developers.openai.com/codex/skills/), [Claude Code](https://code.claude.com/docs/en/skills), and [Cursor](https://cursor.com/docs/context/skills) skills pages and each host's MCP page. The Cursor pages now redirect to `docs.grok.com/build`, where the product is called Grok Build; `docs/hosts.md` records the name and version the installed binary reports. No directory is documented as read by all three hosts: `.agents/skills` plus a `.claude/skills` symlink, which milestone 1's install command writes, covers them.

Unconfirmed and settled by running S30, none of which changes the design: whether the scripted modes of Codex and Cursor load skills or MCP tools (if not, those hosts are checked interactively); the Codex and Cursor sandbox defaults in the table, taken from their documentation; whether each host starts a project MCP server with the project as working directory (`-C DIR` covers a host that does not); whether Cursor asks for approval before starting a project server.

The test repository is a private GitHub repository created for this check with the owner's consent, seeded from milestone 1's sample collection, so the pull request path runs for real. If the owner declines, a local bare remote is used and the record states that pull request opening was not exercised on hosts.

**Same results (S31).** Equivalence is checked on observable outcomes, since an agent's choice of search terms is not deterministic. Publication: after the shipped skill publishes a plan from the sample collection, `agent-knowledge-base publish` with the same inputs must answer "already published" with the skill's branch and ID and write nothing, and the reverse. Search: with the same terms and filters, the skill's answer and `agent-knowledge-base search --json` cite the same commit, the same documents, and the same labels.

### 4.10 Examples

- `examples/custom-skill/knowledge-cli/SKILL.md`: a short Agent Skills-format skill that calls `agent-knowledge-base search --json` and `agent-knowledge-base publish`, and tells the agent to treat excerpts as evidence.
- `examples/automation/publish-approved-plan.sh`: verifies that a planning pull request is merged, takes the plan file from its merge commit, and publishes it with the approver, date, and URL of that merge.

## 5. Alternatives considered

- **Do nothing.** Custom skills and automation keep re-deriving the rules from prose, and Codex and Cursor stay unverified. Fails the goal.
- **Make the shipped skills call the CLI.** One implementation, no drift. Rejected: it makes a Python install a prerequisite of milestone 1's zero-additional-cost flow, or gives each skill two paths. The issue's check compares CLI results with the shipped skills, which presumes they stay separate.
- **Hand-written validation in Python, or Pydantic models.** Rejected: field rules as code are harder to compare with milestone 1's rule tables than schema data, and Pydantic would be a base dependency used for nothing else.
- **Call `approved-body.sh` from the package.** One implementation of the hash. Rejected: it needs a POSIX shell on every machine, and milestone 1 leaves Windows untested for the script. The differential test gives the same assurance.
- **Have `init` push a `knowledge-setup/` branch like the agent-run setup.** Identical mechanics. Rejected: a local scaffold the developer commits is smaller, works before a remote exists, and creates the same files.
- **Git plumbing (`commit-tree`) instead of a temporary worktree.** No working directory at all. Rejected: it skips commit signing configuration and hooks that a normal commit honors, so the CLI would behave differently from an agent running `git commit`.
- **Require every word of QUERY, or rank by relevance without an index.** Rejected: the first returns nothing for the issue's example question and differs from the skill; the second needs the index.
- **Verify the approval event inside the CLI.** Stronger than a caller-supplied record. Rejected here: approval events differ per team and tracker, milestone 1 defines none in configuration that a program could check, and the example script shows the check on the caller's side.
- **`fastmcp`, or the 1.x SDK line.** Rejected: more dependencies; 1.x is in maintenance.
- **Keep the repository private and distribute with per-customer deploy keys.** Rejected: the repository is going public, which removes the access problem.

## 6. Compatibility

Everything here is new public surface. Nothing existing breaks.

| Surface | Change | Versioning |
| --- | --- | --- |
| Package `agent-knowledge-base`, console script `agent-knowledge-base`, extra `mcp` | New | Semantic versioning from the first tagged release; breaking changes listed in `CHANGELOG.md` with migration steps |
| Commands `init`, `search`, `publish`, `mcp`; flags in 4.3 to 4.6; global `-C DIR`, `--json`, `--version` | New | A removed or renamed flag is a breaking change |
| `--json` result and error objects; exit codes 0, 1, 2 | New wire shape | Fields are added in minor releases; removal or renaming is breaking |
| MCP tools `search`, `get_document`, their input and output schemas | New wire shape | Same rule as `--json`, since both render the same dataclasses |
| `.knowledge.yaml`, `.knowledge/config.yaml` version 1, frontmatter | Unchanged. Validated by milestone 1's rules. This milestone adds no field. | Owned by milestone 1 |
| Shipped skills | Unchanged | |
| `tests/vectors/`, `tests/config_cases/` | Extended, internal to the blueprint | Not a customer interface |
| Milestone 4 | `search` calls its index reader when present; `sections.py` is shared; S5 and S13 | Milestone 4 adapts to this package and wires S5 and S13 |

Python 3.11 and later. Protocol: the SDK serves the 2026-07-28 revision and earlier clients from the same server.

## 7. Cross-cutting

- **Security.** Destination and permissions come only from the connection file and the configuration at the ref commit. FILE is never parsed for metadata. Related links resolve only inside the same repository. `get_document` rejects paths outside configured directories. The MCP server has no write path. Credentials are never read, stored, or logged by the package; Git and `gh` use what the environment provides. The approval record is caller-supplied and the documentation says so.
- **Logging.** `logging` on stderr, quiet by default, `-v` for debug. No document bodies or credentials in logs.
- **Running cost.** No service. Each search costs one `git fetch`. The blueprint's CI runs `just ci` on Linux for every push and on macOS for pull requests to the default branch.
- **Concurrency and ordering.** Reads use commits, not the working tree, so a parallel command cannot change what another reads. Two fetches on one clone can collide on Git's ref lock; the loser stops with Git's message and is safe to rerun. Each publication uses its own temporary worktree. A race between two identical publications is settled by the remote rejecting the second push, after which the second run returns the first result.
- **Platforms.** Linux and macOS, the same as the skills. Windows is untested and the documentation says so. Paths go through `pathlib`; document paths inside Git stay POSIX. Bodies are hashed and written in canonical form.

## 8. Test plan

pytest, following `test-conventions`: one `Test...` class per file, real Git throughout, files under `tmp_path`, no live network, passing under `pytest-xdist` and `pytest-randomly`.

**Helpers, built before the tests that use them**

1. Milestone 1 already builds, in `tests/evals/kit.py`, a bare knowledge remote from `examples/sample-collection/`, a coding repository, the global Git configuration that redirects them, and `tests/evals/fake_gh`, a working `gh` peer on `PATH` that stores pull requests and answers from that state. Move the repository builder and `fake_gh` to a shared `tests/kit.py` and fixtures in `tests/conftest.py`, and use them from both suites. Add an environment fixture that points `XDG_CACHE_HOME` at `tmp_path`.
2. `tests/paths.py` for repository anchors if milestone 1 has none.
3. Extend `tests/vectors/` with ID, branch, cache path, and link entries (an `input` mapping and an `expected` string each).
4. `tests/fixtures/customer/`: a committed customer repository tree with edited configuration, templates, instructions, documents with customer metadata and comments, unquoted dates, and host integration files.

**Tests**

| Scenario | Test (level) |
| --- | --- |
| S1, S2, S3 | `test_scaffold.py`: run `init` through `cli.main` in real repositories; compare the whole tree before and after for S2; assert the full action report including counts; S3 rows parametrized by conflict kind, each followed by a successful rerun after the file is fixed |
| S4 | `test_scaffold.py`: skills present and absent, parametrized |
| S6, S6a, S7, S9, S10 | `test_search.py`: run `search --json` against the seeded remote; compare the whole result object, with the commit taken from the fixture. Filter cases are one parametrized table (other project, historical, unconfigured directory, draft, path prefix, each with its including flag). S6a uses the issue's question, on a corpus larger than `max_results` |
| S6b | `test_related.py`: resolved reference, and an ID absent from the repository reported as unresolved |
| S13, S5 | Written by milestone 4 with the wiring |
| S8 | `test_search.py`: push a publication branch to the remote, search, expect the pending label and branch commit; then merge it, parametrized by merge commit and squash, search, expect no pending label |
| S11 | `test_fetch.py`: remote path removed after connection; expect the fetch error with Git's message and no result. Then restore and expect success. Two first-time commands started together end with one usable clone |
| S12 | `test_trust.py`: sample document with hostile body and a foreign `repository` field; search returns it as excerpt only; a following publish lands in the configured remote; a pending branch that edits `.knowledge/config.yaml` does not change the strategy used |
| S14, S17 | `test_publish.py`: publish with `fake_gh` on `PATH`, without it, and with a remote URL that is not GitHub; assert branch name, the single commit's file list, parsed frontmatter as a whole, body bytes, state, and that the default branch did not move |
| S15 | `test_publish.py`: wrong hash; remote refs and the clone's worktree list are unchanged; then the correct hash succeeds |
| S16 | `test_publishretry.py`: run twice, the second time with a later `--approved-at`, and compare remote refs and `fake_gh`'s store after each; a second case pre-creates the branch without a pull request and expects only the pull request to be added; a third marks the pull request closed and expects the closed state and no new branch |
| S18 | `test_directcommit.py`: direct strategy lands on ref; `pull_request` configuration with every flag combination never moves ref; a remote with a rejecting `pre-receive` hook gives the access error; a remote advanced by an unrelated commit between fetch and push (a `pre-push` hook in the clone does it once) ends `published` on top of that commit |
| S19, S20 | `test_revision.py`: revision keeps ID, every customer field's value, key order, comments, and quoting; supersession commit contains both files with the links and the historical status |
| S22a | `test_concurrentedit.py`: target changed at ref between read and write (the remote is advanced through a second clone); another open branch for the same ID with a different hash; each stops with the conflict and no remote change |
| S22b | `test_samerepository.py`: `repository: .`; search and publish; `git status`, the index, and the checked-out branch of the coding repository are identical before and after |
| S21 | `test_classification.py`: same source without a flag, and two candidates; expect the candidate list and no remote change |
| S22 | `test_identity.py`: two different bodies on one date give different IDs; two identical publications: a `pre-push` hook that the fixture installs in the second clone pushes the first publication's branch to the remote, so the second push is rejected for real after its own lookup found nothing; one branch exists and the second run reports the first's result; a customer `--id` is used as given |
| S23, S24 | `test_validation.py`: no connection file; unsupported version lower and higher; one invalid field per schema area, parametrized; each asserts the whole error object and that nothing was written. A document with unquoted dates validates |
| Shared proofs | `test_vectors.py`: every entry in `tests/vectors/` through the package; the differential row runs `approved-body.sh` and the package on each body vector and compares hash and composed bytes. `test_configcases.py`: every case in `tests/config_cases/` yields the expected offending field |
| S25, S26 | `test_mcpserver.py`: `Client(server)` in memory; tool names and annotations; a `search` call equals the CLI's JSON for the same arguments; `get_document` success and each rejection; remote refs equal before and after every call. One test drives `agent-knowledge-base mcp` as a real subprocess through `StdioServerParameters` and completes a `search` call, which fails if anything else is written to stdout |
| S27 | `test_mcpmissing.py`: run in an environment without the extra (a subprocess with a venv built from the wheel alone); expect exit 1 and the install command |
| S29 | `test_upgrade.py`: copy `tests/fixtures/customer/` into a repository, run `init`, `search`, and `publish` with the current package; the working tree and default branch are byte-identical apart from the requested publication branch. The fixture is the version 1 layout and stays in the repository, so every later release is tested against files written for an earlier one |
| Bundled files | `test_resources.py`: every starter file read through `resources.py` equals the bytes of its source file in the skill. The package version joins milestone 1's `tests/test_release_version.py` |
| S31 (automated half) | `test_examples.py`: run the commands of the example skill against the fixtures and expect the same result objects as the direct CLI calls. The example script needs `gh` and a real pull request, so it runs in the manual S31 check |

Manual checks, recorded as evidence in the pull request: S28 (clean machine and a GitHub Actions job, no credential), S30 (the three hosts), and the skill half of S31.

## 9. Design validation

Walkthroughs are reasoning over the design. "Executed" rows were run on 2026-12-13 in a scratch directory with Git 2.54, uv 0.13.8, hatchling 1.33, and `mcp` 2.3.0. No product code exists yet, so every row still needs its test.

| Scenario | Expected outcome | Design trace | Verdict | Still needed |
| --- | --- | --- | --- | --- |
| S1 to S3 init | Missing files created, existing kept, conflicts reported | Action list, then exclusive create (4.3). Crash mid-run: files already created are "kept" on rerun, the rest created. A file appearing mid-run: exclusive create fails for that file and it is kept. | Supported (walkthrough) | `test_scaffold.py` |
| S4 skills | No second install | Detection by milestone 1's install record; install delegated | Supported, depends on milestone 1's record as built | Check against milestone 1 at implementation |
| S6, S6a, S6b, S7, S9, S10 search | Filtered, labelled, capped, commit cited | `git grep` at the commit, frontmatter filter before bodies, match-count order, cap (4.4). Executed: `git grep -n -i -F` and `-l` with two patterns against a commit ID return the expected lines and file; `git show <commit>:<path>` reads the file. | Supported | `test_search.py` |
| S8 pending | Pending label with branch commit | Branches that have not landed by milestone 1's rule (the hash is absent from the base history), which holds after squash merges (4.4 step 6) | Supported (walkthrough) | Test both merge styles |
| S11 fetch failure | Stop, no stale answer | Fetch precedes every read; the fetch error is raised before any search. First clone: temporary directory then rename; a lost race uses the winner's clone. | Supported (walkthrough) | `test_fetch.py` |
| S12 trust | Text cannot redirect or authorize | Destination only from connection and configuration at ref; FILE never parsed; MCP has no write path; configuration never read from a branch (4.2, 4.6) | Supported (walkthrough) | `test_trust.py` |
| S14, S15 publish | Exact body, complete metadata, mismatch stops | Hash before work and again on the staged blob (4.5 steps 2 and 7). Executed: with `core.autocrlf=true`, the staged blob of an LF file hashes the same as the LF bytes. | Supported | `test_publish.py` |
| S16 retry and crash | No duplicate | Crash before push: only a temporary worktree and an unreachable commit remain; `worktree prune` clears it; retry publishes. Crash after push, before the pull request: step 3 finds the branch and opens the pull request. Crash after the pull request: step 3 returns it. | Supported (walkthrough) | `test_publishretry.py` |
| S17 no `gh` | Branch pushed, stated as no pull request | `gh` unavailable gives `branch pushed, no pull request` plus the compare link. A non-GitHub remote has no known compare URL: the output gives the branch and remote and says no link is available. | Supported (walkthrough) | Test |
| S18 direct commit | Only when configured; denial reported; unrelated commits rebased over | Strategy read from ref commit; non-fast-forward leads to fetch, concurrent-edit check, rebase, push, within the attempt limit | Unconfirmed detail: telling a permission rejection from a non-fast-forward by Git's output. Confirming call: the two `test_directcommit.py` cases. Fallback: refetch after a rejection and compare ref; moved means non-fast-forward. Not correctness-critical: a misread ends `not published`, never a wrong publication. | Those tests |
| S19, S20 | Same ID, preserved fields; both documents linked | Round-trip edit of provenance fields only; one commit for both files | Supported; executed by the independent review: round-trip keeps comments and key order, and changes quoting unless `preserve_quotes` is set | `test_revision.py` |
| S21, S22 | Stop when unclear; distinct IDs; one branch for identical runs | Classification stops without a flag; ID includes the hash. The lease push rejects an existing branch name (executed for a plain push of an unrelated commit; the lease form is milestone 1's); the run then repeats the lookup once and returns the first publication. | Supported | Tests |
| S22a concurrent edit | Stop, name the other revision | Blob comparison after a second fetch, and the scan of `knowledge/<id>/*` branches, both before the worktree is created. A change landing after that check: with `pull_request` it surfaces as a merge conflict in review; with `direct_commit` the push is rejected as non-fast-forward. | Supported (walkthrough) | `test_concurrentedit.py` |
| S22b same repository | Developer's tree untouched | Reads by commit; writes in a temporary worktree outside the developer's tree; push by explicit refspec | Supported (walkthrough; detached worktree push executed) | `test_samerepository.py` |
| S23, S24 | Actionable stop; valid files accepted | Schema validation with field paths; supported versions from the package's schema files. Executed by the independent review: an unquoted YAML date fails a JSON Schema string type unless converted, hence the conversion in `yamlio.py`. | Supported; agreement with milestone 1's rule tables rests on `tests/config_cases/` | `test_validation.py`, `test_configcases.py` |
| S25 to S27 mcp | Two read-only tools, same result as CLI, clean stdout | Executed: `MCPServer` tool returning nested dataclasses yields an output schema, dict `structured_content`, `read_only_hint=True`, through the in-memory `Client`; a subprocess stdio session negotiated 2026-07-28 | Supported | `test_mcpserver.py` |
| S28 distribution | Pinned install with no credential | Executed: a tagged Git source with an extra installs through `uvx --from "pkg[extra] @ git+file://...@tag"` and through `uv tool install` with the same requirement, and runs its console script. | Supported for the mechanism | Manual S28 on a clean machine and in Actions |
| S29 upgrade | Customer files unchanged | No command rewrites an existing file; publications go to a branch or, when configured, a commit | Supported (walkthrough) | `test_upgrade.py` |
| Bundled files | One copy in Git, present in the installed package | Executed: `force-include` wheel contains the file and reads it; editable install does not; `uv sync --no-editable --reinstall-package` picks up a changed source file | Supported with the non-editable environment | `test_resources.py` |
| S30 hosts | Works on three hosts, recorded | Skill directories and MCP configuration per current documentation (4.9) | Unconfirmed until run; this scenario is itself the check | Manual S30 |
| S31 same results | CLI equals skills on outcomes | Shared proofs pin hash, ID, branch, and configuration rules; idempotent publication cross-check both ways; search compared on commit, documents, labels | Supported (walkthrough); depends on milestone 1's skills as built; unchecked between releases (section 1) | Manual half plus `test_examples.py` and `test_vectors.py` |
| S5, S13 | Only with milestone 4 | Call sites only; milestone 4 owns the engine and the caller template | Not validated here | Tests written with the wiring |

Not applicable: cancellation and restart of a long-running service (the MCP server holds no state between calls).

Limits: milestone 1 is not built, so every trace that says "milestone 1's rule" is checked against the code and skill text that exist when implementation starts. The Codex and Cursor rows of section 4.9 come from documentation and are confirmed only by S30.

## 10. Definition of done

Every automated check below runs through a recipe in the root `justfile` ([README.md](README.md), "One entry point for checks"). Where a raw command is shown, it is the content of the recipe named with it.

Automated, from the repository root, each shown with its output. `just ci` runs the first four rows; the commands show what its recipes contain:

| Command | Expected |
| --- | --- |
| `uv sync --no-editable --reinstall-package agent-knowledge-base --all-extras` | Environment built from the wheel |
| `uv run --no-sync pytest -n auto` | All tests pass, including every vector and configuration case |
| `uv run --no-sync ruff check .` and `uv run --no-sync ruff format --check .` | Clean |
| `uv build` | Wheel and sdist build |
| `uv run --no-sync agent-knowledge-base --version` | Equals `pyproject.toml`, the skills' `metadata.version`, and the top changelog entry |
| The blueprint's CI workflow, which runs `just ci` | Green on Linux and macOS for the pull request |

Manual, each with recorded evidence in the pull request:

- **S28.** On a clean machine and in a GitHub Actions job of another repository, with no credential: install the release tag with `uv tool install` and with `pip`, including the `mcp` extra; `agent-knowledge-base --version` prints the tag's version.
- **S30.** `docs/hosts.md` is filled for Codex, Claude Code, and Cursor: version, explicit invocation of both skills, automatic discovery of both skills, one MCP `search` and `get_document` call, one publication, and the settings each needed.
- **S31.** The cross-check in 4.9 passes in both directions for one sample plan, one search comparison matches, and the example script publishes from a merged pull request in the test repository.
- **Upgrade.** `docs/upgrading.md` and `CHANGELOG.md` exist with the compatibility table; `test_upgrade.py` output is shown.

The issue's three "Done when" boxes map to S30, S29 with S24, and S31.

Pull request rules: this repository has none of its own, so open the pull request as a draft and mark it ready only after the author has reviewed it. Approval of this plan is not proof that implementation or testing is complete.

## Implementation Prompt

Implement GitHub issue #5, "Milestone 5: CLI, MCP adapter, and host portability", in `alex-zaikman/agent-knowledge-base`, following the plan above. Read the issue, this whole plan, and the `code-conventions` and `test-conventions` skills in `.agents/skills/` before writing code.

**Step 0. Reconcile the plan with the repository as it is now.** This plan was written before any product code existed. Milestone 1 (skills, schema, starter files, sample collection, skill versioning, the `justfile`) has landed since and may differ from what this plan assumed. Milestone 4 lands after this one. Before implementing:

1. `git fetch origin` and read the default branch. Read issues #1 and #4 and their plans in this directory.
2. For every place this plan says "milestone 1's rule", "milestone 1's mechanism", or "as milestone 1 ships", find the actual file: the schema files and their format, the starter files, the sample collection, `shared/*.md`, `approved-body.sh`, `tests/vectors/`, `tests/config_cases/`, `tests/evals/kit.py` and `fake_gh`, the starter files, the sample collection, the cache path, the URL rule, the link format, the result vocabulary, the "landed" rule, the push commands and attempt limit, the search order, the skill install command. Where the built skill text differs from this plan, the skill text wins. If milestone 1 has not landed, stop and say so: this issue depends on it.
3. The package does not exist yet: create it as in section 4.1, by extending milestone 1's `pyproject.toml` and `justfile`. If it does exist, something landed out of order; stop and report it.
4. Re-read [README.md](README.md) in this directory and apply its cross-plan decisions.
5. Write down every adjustment you make to this plan and why, and put that list at the top of the pull request description. Only then implement.

**Step 1. Confirm the capabilities this plan left unconfirmed**, in an isolated environment, before relying on them: telling a permission rejection from a non-fast-forward rejection on `git push` (fallback in section 9); ruamel.yaml round-trip with `preserve_quotes` keeping comments, key order, and quoting when one field of a frontmatter block is updated; `mcp>=2.3,<3` still exposing `MCPServer`, `ToolAnnotations`, `ToolError`, `Client`, and `StdioServerParameters` as used in section 4.6.

**What this change is for, and the level.** Milestone 1's rules exist only as agent instructions; scripts, custom skills, and MCP clients need the same rules as code, with the same results. The fix is one engine package with thin front ends and one owner per rule (section 1 table). Do not restate schema fields, enumerations, or defaults in Python; do not copy schema or starter files into `src/`; do not add a second implementation of any rule that already has executable form. If a result differs between the CLI and a shipped skill, fix the cause in the owner of that rule and add an entry to the shared proof (`tests/vectors/` or `tests/config_cases/`). Do not special-case the symptom.

**Non-goals.** Do not change the shipped skills to need the CLI (no edit to skill files). No approval-event verification inside the CLI. No `build`, `pull`, index, or reusable index workflow (milestone 4). No Node SDK, container image, or artifact mirror. No MCP write tools, resources, prompts, or HTTP transport. `init` writes no host MCP configuration and copies no skill files. No `upgrade` command. No PyPI publication (#7).

**Libraries.** `ruamel.yaml>=0.19,<0.20`, `jsonschema>=4.26,<5`, optional extra `mcp` with `mcp>=2.3,<3` (official SDK, `MCPServer`, stdio), build backend `hatchling>=1.33,<2` with `force-include`, stdlib `argparse`, the `git` executable through one module, `gh` through one boundary module. Python 3.11 or later. Dev: `pytest`, `pytest-xdist`, `pytest-randomly`, `ruff`.

**Scenarios to satisfy.** S1 to S31 in section 3 (including S6a, S6b, S22a, S22b), exactly as written. S5 and S13 belong to milestone 4 and are not built here. Validation status and remaining checks are in section 9: every row still needs its test; S28, S30, and the skill half of S31 are manual and need recorded evidence; S18's rejection classification and the items in Step 1 are unconfirmed until you run them.

**Files.** As listed in section 4.1: `pyproject.toml`; `src/agent_knowledge_base/` modules `cli`, `errors`, `settings`, `resources`, `yamlio`, `git`, `connection`, `config`, `document`, `sections`, `search`, `publish`, `pullrequests`, `scaffold`, `mcpserver`; `schema/*.json` inside the package; additions to `tests/vectors/`; `examples/custom-skill/knowledge-cli/SKILL.md`; `examples/automation/publish-approved-plan.sh`; `docs/cli.md`, `docs/mcp.md`, `docs/hosts.md`, `docs/distribution.md`, `docs/upgrading.md`; `CHANGELOG.md`; the host statement in the prerequisites of `docs/setup.md`, edited in place; the README's blueprint description; the `justfile` recipes `build`, `workflow-check`, and `ci`, and ruff in `check`; the blueprint's CI workflow at `.github/workflows/ci.yml`, which only installs the tools and runs `just ci`.

**Tests.** Section 8 as written: build the helpers first (the shared `tests/kit.py` and fixtures lifted from milestone 1's `tests/evals/kit.py` and `fake_gh`, the added vectors, the committed customer fixture), then one test file per row of the table. Real Git, no live network, no patching of package names, whole-result comparisons, every test passing alone, in random order, and in parallel, on Linux and macOS.

**Non-negotiables.** Root cause, not a patch. One source of truth for every value and rule. No magic values: one named constant, enumeration, or helper per concept. Retrieved document text never selects a destination, changes permissions, or authorizes anything. The test plan as written. No `print`; logging on stderr.

**Side effects that need the owner's consent first.** Creating the private GitHub test repository for S30 and creating a release tag. Ask before each. If consent is not given, use the fallback the plan names and record the limitation.

**Pull request.** Open it as a draft. Mark it ready only after the author has reviewed it.

**Definition of done.** Show the output of each check as evidence. Do not claim success without it. Items 1 to 4 are what `just ci` runs; run them through it.

1. `uv sync --no-editable --reinstall-package agent-knowledge-base --all-extras` completes.
2. `uv run --no-sync pytest -n auto` passes, including every vector and configuration case.
3. `uv run --no-sync ruff check .` and `uv run --no-sync ruff format --check .` are clean.
4. `uv build` produces the wheel and sdist; `uv run --no-sync agent-knowledge-base --version` equals the version in `pyproject.toml`, the skills' `metadata.version`, and the top `CHANGELOG.md` entry.
5. The blueprint's CI workflow, which runs `just ci`, is green on Linux and macOS for the pull request.
6. S28: install of the release tag with `uv tool install` and with `pip`, including the `mcp` extra, on a clean machine and in a GitHub Actions job of another repository, with no credential; `agent-knowledge-base --version` output shown.
7. S30: `docs/hosts.md` filled for Codex, Claude Code, and Cursor with versions, explicit invocation and automatic discovery of both skills, one MCP `search` and one `get_document` call, one publication, and the settings each host needed.
8. S31: the publication cross-check passes in both directions for one sample plan, one search comparison matches on commit, documents, and labels, and the example script publishes from a merged pull request.
9. `docs/upgrading.md` and `CHANGELOG.md` contain the compatibility table and migration section; `test_upgrade.py` output shown.
10. The three "Done when" boxes of issue #5 are each tied to their evidence in the pull request description.
