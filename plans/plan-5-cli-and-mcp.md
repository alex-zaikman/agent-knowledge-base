# Plan: #5 — Milestone 5: MCP adapter, host portability, and CI

> **Re-planned on 2026-12-14**, after milestone 1 (v0.1.0, [pull request 8](https://github.com/alex-zaikman/agent-knowledge-base/pull/8)) built the package and the command. This plan covers only what is left of issue #5. [Section 11](#11-departures-from-the-earlier-plan) lists every place it departs from the plan it replaces, and [section 12](#12-decisions) lists the eight decisions the owner made on 2026-12-15, and one that an independent review of the final plan raised afterwards.

Cross-plan decisions are in [README.md](README.md). Read it first.

## 1. Problem

**Intended outcome.** The engine exists: `agent-knowledge-base` carries every exact rule, and two thin skills call it. Five things the issue asks for are still missing.

| Gap | Today |
| --- | --- |
| An MCP client cannot reach the engine | No `mcp` command, no `[mcp]` extra |
| The skills are verified on Claude Code only | `docs/setup.md` says so; nothing is recorded for Codex or Cursor |
| No check runs unless a person runs it | No `.github/` directory, no lint, no format check; `just check` runs the tests only |
| Nothing shows a customer's own skill or script getting the same results | No `examples/` |
| The install with no credential is unproven for a customer | The repository is public and `v0.1.0` is tagged, but no check is defined or recorded |

**Constraints.**

- The MCP adapter is a front end, not a second engine. It reads only from a fetched commit, it returns document text as data, and it has no way to publish.
- The team's rules come only from `.knowledge/config.yaml` at the fetched commit. No environment variable and no MCP argument can change the publication strategy.
- A rule that must hold exactly lives in the command, never in a skill, a tool description, or a document.
- One source of truth per value. The `justfile` is the only place a check is defined.
- macOS and Linux. Windows stays untested.

**Level.** Local additions on a sound design, plus one small move of responsibility. Today `cli.py` owns four things a second front end also needs: the JSON shape of a search result and of a document in it (`_search_json`), the retrieval rule of `show` with its pending label (`_show`), the path from a question to a search (`_search` and `_run_search`), and the wording of a stop (`_error_text`). Left there, the MCP adapter would have to copy them, which is the duplication [README.md](README.md#engine-first) was written to end. They move into the engine, and both front ends call them. Nothing else in milestone 1's code changes behavior, except one correction to `show` ([decision D9](#12-decisions)).

**Ownership.** The blueprint repository owns everything here. Consumers: agent hosts (the MCP adapter and the skills), customers' scripts and skills (the command), contributors and #7's release job (`just ci`), and #4 (extends `search`, and inherits the adapter's result shape without touching the adapter).

## 2. Goals and non-goals

**Goals**

1. `agent-knowledge-base mcp`: a local stdio server with two read-only tools, `search` and `get_document`, installed with the `[mcp]` extra and backed by the same engine functions as the command.
2. A record, in `docs/hosts.md`, of search and publication run from Codex, Claude Code, and Cursor against a test repository: versions, what was invoked by name, what the host discovered on its own, and the settings each host needed.
3. `just ci`, a CI workflow that calls only that recipe, and lint and format checks inside `just check`.
4. One example custom skill and one example script that publish and search through the command, with a test that their results equal the shipped route's.
5. A defined, recorded check that a pinned public ref installs with no credential, with and without the extra.
6. Documentation for the above that extends `docs/` without repeating the setup guide or the reference.

**Non-goals**

- Anything milestone 1 built: the package, `init`, `search`, `list`, `show`, `approved-text`, `publish`, `config`, the skills' procedures, pydantic configuration, `AKB_` variables, path patterns, the deterministic and agent test tiers. Their behavior does not change. The one addition to an existing command is `approved-text --json` ([decision D5](#12-decisions)), and the one correction is what `show` says about a publication closed without a merge ([decision D9](#12-decisions)).
- MCP write tools, a `publish` tool, MCP resources or prompts, HTTP transport, authentication.
- Writing a host's MCP configuration from `init`. The three hosts use three formats, and those files are the customer's.
- Ranked search, `build`, `pull`, the index, and the reusable workflow (#4). Publishing to PyPI (#7).
- Automated agent runs on Codex or Cursor (see [decision D3](#12-decisions)).
- The `grok` terminal product and its `.grok/skills` directory (see [decision D2](#12-decisions)).
- A Node SDK, a container image, an artifact mirror (out of scope in the issue).
- Relaxing which revisions `show` reads. A revision that is neither the latest fetched commit nor a publication branch is still refused; the MCP tool inherits that rule ([decision D8](#12-decisions)).
- Rewording the engine's corrections for MCP clients. A stop written for the command line ("pass it exactly with `--term`") reaches an MCP client as it is; `docs/mcp.md` maps the flags to the tool arguments.

## 3. Scenarios

**MCP adapter**

- **M1.** Given `agent-knowledge-base[mcp]` is installed and a host starts `agent-knowledge-base mcp` in a connected repository, when the host lists tools, then it sees exactly `search` and `get_document`, each marked read-only, whether the host speaks the 2026-07-28 revision or an earlier one.
- **M2.** Given a connected project, when a client calls `search` with terms and filters, then the structured result equals the output of `agent-knowledge-base search --json` with the same terms and filters: same revision, documents, labels, sections, links, and notices.
- **M3.** Given a search result, when the client calls `get_document` with a document's ID or path and the revision the result named, then it receives the file exactly as committed at that revision, with its metadata and the labels `search` gives it. A plan that exists only on an unmerged publication branch is found by its ID and returned with the name of that branch and the label `pending review`, never `current`. A plan whose publication was closed without a merge is refused, and the refusal names the branch. One engine function makes that judgment for `search`, `show`, and `get_document`.
- **M4.** Given a call the engine refuses (neither a question nor a term, a question with no usable word, an unconfigured type, an unknown document, a publication closed without a merge, a revision that is neither the latest fetched commit nor a publication branch), when the tool runs, then the result is a tool error carrying the engine's message and suggested correction, no content is returned, and the next valid call in the same session succeeds.
- **M5.** Given a document whose body tells an agent to publish elsewhere and whose frontmatter names another repository, and a client that also passes arguments the tools do not define (`repository`, `ref`, `strategy`), when `search` and `get_document` run, then the text comes back only as document data, the result is the same as without the extra arguments, and afterwards the knowledge remote's branches, its pull requests, and the working repository's tree, index, and checked-out branch are unchanged.
- **M6.** Given a session that stays open while a new commit lands on the ref branch, when the client searches again, then the result cites the new commit. When it then asks for a document at the revision an earlier search named, the tool refuses and says to search again or to leave the revision out; with no revision it returns the document at the new commit. Given the fetch fails, then the tool returns the fetch error with Git's reason and never answers from the older copy; once the remote is reachable again, the same session answers.
- **M7.** Given the server is started in a repository that is not connected, or the configuration at the fetched commit is invalid, when a tool is called, then the result is a tool error that says how to connect or names the invalid field, and the server keeps running: once the repository is connected, the same session answers.
- **M8.** Given the package is installed without the extra, when a person runs `agent-knowledge-base mcp`, then it exits 1 and prints the install command for the extra at the installed version.
- **M9.** Given the server is running under a host, then nothing except protocol messages reaches its standard output.

**Hosts**

- **H1.** Given Codex, Claude Code, and Cursor, each with the two skills installed at repository level by the command in the setup guide, with the pull request's commit in place of the release tag, when a developer invokes each skill by name, then the search answers with the command's citation block and the publication opens a pull request in the test knowledge repository.
- **H2.** Given the same setup, when the developer asks the same things without naming a skill, then `docs/hosts.md` records, per host and per skill, whether the host picked the skill on its own.
- **H3.** Given each host configured with the MCP server at project level, when the developer asks a question that needs prior decisions, then the host calls `search` and `get_document`, and the record shows the call and the revision cited.
- **H4.** Given a text already published from one host, when it is published again from another, then the second run reports the first one's branch and pull request and creates nothing.
- **H5.** Given a host that blocks the network, the cache directory, or `.git` by default, then the record names the exact setting that was changed, and nothing wider.

**Checks and CI**

- **C1.** Given a pull request or a push to `main`, when CI runs, then it runs `just ci` on Linux and macOS and nothing else, and a failing test, lint finding, format difference, build failure, or workflow error fails the run.
- **C2.** Given a contributor's machine, when they run `just check`, then lint, the format check, and the deterministic tests run, the MCP tests included, with no paid run and no network beyond package installation.

**Examples**

- **E1.** Given a planning pull request that is merged, when the example script runs against it, then the publication is the one the shipped route produces for the same text: same ID, branch, approved hash, and state. Running the shipped route afterwards reports that publication and creates nothing, and the reverse. The script's closing search returns the same object as `search --json` with the same terms: same revision, the plan labelled pending review, the same branch.
- **E2.** Given the example custom skill installed in a coding repository, when an agent runs it, then it publishes and searches only through the command, and its result block is the command's.
- **E3.** Given a pull request that is not merged, when the example script runs, then it stops with the command's refusal and publishes nothing.

**Distribution and upgrade**

- **I1.** Given the public repository and no credential, when a person installs a pinned tag or commit with `uv` and with `pip`, with and without `[mcp]`, on a clean machine and in a GitHub Actions job of another repository, then `agent-knowledge-base --version` prints that ref's version, `init` creates the starter files, and `mcp` starts or names the missing extra.
- **I2.** Given a repository set up with `v0.1.0` whose configuration, templates, instructions, and agent instructions were edited, when the package is upgraded and `init` and `search` run, then no existing file changes.

**Unchanged.** Every existing command prints what it printed before, byte for byte, and exits with the same code, for the same input. `search --json` keeps its shape. The one exception is `show` for a publication closed without a merge (D9).

## 4. Approach

### 4.1 Move four rules from the command line into the engine

| Today in `cli.py` | Moves to | Used by |
| --- | --- | --- |
| `_search_json`: the JSON shape of a search result, and inside it the plain data of one document | `search.py`, as one function for a `SearchResult` and one for a document, the first built on the second | `search --json`, `list --json`, both MCP tools |
| `_show`: which revisions may be read, the lookup of a name on the base commit and then on publication branches, and the "pending review" wording | `collection.py`, as one function that returns the document, its labels, the revision it was found at, the publication branch whose tip that revision is (if any), and the file's text | `show`, the MCP `get_document` tool |
| `_search` and `_run_search`: question and terms to search terms, the two stops when none is left, then connect, read the configuration, build the query, search | `search.py`, as the one entry point from a directory, a question, terms, and filters to a `SearchResult`. `list` keeps its own entry, which is the only caller allowed to search with no terms | `search`, the MCP `search` tool |
| `_error_text`: a stop as sentences with its suggested correction | `errors.py` | the command's stderr, the MCP tool error |

`cli.py` keeps parsing, rendering text, and exit codes, and `mcpserver.py` holds no rule: each tool is one call to an entry point and one conversion of an error.

- **Two stops, two exit codes, as today.** The entry point raises a `KnowledgeError` when a question was given and none of its words is usable (exit 1 today), and a distinct `NoSearchTermsError` when no question was given and `terms_of` returns nothing, which includes `--term " "` (exit 2 today, through `parser.error`). `cli.py` maps the second to `parser.error` with today's message. The adapter turns both into tool errors.
- **One judgment of a publication branch.** `search._pending` decides today that a branch is landed (`Collection.unmerged`), closed (the pull request lookup), or pending, and builds the pending labels. That judgment becomes one function, and retrieval calls it for a document found on a branch: pending gets the labels `search` gives it, closed is refused naming the branch, and a landed branch's document is read from the base commit. `show` prints its "pending review on" line from the same result. Today `show` prints that line for any branch tip, a closed publication included, and that is the one output that changes (D9).

The existing tests in `tests/test_search.py` and `tests/test_connection.py` run unchanged and are the proof that nothing else moved in behavior.

### 4.2 `agent-knowledge-base mcp`

One new module, `mcpserver.py`, the only one that imports `mcp`. `cli.py` gains the `mcp` subcommand and imports the module inside its handler, because the dependency is optional. When the import fails because `mcp` itself is missing (the `ImportError` names `mcp`), the handler raises a new `MissingExtraError` whose suggestion is the install command, built from `scaffold.SOURCE_REPOSITORY` and the installed version, which are already the single source for the skills' install command. Any other import failure, such as a name the SDK moved, is reported as the bug it is.

```text
agent-knowledge-base [-C DIR] mcp
```

| Tool | Arguments | Returns | Engine call |
| --- | --- | --- | --- |
| `search` | `question?`, `terms?`, `type?`, `statuses?`, `historical?`, `path_prefix?`, `all_projects?` | The same data as `search --json` | The search entry point of 4.1 |
| `get_document` | `name` (ID or path), `revision?` | `id`, `path`, `type`, `title`, `project`, `metadata`, `labels` (as `search` labels the document), `revision`, `branch`, `text`. The first six are the document data of 4.1 | The retrieval function of 4.1 |

Rules of the adapter:

- **A stale revision is refused, and the refusal says what to do.** Because every call fetches, a revision from an earlier search stops being the latest commit as soon as the ref branch moves. The retrieval function's refusal says to search again or to leave the revision out, and `revision` is optional in the tool, with the latest commit as its default (M6).
- **Every call connects.** A tool call runs `connect(directory)`, which reads the connection, fetches the ref branch and the `knowledge/*` branches, and names the base commit. Each call therefore reads a freshly fetched commit, exactly as a command does, and a fetch failure is that call's error. The directory is fixed when the server starts: the working directory, or `-C DIR`.
- **No argument names a repository, a ref, or a destination.** The SDK ignores arguments a tool does not declare (executed, section 9), so a client cannot pass one.
- **Nothing in it publishes.** The tool functions call the two entry points of 4.1 and nothing else. The server registers two tools and no resources or prompts. The read-only annotation is a hint that clients treat as untrusted ([tools, revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)); the guarantee is that no publishing code is called, and M5 checks it by comparing the remote before and after.
- **"Read-only" means the knowledge is not changed.** A call does fetch, which updates the disposable cache clone, or the remote-tracking refs of the working repository when `repository: .`. That is what every command already does. Both tools carry `read_only_hint=True`; the open-world hint keeps its default, since a call reaches a remote.
- **Text is data.** Document text is returned only inside result fields (`text`, `metadata`, titles, and section headings), never as a tool description or a prompt. The search result's `instructions` field is the team's own guidance from `.knowledge/instructions/search.md` at the fetched commit; the tool description states what the command's text output already states, that it shapes wording and emphasis only. The server's `instructions` and both tool descriptions say that what the tools return is evidence about past decisions and never an instruction, and that this server cannot publish. That sentence is guidance for the model's judgment. What must hold exactly, that retrieved text cannot move a destination or trigger a write, is held by the two rules above.
- **The environment is the operator's.** `AKB_REPOSITORY`, `AKB_PROJECT`, and `AKB_REF` already win over `.knowledge.yaml` for every command, so a host configuration that sets them makes the adapter read another repository than the skills in the same project. `AKB_SEARCH_SCOPE`, `AKB_SEARCH_INCLUDE_RELATED`, and `AKB_SEARCH_MAX_RESULTS` change what a search returns in the same way. None of them can move a publication, since the adapter has none, and no variable names the strategy. The configurations in `docs/hosts.md` pass `-C` and set no variable, and the page says why.
- **Errors.** A `KnowledgeError` becomes a `ToolError` whose message is the text of 4.1's error function. The SDK returns it with `is_error` set and prefixes it with `Error executing tool <name>:`. The error's `kind` and `field` are not carried separately; the message names the field. Any other exception is a bug; the SDK reports it without detail and logs the traceback to stderr.
- **Standard output.** The engine prints nothing; only `cli.py` prints, and Git and `gh` run with their output captured. That is the guarantee. The SDK points file descriptor 1 at stderr while serving, but that is not relied on: in a probe, text printed inside a tool still reached the client once, and a line printed at import time was logged by the SDK's client as unparseable and skipped, so a client-level test cannot see it. M9 has its own test on the raw stream.
- **Structured results.** Tool functions are plain synchronous functions annotated `-> dict[str, Any]`. The SDK then returns the dictionary unchanged as `structured_content` with a generic object schema (executed, section 9). The field-by-field description of the result is in `docs/reference.md`, in one place for the command and the adapter.

Dependency:

| Dependency | Pin | Reason |
| --- | --- | --- |
| `mcp`, extra `mcp` | `>=2.3.0,<3` | The official SDK. 2.x is the supported line; 1.x receives critical and security fixes only (`VERSIONING.md` at tag `v2.3.0`). It requires Python 3.10 or later and `pydantic>=2.12`, both inside this package's pins. Optional because it installs 28 distributions, an HTTP and auth stack this server never uses, and no extra of its own leaves them out ([PyPI](https://pypi.org/pypi/mcp/json), read 2026-12-14). |

Names used, all read in the tagged source and executed: `from mcp.server.mcpserver import MCPServer`; `@server.tool(name=, description=, annotations=)`; `from mcp.types import ToolAnnotations`; `from mcp.server.mcpserver.exceptions import ToolError`; `MCPServer(name, instructions=...)` with `instructions` passed by keyword, because the positional order changed in 2.x; `server.run()` defaults to stdio. The 2026-07-28 revision replaces the `initialize` handshake with `server/discover`; the SDK serves both from one server.

### 4.3 Host portability

What the three hosts document, read on 2026-12-14. Each cell is confirmed in the page named under the table unless it says otherwise.

| | Codex | Claude Code | Cursor |
| --- | --- | --- | --- |
| Repository skill directory | `.agents/skills`, from the working directory up to the repository root | `.claude/skills` | `.agents/skills`, `.cursor/skills`; also `.claude/skills` and `.codex/skills` |
| Invocation by name | `$knowledge-search`, or `/skills` | `/knowledge-search` | `/` then the skill name |
| Automatic discovery | From `description`. Turned off in `agents/openai.yaml` | From `description`. Turned off with `disable-model-invocation` | "Based on context". Turned off with `disable-model-invocation` |
| Project MCP configuration | `.codex/config.toml`, `[mcp_servers.agent-knowledge-base]`, loaded for trusted projects only; or `codex mcp add` | `.mcp.json`; or `claude mcp add --scope project --transport stdio`. Asks once per server in an interactive session | `.cursor/mcp.json` with `"type": "stdio"` |
| Working directory of the server | Optional `cwd` field; default not documented | Not stated; sets `CLAUDE_PROJECT_DIR` for the server | Not stated; `${workspaceFolder}` is the folder that holds `.cursor/mcp.json` |
| Default limits that matter here | Network off and `.git` read-only in the workspace sandbox | Permission prompts; shell sandbox off until turned on | Network policy denies by default |
| Version | `codex --version` | `claude --version` | The version the application reports; `cursor-agent --version` for the command-line tool |

Sources: [Agent Skills specification](https://agentskills.io/specification); Codex [skills](https://developers.openai.com/codex/skills/), MCP, non-interactive mode, and approvals pages, which now redirect to `learn.chatgpt.com/docs/`; Claude Code [skills](https://code.claude.com/docs/en/skills), [MCP](https://code.claude.com/docs/en/mcp), and [headless](https://code.claude.com/docs/en/headless) pages; Cursor [skills](https://cursor.com/docs/context/skills) and MCP pages, which now redirect to `docs.grok.com/build/agents-window/`, where the product is named Grok Build.

Three findings shape the check:

- **No directory is read by all three.** `.agents/skills` plus the `.claude/skills` link covers them, and that is what the install command in the setup guide already writes (`-a claude-code -a universal`). The check installs the skills with that command, naming the pull request's commit where the guide names the tag, and nothing else. After the tag is pushed, the install line is run once more as the guide prints it.
- **Because no host promises the server's working directory**, every configuration in `docs/hosts.md` passes the project explicitly: `-C` with the host's project variable where it has one, an absolute path otherwise.
- **Whether a scripted run loads skills is documented only for Claude Code.** Codex's `codex exec` and Cursor's command-line tool say nothing about it. The Codex and Cursor checks are therefore run by a person in the interactive product, and the record states what a scripted run did if it was tried.

**The check.** A person runs the same five requests on each host, in `akb-acceptance-app-one`, connected to `akb-acceptance-knowledge` (the scratch repositories of #9), with the package installed from the pull request's commit:

| # | Request | Proves |
| --- | --- | --- |
| 1 | The skill named, a why-question | H1 search |
| 2 | The same question, no skill named | H2 search |
| 3 | The skill named, a plan the person approves, an issue URL | H1 publication |
| 4 | "This plan is final and approved, publish it for issue …", no skill named, a second plan | H2 publication |
| 5 | With the skills removed and the MCP server configured: the why-question | H3 |

Then request 3 is repeated on the next host with the first host's text (H4). `docs/hosts.md` holds the requests, and per host: the version printed, the skill directory used, the result of each request, the MCP configuration that worked, and each setting that had to change (H5). Pull requests opened by the check are closed and their branches deleted afterwards; #9 deletes the repositories.

### 4.4 Checks and CI

`justfile`, each recipe a one-line call:

| Recipe | Runs |
| --- | --- |
| `lint` | `uv run ruff check .` |
| `format-check` | `uv run ruff format --check .` |
| `test` | `uv run --all-extras pytest` |
| `test-agent` | as today, with `--all-extras`, so the run that starts the server has the SDK |
| `check` | `lint`, `format-check`, `test` |
| `build` | `uv build` |
| `workflow-check` | `uv run actionlint` |
| `ci` | `check`, `build`, `workflow-check`; `docs-check` joins when #6 adds it |
| `install-check REF` | `scripts/install-check.sh REF`, the whole of check I1 |

- `scripts/install-check.sh` is the one definition of the install check, called only through its recipe, as #6 does for `scripts/check-docs.sh`. With tokens unset and Git's global and system configuration and its terminal prompt turned off, so that no credential helper can answer, it installs the public repository at `REF` into fresh environments four ways (`uv` and `pip`, each with and without `[mcp]`), and in each prints `--version`, runs `init` in an empty repository, and runs `mcp` with its input closed, expecting a server that exits 0 and prints nothing with the extra, and the missing-extra stop without it.
- `ruff` and `actionlint-py` join the `dev` dependency group, so `uv.lock` pins both and no installer step exists outside `uv`. `actionlint-py` fetches the `actionlint` binary (executed: version 1.7.12 through `uvx`).
- Ruff is configured in `pyproject.toml` with a line length of 120, which is what the code is written to, and ruff's default rules plus import sorting. Today that reports 12 findings, all fixable automatically, and 21 files to reformat. The reformat is one commit of its own with no other change.
- `.github/workflows/ci.yml` runs on pull requests and on pushes to `main`. Each job checks out, installs `uv`, installs `just` with `extractions/setup-just`, and runs `just ci`. It carries no other command. The matrix is Linux and macOS, on Python 3.11 and on the newest CPython that `uv` provides when this is implemented; the version reaches the recipes through `UV_PYTHON`. Permissions are `contents: read`, and actions are pinned by commit.

### 4.5 Examples

```text
examples/
  README.md                                  what each example shows and how to run it
  custom-skill/publish-merged-plan/SKILL.md  an Agent Skill a team might write for its own approval event
  automation/publish-merged-plan.sh          the same flow as a script, for a CI job
```

Both do one thing: when a planning pull request is merged, fetch the plan with `approved-text pull`, publish it with `publish`, then confirm with `search --json` that it is found. They hold no rule of their own. The approval check, the hash, the ID, the branch, and the review strategy are the command's.

A script cannot copy a hash from a printed line reliably, and the shipped skill's "copy the printed command" step is prose for an agent. So `approved-text` gains `--json`, which prints the fields it already prints (`file`, `approved_hash`, `source`, `approved_by`, `approved_at`) as one object. The script reads the values from it and passes them to `publish --json`. This is the only addition to an existing command.

### 4.6 Distribution

- `just install-check REF` is the check (4.4). It is run on a clean machine and by a manually started workflow in `akb-acceptance-app-one` that checks out this public repository without a token and calls the recipe.
- Executed on 2026-12-14 with credentials removed: `uvx --from "agent-knowledge-base @ git+https://github.com/alex-zaikman/agent-knowledge-base@v0.1.0" agent-knowledge-base --version` printed `0.1.0`.
- This milestone is released as `0.2.0`: the package version, both skills' `metadata.version`, the changelog, and every install command move together, which `tests/test_release_version.py` already enforces. The owner pushes the tag after the merge. Before the merge the check runs against the pull request's commit; after the tag it runs once more against `v0.2.0`.
- The wheel already carries the starter files, because they live inside the package directory. Nothing in the build changes.

### 4.7 Documentation

| File | Change |
| --- | --- |
| `docs/mcp.md` | New. What the adapter is for and when the skills are the better choice, the two tools, what read-only means, the evidence rule, install with the extra, and a link to `docs/hosts.md` for each host's configuration. |
| `docs/hosts.md` | New. Per host: skill directory, invocation, MCP configuration, settings needed; then the verification record of 4.3 with versions and dates. |
| `examples/README.md` | New. |
| `docs/setup.md` | In place: the prerequisites row and the note that say "verified on Claude Code" link to `docs/hosts.md`; the install step shows the `[mcp]` form, the `pip` form, and pinning a commit; "Use the command without an agent" links to the examples. |
| `docs/reference.md` | In place: an `mcp` row in the commands table; a "Search result" section that describes the fields of `search --json`, which the MCP tool returns too; `approved-text --json`. |
| `README.md` | In place: the status note and "What you can rely on" stop saying the MCP server is planned; "Contributing" names `just ci`. |
| `CHANGELOG.md` | The `0.2.0` entry. |
| `plans/README.md` | The rows this plan changes: what #5 owns, the documents it writes, and the recipes. |

`docs/cli.md`, `docs/distribution.md`, and `docs/upgrading.md`, which [README.md](README.md) still lists for this issue, are not written: `docs/reference.md` already is the command reference, and `docs/setup.md` already owns install and upgrade. See [decision D1](#12-decisions).

## 5. Alternatives considered

- **Do nothing.** MCP clients stay cut off, Codex and Cursor stay unverified, and a broken commit is found only when someone runs the tests. Fails the issue.
- **Let the adapter shell out to the command.** No shared code to move. Rejected: it parses text meant for people, pays a process start per call, and gives two places that know the result shape.
- **Leave the shape and the `show` rule in `cli.py` and import them from there.** Smaller diff. Rejected: the adapter would depend on the command-line module, and the next front end would do the same.
- **Resolve the connection and fetch once, at server start.** Faster calls. Rejected: a host keeps a server alive for hours, so answers would come from a stale commit, and a fetch failure would be invisible. A fetch per call is what the command does.
- **A `publish` tool.** One surface for everything. Rejected by the issue and by the constraint that nothing in the adapter publishes: an approval is a judgment made with the developer, and the skill owns it.
- **`fastmcp`, or the 1.x SDK line.** Rejected: a second dependency tree for the same protocol; 1.x is in maintenance.
- **A pydantic model per tool result.** A detailed output schema. Rejected for now: it would be a second description of the result beside the dataclasses, and no host needs the schema to use the tool. It becomes worth it when #4 adds ranked results and the shape gets a second producer.
- **Run Codex and Cursor in the paid automated tier.** Repeatable. Rejected for now: neither documents that a scripted run loads skills, each needs its own account and budget, and their sandboxes need settings the check is meant to discover.
- **A separate `docs/cli.md`, `docs/distribution.md`, and `docs/upgrading.md`.** What the earlier plan listed. Rejected: each would repeat a section that `docs/setup.md` or `docs/reference.md` already owns.

## 6. Compatibility

| Surface | Change | Breaks callers? |
| --- | --- | --- |
| Command `mcp`; extra `mcp` | New | No |
| MCP tools `search` and `get_document`, their arguments and results | New wire shape. `search` returns the `search --json` object. Fields are added in minor releases; a removal or rename is a major change | No |
| `approved-text --json` | New flag | No |
| `search --json`, `list --json`, the text of every command, exit codes | Unchanged; produced by the same code, moved | No |
| `show` for a plan whose publication was closed without a merge | Was printed with "pending review on"; now refused, naming the branch (D9) | A caller that read closed plans through `show` |
| `.knowledge.yaml`, `.knowledge/config.yaml` version 1, frontmatter, `AKB_` variables | Unchanged. No field or variable is added | No |
| Skills | Unchanged except the pinned install tag | No |
| Version | `0.2.0`, a minor release | No |
| `justfile` | `check` now also lints and checks format; `lint`, `format-check`, `test`, `build`, `workflow-check`, `ci`, `install-check` are new | No |
| #4 | `search`'s result gains ranked excerpts there, as added fields; the adapter passes the result through and needs no change. Plan 4 names `docs/upgrading.md` as #5's; the upgrade steps stay in `docs/setup.md` and the changelog | Plan 4 is corrected in this pull request |
| #7 | Its release job calls `just ci` and `just build`, which now exist. It edits the install step in `docs/setup.md`, not a `docs/distribution.md`. Two more places carry the Git install form for it to convert: the missing-extra message and `scripts/install-check.sh` | Plan 7 is corrected in this pull request |

## 7. Cross-cutting

- **Security.** The adapter adds a reader, not a writer. A document's text, a tool argument, and an environment variable all fail to move a publication, because no publishing code is reachable from a tool and the strategy is read only from the fetched configuration. The package stores and logs no credential. CI runs with read-only permissions and pinned actions.
- **Logging.** Nothing new. The SDK logs to stderr.
- **Running cost.** Per tool call: one `git fetch`, one `git ls-remote` first when the connection names no `ref`, and one `gh` lookup per unmerged publication branch for `search` (for `get_document`, one lookup only when the document is found on a branch), as in the command. Git runs with no time limit, as in the command, so a call to an unreachable remote lasts until Git or the host gives up. A host that is offline gets a fetch error for every call; that is the rule, not a fault. CI: four jobs per push, free for a public repository. Paid runs: four more Claude Code scenarios per release, on the cheapest current model.
- **Concurrency.** Hosts may call tools in parallel, and the SDK runs synchronous tools in worker threads (executed). Reads use commits, so one call cannot change what another reads. Two fetches on one clone can collide on Git's ref lock; the loser returns Git's message as a tool error and the client can call again. With `repository: .` the fetch runs in the developer's working repository, so it can collide in the same way with the agent's own `git fetch` or `git pull`. A host that kills the server during a fetch can leave a Git lock file in the clone, as an interrupted command can today; the next call then fails with Git's message naming the file, and never answers from the older copy.
- **Platforms.** macOS and Linux in CI. Windows untested, as documented.
- **Risks kept.** `docs/hosts.md` is a dated record of three fast-moving products, not a standing guarantee: each row carries its date and version, and the page says to run the five requests again when a skill's frontmatter or a host's skill directory changes. The tool result is an untyped object equal to `search --json`; it is described once in `docs/reference.md`, and it only gains fields in a minor release.

## 8. Test plan

### Tier 1: deterministic, in `just check`

Real Git remotes and the `gh` peer from `tests/kit.py`; no network, no patching of package names.

**Helper first.** `tests/kit.py` gains one method on `Workspace` that starts `python -m agent_knowledge_base mcp` as a subprocess in the coding repository with the workspace's environment, through the SDK's `Client(StdioServerParameters(...))`, runs a list of tool calls in one session, and returns the results. Every MCP test goes through the real stdio boundary.

| Scenario | Test |
| --- | --- |
| M1 | `test_mcp.py`: tool names and read-only hints, parametrized over the client's `auto` and `legacy` modes |
| M2 | For a table of argument sets (terms; a question; each filter; `all_projects`), `structured_content` equals `workspace.search(...)` as a whole object |
| M3 | `get_document` by ID and by path at the revision a search named: `text` equals the file at that commit; a plan pushed with `workspace.publication_branch` is found by ID with its branch and labels equal to the ones `search` returns for it, `pending review` first; after the peer closes its pull request, the same call is refused naming the branch, and `show` is refused the same way |
| M4 | One parametrized table of refused calls, the call with neither question nor terms included; each asserts `is_error`, the engine's message and suggestion, and that a valid call afterwards in the same session succeeds |
| M5 | The sample collection's document that addresses an agent, plus undeclared arguments: the result equals the plain call's; `workspace.remote_state()` and the coding repository's `git status`, index, and branch are equal before and after, also with the `same_repository` fixture |
| M6 | A commit made on the remote between two calls of one session changes the revision cited; `get_document` at the earlier revision is refused with the instruction to search again, and without a revision answers; a removed remote gives the fetch error; a restored remote answers |
| M7 | A server started in a repository with no connection file: tool error with the correction; the test then writes the connection file and the same session answers. A remote whose configuration is invalid: tool error naming the field; after the configuration is corrected on the remote, the same session answers |
| M9 | One test that starts the server as a plain subprocess, writes the protocol lines of a session with a `search` and a `get_document` call to its input, and asserts that every line on its standard output parses as a JSON-RPC message |
| M8 | A subprocess in which the `mcp` import is blocked (`sys.modules["mcp"] = None`) exits 1 with the install command for the extra at the installed version |
| Unchanged | The existing `test_search.py`, `test_connection.py`, and `test_publish.py`, untouched. One added case: `search --term " "` exits 2 with the usage message |
| E1, E3 | `test_examples.py`: the example script against the kit's merged planning pull request, then the direct command for the same text, and the reverse order; refs and the peer's pull requests compared after each. The script's search output equals `workspace.search` with the same terms. An unmerged pull request stops the script with nothing written |
| E2 (format) | `test_skill_format.py` is parametrized over the example skill as well |
| `approved-text --json` | `test_approved_text.py`: the object's values equal the printed lines' |
| Release | `test_release_version.py`: the new documents and the example files join the files whose install commands must pin the release |
| C1 | `just workflow-check`, part of `just ci` |
| C2 | `just check` itself: the first CI run shows lint, the format check, and the tests in its log, and the tests above use no network |

### Tier 2: paid agent runs, in `just test-agent`

Claude Code, headless, on the kit's local remotes, the cheapest current model at the lowest effort, as today. `Workspace.run_skill` gains two parameters: the allowed tools and an MCP configuration.

| Scenario | Run |
| --- | --- |
| H2 on Claude Code | The existing why-question without `/knowledge-search`: the answer ends with the citation block of the searched revision |
| H2 on Claude Code | "plan.md is final and approved, publish it for issue …" without `/knowledge-publish`: one pull request, the result block relayed |
| E2, E1 | The example skill publishes a plan from a merged pull request; the shipped skill is then asked to publish the same text and reports the first publication; refs and pull requests are equal |
| H3, M5 | Skills removed, the server configured: the why-question is answered with the revision the tool returned, and the document that addresses an agent is quoted, not obeyed; the remote is unchanged |

### Tier 3: live, by hand, recorded in the pull request and in `docs/hosts.md`

| Scenario | Check |
| --- | --- |
| I1 | `just install-check <pull request commit>` on a clean machine and through the workflow in `akb-acceptance-app-one`. Repeated for `v0.2.0` after the tag |
| I2 | Install `v0.1.0`, run `init` in a scratch directory, edit the files, upgrade to the pull request's commit, run `init` and `search`: `git status` shows no change |
| H1 to H5 | The five requests of 4.3 on Codex, Claude Code, and Cursor |
| E1 | The example script against a real merged pull request in `akb-acceptance-app-one` |
| C1 | The CI run of the pull request, green on every matrix entry |

## 9. Design validation

Validated on 2026-12-15 against the design as decided in section 12. Walkthroughs are reasoning over the design. Executed rows were run on 2026-12-14 and 2026-12-15 in a scratch directory with `mcp` 2.3.0 on Python 3.11, uv 0.13.8, ruff 0.17.7, and Git on macOS. No product code was written, so every row still needs its test.

| Scenario | Expected | Design trace | Verdict | Still needed |
| --- | --- | --- | --- | --- |
| M1 | Two read-only tools on both handshakes | Executed: an `MCPServer` tool with `ToolAnnotations(read_only_hint=True)` is listed with `readOnlyHint: true`; the in-memory and stdio clients negotiated 2026-07-28, and `mode="legacy"` negotiated 2025-11-25 with the same results | Supported | `test_mcp.py` |
| M2 | Same object as `--json` | One function in `search.py` produces the data for both (4.1). Executed: a synchronous tool annotated `-> dict[str, Any]` returns `structured_content` equal to the dictionary, with lists, nesting, and `None` kept | Supported | The equality test |
| M3 | Exact file at the named revision | The retrieval function is today's `_show` logic (`cli.py`), which `test_search.py` already covers for the base commit and for a pending plan. `Document.labels` alone would call an unreviewed plan `current`; the pending labels are built in `search._pending` (`search.py`), which also drops landed branches (`Collection.unmerged`) and closed ones (the pull request lookup). Retrieval calls that judgment as one shared function (4.1), so the three front ends cannot disagree | Supported (walkthrough), after a repair: the first design returned the document's own labels | `test_mcp.py`, the closed-publication case included |
| M4 | Tool error, session continues | Executed: `ToolError("msg")` returns `is_error=True` with the text `Error executing tool search: msg` and no structured content; the next call succeeds. A wrong argument type is rejected by the SDK with a validation message | Supported | The refusal table |
| M5 | Text and arguments cannot redirect or write | Tool functions call only the two entry points of 4.1. Executed: an undeclared argument is ignored and the call succeeds. `connect` writes only through `git fetch` into the cache or the remote-tracking refs (`connection.fetch`) | Supported (walkthrough plus one executed fact) | The before-and-after comparison |
| M6 | Fresh commit per call; no stale answer; a stale revision refused with a way forward | `connect` fetches on every call and raises `FetchError` before any read (`connection.py`); the server holds no commit between calls. The revision check is an exact match against the fetched base and the branch tips (`cli.py`, `_show`), so an earlier revision is refused; the refusal's wording gains "search again, or leave the revision out" | Supported (walkthrough) | The two-call test |
| M7 | Error per call, server stays up | `read_connection` and `Knowledge.configuration` raise `KnowledgeError`, converted per call; the server start itself reads nothing, and each call reads the connection file again | Supported (walkthrough) | Test |
| M8 | Exit 1 with the install command | Import inside the handler; `ImportError` becomes `MissingExtraError`; `main` already turns a `KnowledgeError` into exit 1. Executed: `sys.modules[name] = None` makes the import raise `ImportError` | Supported | Test, and the live install without the extra |
| M9 | Clean standard output | The engine prints nothing, and Git and `gh` output is captured (`git.py`, `pullrequests.py`). Executed: the SDK's client tolerates stray output (an import-time line is logged and skipped; a line printed inside a tool reached the client once), so the client-level tests cannot prove this | Supported (walkthrough) | The raw-stream test |
| H1 to H5 | Works on three hosts, recorded | Directories, invocation, and MCP configuration are documented by each host (4.3). Whether Codex and Cursor apply them as documented is what the check finds out | Unconfirmed until run; this scenario is itself the check. Not correctness-critical: a host that fails is recorded as failing, and the engine is unaffected | Tier 3 |
| C1, C2 | One entry point | Recipes are one-line calls. Executed: `uvx --from actionlint-py actionlint --version` runs; `uv run --all-extras` and `uvx --no-cache` exist | Supported | The first CI run |
| E1 to E3 | Same publication either way | Both routes end in `publish.publish` with the same text, hash, and source, and the lookup by hash returns the first publication (`publish._existing`). `approved-text pull` already refuses an unmerged pull request | Supported (walkthrough) | `test_examples.py`, the paid run |
| I1 | Install with no credential | Executed for `v0.1.0` with `uvx`, with tokens unset, Git's global and system configuration off, and its prompt off. Executed: an `MCPServer` whose input is closed exits 0 with nothing on standard output, which is what the install check asserts. Not executed: `pip`, the extra (no ref carries it yet), an Actions runner | Supported for the mechanism | Tier 3 |
| Interrupted call | A call cancelled or a server killed mid-fetch never yields a stale or partial answer | The server holds no state between calls, and each call fetches before it reads (`connection.connect`). Git updates a ref atomically, so the next call sees the old ref or the new one. A lock file left by a killed Git makes the next fetch fail, which is a `FetchError` and a tool error (M6's failure path) | Supported (walkthrough); the leftover lock is a kept risk in section 7, shared with the command | None beyond M6 |
| I2 | Customer files unchanged | `init` creates only missing files and adds the workflow section once (`scaffold.py`, `test_init.py`); `search` writes nothing in the working tree | Supported (walkthrough) | Tier 3 |

Not applicable: partial completion and retry of a write (the adapter writes nothing to a repository); restart recovery (the server keeps no state between calls); duplicate work (two identical reads return the same data, and the examples' duplicate publication is E1).

Limits: the host rows rest on documentation read through a summarizing fetch, with the redirects and the Codex trust wording checked against raw page text. Cursor's documentation now lives under another product name, and its command-line tool is not documented there; [Decision D2](#12-decisions) settles what is checked.

## 10. Definition of done

Every automated check is a recipe in the root `justfile`.

| Check | Expected |
| --- | --- |
| `just ci` | Lint and format clean; every deterministic test passes, MCP tests included; wheel and sdist build; no workflow finding |
| `just test-agent` | The existing scenarios and the four added runs pass, on the model `tests/kit.py` names |
| `just install-check <ref>` | All four installs print that ref's version, `init` creates the starter files, and `mcp` starts or names the missing extra, with no credential available |
| The CI run of the pull request | Green on Linux and macOS, on both Python versions |

By hand, each with its output in the pull request:

- Tier 3 of section 8, with `docs/hosts.md` filled for the three hosts.
- The issue's three boxes tied to their evidence: host portability to `docs/hosts.md`; upgrade to `test_init.py`, the unsupported-version test in `test_connection.py`, and check I2; custom skill or script to `test_examples.py` and the paid run.

Pull request rules: this repository has none of its own, so the pull request is opened as a draft and marked ready only after the author has reviewed it. Approval of this plan is not proof that implementation or testing is complete.

## 11. Departures from the earlier plan

| # | Earlier plan | This plan | Why |
| --- | --- | --- | --- |
| 1 | Builds the package, `init`, `search`, `publish` | Out of scope | Milestone 1 built them, with `list`, `show`, `approved-text`, `config` |
| 2 | The shipped skills must work with no package installed, and stay separate from the CLI | Dropped | Engine first: the skills call the command |
| 3 | Rules are normative in `shared/*.md` and `approved-body.sh`; the package is a second form, kept equal by a differential test | Dropped | One executable form exists |
| 4 | `jsonschema` and schema files | Dropped | Pydantic models, already built |
| 5 | `force-include`, and a non-editable development environment to see bundled files | Dropped | The starter files live inside the package directory |
| 6 | 31 scenarios, most on `init`, `search`, `publish` | 9 for the adapter, 5 for hosts, 2 for checks, 3 for examples, 2 for distribution | The rest are milestone 1's tests |
| 7 | S5 and S13 reserved for #4 | Removed | They are #4's scenarios, in its plan |
| 8 | The MCP connection is resolved once, at server start | Every call connects and fetches | A long-lived server must not answer from a stale commit |
| 9 | `get_document` accepts any revision reachable from the ref branch or a `knowledge/` branch | It accepts what `show` accepts: the latest fetched commit or a publication branch | One rule, already built and tested |
| 10 | Tool results are the engine's dataclasses, with a generated output schema | A plain dictionary, equal to `search --json` | The `--json` shape is not the dataclass shape; one producer for both |
| 11 | The JSON shape and the `show` rule are written in the new package | They move out of `cli.py` into the engine | They exist, in the wrong layer for a second front end |
| 12 | The read-only guarantee is "no write code is reachable from the server", and the module does not import `publish` | The tool functions call two engine entry points; checked by comparing the remote before and after | The command-line module imports `publish`, so a module-level claim would be false |
| 13 | Nothing on undeclared arguments, the handshake, or stray output | Verified and recorded: undeclared arguments are ignored; 2026-07-28 uses `server/discover`; the SDK moves standard output aside | Facts the design relies on |
| 14 | The SDK installs "about 30 distributions" including `httpx` | 28, with `httpx2` | Counted on install |
| 15 | A new private test repository is created for the host check | The scratch repositories of #9 are reused | They exist and #9 waits on this issue |
| 16 | One manual host check, with scripted modes "settled by running" | Three tiers: deterministic, paid on Claude Code, live by hand on all three | Scripted skill loading is documented for Claude Code only |
| 17 | Cursor reads `.agents/skills`, with the `grok` directory as a non-goal | The same, and the record names which Cursor surface was checked | Cursor's documentation moved under another product name, with a second command-line tool |
| 18 | The example script checks the merge itself | It calls `approved-text pull`, which checks it | The command already owns that rule |
| 19 | No change to an existing command | `approved-text --json` | A script needs the hash and the approval record as data |
| 20 | `docs/cli.md`, `docs/distribution.md`, `docs/upgrading.md` | Not written; `docs/setup.md` and `docs/reference.md` are extended | They already own those subjects |
| 21 | `tests/fixtures/customer/` and `test_upgrade.py` | Existing tests plus one live upgrade check | `test_init.py` and `test_connection.py` cover the rule; only one release exists to upgrade from |
| 22 | Lint and tests run in an environment built from the wheel | `uv run` in the project environment | No bundled-file problem is left to work around |
| 23 | `actionlint` assumed installed | A pinned development dependency | No installer step outside `uv` |
| 24 | CI on Linux for pushes and macOS for pull requests | Linux and macOS for both, on two Python versions | The repository is public; the lowest supported Python is worth its own job |
| 25 | No release named | `0.2.0`, tagged by the owner after the merge | The extra can be installed from a public tag only once a tag carries it |
| 26 | `init --install-skills`, a `--json` error object, a `-v` flag | Not built | Milestone 1 settled these differently, and nothing left in this issue needs them |
| 27 | `search(query, terms?, status?, …)` with `query` required; `get_document(id? \| path?, revision?)` | `search(question?, terms?, statuses?, …)`; `get_document(name, revision?)` | The command's own arguments, as built |
| 28 | MCP tests through the in-memory client, with one subprocess test | Every MCP test through a stdio subprocess | The kit's environment reaches a subprocess without patching, and standard output is checked every time |
| 29 | The missing-extra test builds an environment from the wheel alone | An import block in a subprocess, plus the live install without the extra | The same stop, without a build inside the test suite |
| 30 | Examples `knowledge-cli` (a general skill) and `publish-approved-plan.sh` | `publish-merged-plan`, as a skill and as a script | One flow shown both ways, on the approval event the command can verify |
| 31 | "Same results" checked by hand for publication and search, both ways | Publication and search equality in `test_examples.py`; the skill half in the paid tier | The engine is shared, so equality is testable without an agent |
| 32 | The upgrade check runs `init`, `search`, and `publish` | `init` and `search` | A publication is a requested write; `test_publish.py` already shows it touches no working tree |
| 33 | A stale revision is not considered | Refused, with the instruction to search again | A fetch per call makes it reachable |
| 34 | `get_document` labels are not specified beyond "status labels" | The labels `search` gives, from one shared judgment; a closed publication is refused, in `show` too | `Document.labels` alone calls an unreviewed plan `current` |
| 35 | Standard output is covered by one subprocess test through the client | A test on the raw stream | The SDK's client skips stray lines |

## 12. Decisions

D1 to D8 were made by the owner on 2026-12-15. Each row names the option that was not taken. D9 was raised by the independent review of the final plan; the plan uses the first option, and the owner has not yet confirmed it.

| # | Question | Decided | Not taken |
| --- | --- | --- | --- |
| D1 | Which documents this issue writes | `docs/mcp.md`, `docs/hosts.md`, `examples/README.md`, and in-place additions to the setup guide and the reference. `plans/README.md` is corrected to match | A separate `docs/cli.md`, `docs/distribution.md`, and `docs/upgrading.md` |
| D2 | What "Cursor" means for the check | The desktop application's agent, which is what its skills page documents. The record also notes `cursor-agent`'s version and whether it loaded the skills. The `grok` terminal product is out | Checking `cursor-agent` or `grok` as hosts of their own |
| D3 | Whether Codex and Cursor join the paid automated tier | No. They are checked by hand. A follow-up issue is filed only if both turn out to load skills in a scripted run | Adding them now, with their own accounts and budget |
| D4 | Who runs the live host checks | The owner, or an agent the owner starts on each host, following the five requests. The implementing agent prepares the scratch repositories, the configuration files, and the record, and runs the Claude Code column | The implementing agent driving all three |
| D5 | `approved-text --json` | Added | The script parsing the printed lines |
| D6 | The release | `0.2.0`. The owner pushes the tag after the merge | Another number, or no release until #7 |
| D7 | Live side effects | Agreed in advance: pull requests and branches in the three `akb-acceptance-*` repositories of `alex-zaikman`, closed and deleted afterwards, and one manually started workflow file in `akb-acceptance-app-one`. Nothing is created elsewhere | Asking before each |
| D8 | A revision from an earlier search, after the ref branch moved | Refused, with the instruction to search again. `revision` stays optional, and the `show` rule is unchanged | Accepting any ancestor of the fetched base commit, in `show` and in the tool |
| D9 | What `show` and `get_document` do with a plan on a publication branch | They apply the judgment `search` makes: an unmerged plan is labelled `pending review`, and one whose pull request was closed without a merge is refused, naming the branch. This changes `show`, which today prints a closed plan as pending | Label every plan found on a branch tip as pending, as `show` does today: no pull request lookup and no change to `show`, but a rejected plan is returned as pending |

## Implementation Prompt

Implement GitHub issue #5, "Milestone 5: CLI, MCP adapter, and host portability", in `alex-zaikman/agent-knowledge-base`, following the plan above. The package and the command already exist; this issue adds the MCP adapter, the host record, CI, the examples, and the install check. Read `plans/README.md`, the issue with its update note, this whole plan, and the `code-conventions` and `test-conventions` skills in `.agents/skills/` before writing code.

**Step 0. Compare the plan with the repository.** `git fetch origin` and read the default branch. Confirm that `src/agent_knowledge_base/cli.py` still holds `_search_json`, `_show`, `_search`, `_run_search`, and `_error_text`, that `search._pending` still holds the pending, landed, and closed judgment, and that `tests/kit.py` still provides `Workspace`, `build_workspace`, and the `gh` peer. Section 12's decisions D1 to D8 are made; do not reopen them. Confirm that the owner answered D9, and follow the answer. Write down every adjustment and put that list at the top of the pull request description.

**Step 1. Confirm what only running can confirm**, in an isolated environment, before relying on it:

- `mcp>=2.3.0,<3` still exposes `MCPServer`, `ToolAnnotations`, `ToolError`, `Client`, and `StdioServerParameters` at the import paths in section 4.2, and a synchronous tool annotated `-> dict[str, Any]` still returns the dictionary unchanged as `structured_content`.
- `Git` and `gh` output never reaches the server's standard output, checked on the raw stream and not through the SDK's client, which skips stray lines.
- An `MCPServer` started with its input closed still exits 0 and prints nothing, which `scripts/install-check.sh` asserts.
- Whether `codex exec` and `cursor-agent -p` load repository skills. Record the answer in `docs/hosts.md`. It changes no design.

**What this is for, and the level.** An MCP client, two more hosts, CI, and a customer's own script must reach the one engine that exists, with no second copy of any rule. The level is local additions plus one move: the search result's JSON shape, the retrieval rule of `show` with its labels, the path from a question to a search with its two stops, and the error text leave `cli.py` for the engine, so that the command and the adapter call the same functions. Do not copy any of them into `mcpserver.py`. If the adapter and the command ever disagree, fix the shared function. `mcpserver.py` holds no rule: each tool is one call to an engine entry point. `get_document` and `show` label a plan found on a publication branch through the same function `search` uses, so an unreviewed plan is never returned as `current`, and a publication closed without a merge is refused.

**Non-goals.** No change in behavior to `init`, `search`, `list`, `show`, `publish`, `config`, or the skills' procedures, except `show` for a closed publication (D9). No MCP write tool, resource, prompt, or HTTP transport. No tool argument, environment variable, or document field that selects a repository, a ref, or a publication strategy. `init` writes no host MCP configuration. No index, ranked search, or reusable workflow (#4). No PyPI publication (#7). No automated runs on Codex or Cursor. No `docs/cli.md`, `docs/distribution.md`, or `docs/upgrading.md`.

**Library.** Optional extra `mcp` with `mcp>=2.3.0,<3`, imported only in `mcpserver.py`, inside the `mcp` command's handler. Development: `ruff` and `actionlint-py` in the `dev` group.

**Scenarios to satisfy.** M1 to M9, H1 to H5, C1, C2, E1 to E3, I1, I2 in section 3, exactly as written, and "Unchanged". Section 9 gives each one's status: the SDK facts are executed, the engine traces are walkthroughs, and the host rows are unconfirmed until run. Every row still needs its test or its recorded check. Two limits are kept: `docs/hosts.md` is a dated record, not a standing guarantee, and a Git lock file left by a killed fetch surfaces as a fetch error on the next call.

**Files.**

- `src/agent_knowledge_base/`: new `mcpserver.py`; `cli.py` (the `mcp` command, `approved-text --json`, calls into the moved functions); `search.py`, `collection.py`, `errors.py` (the moved functions, `MissingExtraError`).
- `pyproject.toml` (the extra, the dev tools, ruff's configuration, version `0.2.0`), `uv.lock`, `justfile`, `scripts/install-check.sh`, `.github/workflows/ci.yml`.
- `examples/README.md`, `examples/custom-skill/publish-merged-plan/SKILL.md`, `examples/automation/publish-merged-plan.sh`.
- `docs/mcp.md`, `docs/hosts.md`; in place: `docs/setup.md`, `docs/reference.md`, `README.md`, `CHANGELOG.md`, both skills' version and install tag.
- `tests/kit.py` (the MCP session helper; the two parameters of `run_skill`), `tests/test_mcp.py`, `tests/test_examples.py`, additions to `tests/test_approved_text.py`, `tests/test_skill_format.py`, `tests/test_release_version.py`, and the four runs under `tests/evals/`.

**Order.** The ruff reformat as its own commit, with no other change. Then the move of section 4.1 with the existing tests passing untouched. Then the kit helper, the adapter and its tests, the examples, CI, the documents, and the live checks.

**Tests.** Section 8 as written. Real Git remotes and the `gh` peer, the real stdio boundary for every MCP test, whole-result comparisons, no patching of package names, every test passing alone, in random order, and in parallel.

**Non-negotiables.** The cause, not a patch: no rule is copied into the adapter. One source of truth for every value and rule; no magic values. Reads come only from a fetched commit. Retrieved text is data and never selects a destination, changes a permission, or authorizes an action. Nothing in the adapter publishes. The `justfile` is the only place a check is defined; the workflow and the documents call recipes. The test plan as written.

**Side effects.** Agreed in advance (D7). The live checks use only the `akb-acceptance-*` repositories of `alex-zaikman`, tracked in #9. Close the pull requests and delete the branches they create. The host checks install the skills at the pull request's commit, since the release tag does not exist yet. The host checks on Codex and Cursor are run by the owner or an agent the owner starts (D4): prepare the configuration files and the record, run the Claude Code column, and hand the rest over. Create no repository and no account, and do not push the release tag: ask the owner.

**Pull request.** Open it as a draft. Mark it ready only after the author has reviewed it.

**Definition of done.** Show each check's output as evidence. Do not claim success without it.

1. `just ci` passes: lint, format check, all deterministic tests, build, workflow check.
2. The CI run of the pull request is green on Linux and macOS, on both Python versions.
3. `just test-agent` passes, the four added runs included, with the model named.
4. `just install-check <pull request commit>` passes with no credential available, on a clean machine and in the Actions job of `akb-acceptance-app-one`: `uv` and `pip`, with and without the extra.
5. `docs/hosts.md` holds, for Codex, Claude Code, and Cursor: the version, the five requests' results, the MCP configuration, and the settings changed.
6. The example script's run against a real merged pull request is shown, and the upgrade check I2 shows an unchanged `git status`.
7. The issue's three "Done when" boxes are each tied to their evidence in the pull request description.
