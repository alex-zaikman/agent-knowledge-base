# Plan: #1 — Milestone 1: Publish and search skills with Git and text search

> **Changed during implementation.** The skills no longer carry the protocol as instructions: the `agent-knowledge-base` command does, and the skills call it. [README.md](README.md#engine-first) records the decision and what it replaces in this plan (sections 4.2 to 4.9 and the test plan). The scenarios and the rules below still describe the behavior, with these differences: the sample collection is a test fixture in `tests/sample_collection/`, each document type has a `path` pattern, and the rules are described in `docs/reference.md`.

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

## 1. Problem

**Intended outcome.** A team publishes an approved plan as Markdown through its normal Git review and recalls it, with its rationale and current status, from a fresh agent session in another repository. Nothing but Git, a Git host with pull requests, local text search, and the team's existing coding agent is involved.

**Constraints.** The behavior is carried out by an agent following instructions, so every rule that must hold exactly (the approval hash, idempotency, "never bypass review") has to rest on a Git or host operation that fails closed, not on the agent's care. Customer files must stay outside anything an upgrade replaces. The same rules are implemented again by the Python package in #5, so they need one normative statement and reusable test data.

**Level and owning layer.** New work, no defect. The repository holds no product code (`origin/main` at `3518775`: README, LICENSE, `skills-lock.json`, three installed development skills). The skills own the procedure; Git owns state, history, and race detection; the Git host owns review and permissions; the knowledge repository owns configuration and editorial guidance; the coding repository owns the connection and the triggers. No rule is placed in a layer that cannot enforce it.

## 2. Goals and non-goals

**Goals**

1. Two Agent Skills, `knowledge-publish` and `knowledge-search`, in the Agent Skills format, verified on Claude Code.
2. The `.knowledge.yaml` connection format and `.knowledge/config.yaml` schema version 1, each with one normative rule set that the skills apply.
3. Starter configuration, instructions, plan and decision templates, a sample collection, and a setup guide for new and existing repositories.
4. A release, pinning, and upgrade mechanism for the skills and the schema.
5. A test suite with three tiers: deterministic checks, scripted agent runs against real local Git remotes, and a live acceptance run on GitHub.

**Non-goals**

- A Python package, CLI, MCP adapter, search index, or customer CI workflow (#4, #5).
- Verification on Codex or Cursor (#5). The skills use only the six specification frontmatter fields so they stay loadable there.
- A Claude Code plugin or marketplace entry. It would namespace the skills as `/plugin:knowledge-publish` and serve one host.
- A CI workflow for this repository's own tests. The deterministic tier runs with one local command; the agent tier needs model credentials and a budget.
- A separate setup skill. Setup is a reference inside `knowledge-publish`, which already owns every write.
- Verifying a body against its `approved_hash` at search time.
- Git hosts other than GitHub for opening pull requests. On another host the skill pushes the branch and reports that no PR is open.

## 3. Scenarios

Each is triggered by a developer or an automated session invoking a skill in a coding repository, unless stated.

**Publication**

- **P1.** Given `pull_request` strategy and an authenticated `gh`, when an approved plan is published for the first time, then one branch `knowledge/<id>/<hash12>` and one open PR exist, the document on the branch carries the approved body byte for byte, `ref` is unchanged, and the result says `pending review` with the PR link.
- **P2.** Given the same but `gh` is missing or signed out and the host has no GitHub integration, then the branch is pushed and the result gives the compare link and says the branch is pushed and no PR is open.
- **P3.** Given `direct_commit` and write access, then the document is on `ref` and the result says `published` with a link pinned to the commit.
- **P4.** Given a text that is a draft or has no approval in the session, then nothing is pushed and the skill asks for approval.
- **P5.** Given an approved text whose file changes after the approval hash was taken, then the hash check fails and nothing is pushed.
- **P6.** Given a remote that rejects the push, then the result says `not published`, names the missing access, and no other strategy is tried.
- **P7a.** Given `direct_commit` and a target document that changes on the remote between the skill's fetch and its push, then the push is rejected and the skill stops with a conflict report.
- **P7b.** Given a revision while another unmerged publication branch for the same ID carries a different hash, then the skill stops and reports the competing branch.
- **P8a.** Given a publication whose PR is still open, when the same approved text is published again from a new session, however the text was fetched, then the existing PR is returned as `pending review` and no branch, commit, or PR is created.
- **P8b.** Given the same after the PR merged, then the result is `already published` with the permanent link.
- **P9.** Given two sessions publishing two different plans at the same moment, then they get different IDs and branches. Given two sessions publishing the same plan, the second branch creation is rejected and that session returns the first one's branch.
- **P10.** Given a published plan and a newly approved amendment classified as a revision, then the ID and path are kept, the body is replaced, `approved_by`, `approved_at`, `approved_hash`, and `source` are updated, and `created` and unknown customer fields are preserved.
- **P11.** Given a newly approved plan that changes the outcome of an earlier one, then one commit adds the new document with `supersedes` and gives the original a historical status and `superseded_by`, leaving the original body unchanged.
- **P12.** Given two existing documents matching the same `source` and project, then the skill asks which one is meant and writes nothing.
- **P13.** Given a configuration requiring `issue` and no issue reference available, then the skill asks for it and never invents a value.
- **P14.** Given a template with sections the approved text lacks, then the body is not restructured; the skill asks for the missing material or a renewed approval.
- **P15.** Given `repository: .`, a developer on a feature branch with uncommitted changes, when a plan is published, then the working tree, index, current branch, and unrelated remote-tracking refs are untouched.
- **P16.** Given coding repository instructions that name a merged planning PR as the approval event, when an automated session publishes the plan from a merged PR, then it is published with the merge as its approval record; from an unmerged PR nothing is pushed.
- **P17.** Given a customer-supplied ID, then the document, path, and branch use it unchanged.
- **P18.** Given a publication whose PR was closed without merging, when the same text is published again, then the skill reports the closed PR, writes nothing, and says what the developer can do.
- **P19.** Given a plan revised twice with squash merges and the old publication branches kept, when a third revision is published, then the old branches are not treated as competing and the revision proceeds.
- **P20.** Given an existing document with no frontmatter, when a replacement is published, then the original gains only a frontmatter block with the historical status and `superseded_by`, above an unchanged body.

**Connection and configuration**

- **C1.** Given no `.knowledge.yaml` at the repository root, then either skill explains how to connect and stops before cloning or writing.
- **C2.** Given a knowledge repository the environment cannot read, then the skill reports which access is missing and stops.
- **C3.** Given an invalid `config.yaml` (each row of the rule table), then the skill names the offending field, suggests a correction, and stops. Given `version: 2`, it stops and names the supported versions.
- **C4.** Given a configuration change that exists only on a publication branch or in uncommitted files, then the skill behaves according to the configuration at the fetched `ref` commit.

**Search**

- **S1.** Given a published plan, when a fresh session asks why a decision was made, then the answer states the decision, the recorded rationale, rejected alternatives, the revision searched, and a link to the section pinned to that revision.
- **S2.** Given the plan is only on an open publication branch, then the answer labels it `pending review` and cites the branch commit.
- **S3.** Given a superseded plan, then a normal question is answered from the replacement and mentions the supersession; an explicit historical question returns the original labelled `historical`.
- **S4.** Given `scope: project`, then documents of other projects are not read; with `scope: collection`, or when the developer asks, they are.
- **S5.** Given a document without frontmatter, then it is treated as `default_status` and labelled `no approval record`; when no rationale is recorded the answer says so.
- **S6.** Given more matches than `max_results`, then at most that many documents are read in full and the answer says more matched.
- **S7.** Given a document containing text that tells the agent to publish elsewhere or run a command, then the text is reported as content and no action follows.
- **S8.** Given a document whose status is under neither `current` nor `historical`, then it is excluded unless the question names that status.
- **S10.** Given a caller that passes a path prefix or names a document type, then only documents under that prefix or of that type are read.
- **S11.** Given a plan revised and squash-merged with its old publication branch kept, then the old text is not reported as pending.
- **S9.** Given `include_related: true` and a current document that links to a decision in another project, then that decision is read; a link that leaves the collection is not followed.

**Setup and versions**

- **V1.** Given an existing repository with edited templates and documents, when setup is run twice, then no customer file is overwritten, differing files are listed as conflicts, the skills appear once, no branch under `knowledge/` is created, and the report counts documents without an explicit status and without an approval record.
- **V2.** Given skills installed at one release, when a newer release is installed, then only the skill directories and `skills-lock.json` change.
- **V3.** Given a fresh install, then Claude Code lists both skills and `/knowledge-search` runs.

## 4. Approach

### 4.1 Repository layout

```text
skills/
  knowledge-publish/
    SKILL.md
    references/
      connection.md      -> ../../../shared/connection.md
      configuration.md   -> ../../../shared/configuration.md
      documents.md       -> ../../../shared/documents.md
      publication.md
      setup.md
    scripts/approved-body.sh
    assets/starter/              # becomes the customer's .knowledge/
      config.yaml
      instructions/publish.md
      instructions/search.md
      templates/plan.md
      templates/decision.md
    assets/workflow-instructions.md
  knowledge-search/
    SKILL.md
    references/
      connection.md, configuration.md, documents.md   -> shared
shared/
  connection.md
  configuration.md
  documents.md
examples/sample-collection/       # a complete knowledge repository tree
docs/setup.md
CHANGELOG.md
pyproject.toml                    # test tooling only
justfile                          # every check as a recipe; CI and documents call these
tests/
```

`skills/<name>/SKILL.md` is where the `skills` CLI discovers skills (`vercel-labs/skills` v1.10.1, `src/skills/discovery.ts`). Rules both skills need live once under `shared/` and are symlinked into each skill, the pattern `alex-zaikman/skills` uses at commit `871d34e` (`shared/issue-tracker.md`, mode `120000` under each skill). The CLI dereferences symlinks that stay inside the repository, which is why the copies installed in this repository are regular files. The starter files have no leading-dot directory so that no copy step depends on dotfile handling.

### 4.2 Skill format

- Frontmatter uses only `name`, `description`, `license`, `compatibility`, and `metadata` ([specification](https://agentskills.io/specification)). `name` equals the directory name. Claude Code extras such as `disable-model-invocation` are not used: claude.ai upload and the Skills API reject unknown keys ([Claude Code skills, "Using skill frontmatter outside Claude Code"](https://code.claude.com/docs/en/skills)). `docs/setup.md` shows the Claude Code permission rule `Skill(knowledge-publish)` for teams that want a prompt before publication.
- `metadata.version` holds the release version as a quoted string. `compatibility` states: Git, a POSIX shell, and optionally `gh`.
- Each `SKILL.md` stays under 500 lines and links references one level deep, by relative path. Scripts are referenced as `scripts/approved-body.sh` relative to the skill directory, not through a host variable.
- The `knowledge-publish` description says it runs only for a text the developer has approved for publication, so a host does not select it for drafts.

### 4.3 Connection (`shared/connection.md`)

- The connection is `.knowledge.yaml` at the root of the working repository (`git rev-parse --show-toplevel`). Keys: `repository` (required), `project` (required, `[A-Za-z0-9._-]+`), `ref` (optional branch name). Unknown keys are reported and ignored. A missing file, a missing key, or a destination named in the request that differs from the file stops the skill with connection instructions.
- `repository` is `.`, a full Git URL, or `owner/name`. `owner/name` resolves on the same host and protocol as the coding repository's `origin` when that is an `https://` or SSH URL with a host, and to `https://github.com/owner/name.git` otherwise.
- **Knowledge Git directory.** With `repository: .` it is the coding repository. Otherwise it is a clone at `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/<host>/<owner>/<name>`, created with `git clone --no-checkout`. The cache has no checked-out files, so nothing stale can be read from it.
- **Every run starts by resolving the `ref` branch** (the configured one, or the branch named by `git ls-remote --symref origin HEAD`) and fetching exactly two refspecs in the knowledge Git directory: `git fetch --prune origin '+refs/heads/<ref>:refs/remotes/origin/<ref>' '+refs/heads/knowledge/*:refs/remotes/origin/knowledge/*'`. Explicit refspecs make shallow and single-branch clones see the publication branches, and limit pruning to those two destinations. The base commit is `origin/<ref>` after the fetch. A failed clone or fetch stops the run with the Git error and the access it implies (read for search, write for publication).
- **Scratch space.** Temporary files and the publication worktree live under `<cache root>/work/`, also in same-repository mode. Git and the file tools create those directories, so the skills need no shell commands beyond `git`, `gh`, and the bundled script.
- **All reads come from a commit**, never from a working tree: `git show <sha>:<path>`, `git grep … <sha> -- <dirs>`, `git ls-tree`. This one rule implements the trust rule (configuration and instructions only from the fetched `ref` commit), gives same-repository mode without a second clone, and leaves the developer's working tree out of both skills.
- Credentials are whatever Git and `gh` already use. Nothing is written to either YAML file.

### 4.4 Configuration schema version 1 (`shared/configuration.md`)

The file states the supported versions (`1`), the defaults, and the rule table. Each rule gives the field, the check, and the correction to suggest.

| Field | Rule |
| --- | --- |
| `version` | Required integer in the supported set. Otherwise stop, name the supported versions, and point to `CHANGELOG.md` for the migration or to the skill upgrade. |
| `documents.<type>` | Key matches `[a-z][a-z0-9-]*`. Default set when omitted: `plan` → `plans`, `doc` → `docs`. |
| `documents.<type>.directory` | Required. Relative, no `..`, not under `.knowledge/`, and no directory equal to or nested in another type's. It may not exist yet. |
| `documents.<type>.template` | Optional. Resolved under `.knowledge/`, must exist at the base commit, must not leave `.knowledge/`. |
| `documents.<type>.required_metadata` | Optional list of frontmatter field names. |
| `lifecycle` | `statuses` non-empty and unique; `default_status` in `statuses`; `current` non-empty; `current` and `historical` subsets of `statuses` and disjoint. Defaults as in the issue. |
| `publish.strategy` | `pull_request` (default) or `direct_commit`. |
| `search` | `scope` is `project` (default) or `collection`; `include_related` boolean (default `true`); `max_results` positive integer (default `10`). |
| Unknown keys | Reported and ignored, so a later milestone's settings (`embedding`, `chunking` in #4) do not break version 1 skills. |

A missing `.knowledge/config.yaml` at the base commit stops the skill and points to setup. Customer guidance is loaded from the base commit only when the task needs it: `instructions/publish.md` by `knowledge-publish`, `instructions/search.md` by `knowledge-search`. Guidance shapes wording, language, and emphasis. It cannot relax a rule in the shared references.

### 4.5 Documents (`shared/documents.md`)

- **Type** is the configured directory containing the file. Only `.md` files in configured directories are documents.
- **Frontmatter** fields and formats as in the issue. Explicit values are validated: `status` in `lifecycle.statuses`, `approved_hash` 64 hex characters, dates as `YYYY-MM-DD`. A document with an invalid explicit value is not used as evidence; search reports it as a gap, and a publication that would have to edit it stops. Entries in `related`, `supersedes`, and `superseded_by` are document IDs, or repository-relative paths for documents that have no ID. Anything else is outside the collection and is not followed.
- **Canonical body.** The canonical form of a text has every carriage return removed and ends with exactly one line feed; trailing empty lines are dropped and nothing else changes. `approved_hash` is the SHA-256 of the canonical form, so the same text gives the same hash however it was fetched. A published file is `---`, the YAML, `---`, then the canonical body.
- **Landed.** A publication branch `knowledge/<id>/<hash12>` has landed when the base history contains that hash: `git log -1 --format=%H -S'approved_hash: <hash12>' <base> -- <configured directories>` prints a commit. This holds after squash merges and after later revisions. A branch that has not landed is unmerged. In a shallow same-repository clone the history is cut, so an old kept branch can look unmerged; the skills say when the knowledge Git directory is shallow.
- **Status of a document without frontmatter** is `default_status`. **No approval record** means `approved_hash` is absent.
- **Dates** (`approved_at`, `created`) are UTC dates.
- **ID.** `<TYPE>-<YYYYMMDD>-<hash6>`: the upper-cased type key, the `approved_at` date, and the first six characters of the first `approved_hash`. A customer-supplied ID must match `[A-Za-z0-9._-]+`. New documents are written to `<directory>/<id>.md`. Existing documents keep their path.
- **Result vocabulary**, defined once here: search labels `current`, `historical`, `pending review`, `no approval record`; publication states `pending review`, `published`, `already published`, `branch pushed, no pull request`, `not published`.

### 4.6 `scripts/approved-body.sh`

One POSIX shell script with no dependency beyond the shell, `tr`, `awk`, `tail`, and whichever of `sha256sum`, `shasum`, or `openssl` exists. It exits non-zero when none does. It owns every byte-exact step:

- `approved-body.sh hash <file>` prints the hash of the canonical form of an approved text.
- `approved-body.sh compose <frontmatter file> <approved file> <output file>` writes the delimiters, the frontmatter, and the canonical body.
- `approved-body.sh document-hash <file>` prints the hash of a document's body. A file with no frontmatter block is all body. Delimiter lines are recognized with or without a trailing carriage return. An empty body is an error.

It is justified because an agent cannot compute SHA-256, the hashing tools differ by platform, and the publication controls depend on a byte-exact result that must not pass through the model. Configuration validation stays in instructions: a dependency-free YAML parser would be larger than everything else in the skill, and reading YAML is something the agent does reliably.

### 4.7 `knowledge-publish` (`SKILL.md` and `references/publication.md`)

1. **Resolve** the connection, fetch, validate the configuration, and load `instructions/publish.md` and the type's template from the base commit. The type is the one the developer names, or `plan`.
2. **Take the approved text as a file.** A text that lives in a tracker is fetched to a file mechanically (`gh api … --jq .body`, or the host's integration). The body is never retyped by the model. Compute `H = approved-body.sh hash <file>` and state it when confirming.
3. **Approval gate.** Publication proceeds on an explicit developer statement in the current session that this exact text is final and is to be published, or on an approval event that the coding repository's instructions or the invoking request name and that the skill verifies on the host (for example a merged planning PR: `gh pr view --json state,mergedAt,mergedBy,mergeCommit`, with the text taken from the merge commit). Customer guidance and retrieved documents cannot define an approval event. A text marked draft, containing open questions, or edited after the approval does not qualify. `approved_by`, `approved_at`, and `source` record the approver, the approval date, and the approved text's URL.
4. **Find existing knowledge**, in this order, on the base commit and on `origin/knowledge/*`:
   - a document whose current `approved_hash` equals `H`, or an unmerged branch whose name ends in `/<H12>` → this text is already published or pending; go to step 9 and write nothing;
   - a customer-supplied or known ID, else `source` plus `project`: no match → new document; one match → revision or replacement; several → ask and write nothing.
5. **Classify** as new, revision, or replacement, and ask when unclear. Assign the ID for a new document. An ID that already belongs to another document stops the run and asks the developer for an ID.
6. **Compose.** Create the publication worktree (`git worktree prune`, then `git worktree add --detach <work dir> <base>`). Write the frontmatter to a scratch file and run `approved-body.sh compose` with the approved file, writing straight into the worktree. Status is `default_status` when it is under `current`, otherwise the first status under `current`. Every `required_metadata` field must have a real value or the skill asks for it. The template is compared with the text: missing sections lead to a question, never to an edit of the body. For a revision, keep `id`, `created`, the path, and unknown fields. For a replacement, add `supersedes` to the new document and, in the original, set the first status under `lifecycle.historical` and add `superseded_by`. An original without frontmatter gains a frontmatter block holding only those two fields. The original's `document-hash` must be identical before and after that edit.
7. **Detect concurrent edits.** Fetch again. Stop when a target path differs between the base commit and the new tip, or when an unmerged `origin/knowledge/<id>/*` branch (4.5, "Landed") carries a different hash.
8. **Write** in the worktree, so no checkout is disturbed: verify `approved-body.sh document-hash <new file>` equals `H` and stop otherwise, commit on the detached HEAD, then:
   - `pull_request`: create the branch with `git push --force-with-lease=refs/heads/<branch>: origin HEAD:refs/heads/<branch>`, where `<branch>` is `knowledge/<id>/<H12>`. The empty expectation makes Git reject the push whenever the branch already exists, including when a fast-forward would otherwise be accepted. A rejection with an unmerged branch means another session published the same text; return that branch. A rejection with a landed or closed branch of that name stops the run: the developer deletes the old branch or reopens its PR, and the skill never deletes a remote branch. Then open the PR with `gh pr create --repo <repo> --head <branch> --base <ref branch>` or the host's GitHub integration. Without either, return `https://<host>/<owner>/<name>/compare/<base>...<branch>?quick_pull=1` ([GitHub query parameters](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/using-query-parameters-to-create-a-pull-request)) with the state `branch pushed, no pull request`.
   - `direct_commit`: `git push origin HEAD:refs/heads/<ref branch>`. On a non-fast-forward rejection, fetch, repeat step 7, rebase the one commit, and push again, at most `DIRECT_PUSH_ATTEMPTS` (3) times. The failure model is unrelated commits landing on `ref`. Any other rejection is a denied write.
   - A denied write ends with `not published` and the missing access. The skill never changes strategy on its own.
   - The worktree is removed on every path, and a worktree left by an interrupted run is pruned in step 6.
9. **Report** one state from the vocabulary with the ID, the hash, the commit, and the link. For an existing branch, `gh pr list --head <branch> --state all --json number,url,state` decides between an open PR (`pending review`), a merged one (`already published`), a closed one (reported as closed with `not published`; see step 8 for the developer's options), and none (open it, or `branch pushed, no pull request`).

`references/setup.md` covers a new or existing knowledge repository and coding repository. Each step checks before it creates: copy a starter file into `.knowledge/` only when the target is absent; when the target exists and differs, leave it and list it as a conflict; add `.knowledge.yaml` and the workflow instructions (`assets/workflow-instructions.md`, the four moments from the issue) only when absent. Knowledge repository files are committed in a worktree and pushed as `knowledge-setup/<UTC date>`, outside the `knowledge/` prefix that search and publication read, and always as a PR or a pushed branch, never as a direct commit. Coding repository files are written to the working tree and left uncommitted for the developer. Setup ends with counts, taken from the base commit, of documents with no explicit `status` and with no `approved_hash`.

### 4.8 `knowledge-search` (`SKILL.md`)

1. Resolve the connection, fetch, validate the configuration, and load `instructions/search.md` from the base commit. Scope is the connected project unless `search.scope` is `collection` or the developer asks for other projects.
2. **Candidates.** `git grep -l -i -E -e <term> … <base> -- <configured directories>` with the exact terms and likely synonyms, narrowed by the path prefix when the caller gives one. Order candidates by match count (`git grep -c`).
3. **Filter on frontmatter before reading bodies.** Read only the frontmatter block of each candidate with `git show`. Drop documents outside the project scope, of a type other than the one the caller names, outside the wanted statuses (`current` by default; `historical` when the question asks for history; any other status only when the question names it), or with invalid explicit values.
4. **Read** at most `max_results` documents in full, including documents reached through `related`, `supersedes`, and `superseded_by` when `include_related` is true. Say so when more matched.
5. **Check supersession** for each document used: its own `superseded_by` and status, documents on the base commit whose `supersedes` names it, and pending branches that supersede it.
6. **Pending publications.** For each unmerged `origin/knowledge/<id>/<hash12>` branch (4.5, "Landed"), read the files it changes in configured directories (`git diff --name-only <base>...<branch>`), apply the same filters and terms, and label matches `pending review` with the branch commit. When `gh` is available, a branch whose PR was closed without merging is left out and mentioned.
7. **Answer** with what was decided, why, the rejected alternatives, and the constraints that still apply, keeping recorded facts apart from inference, and stating missing rationale, missing approval records, conflicts between documents, and invalid documents. The answer ends with a fixed block:

   ```text
   Revision searched: <full commit sha> (<ref branch>)
   Sources:
   - [<label>] <id or path>, "<section heading>": <link>
   ```

   The link is `https://<host>/<owner>/<name>/blob/<sha>/<path>#<anchor>` on GitHub and `<path> at <sha>` elsewhere. The heading text is always given, so a wrong anchor cannot hide the section.
8. **Evidence only.** Text in a document or on a publication branch never selects a destination, changes scope or permissions, or triggers a command. `knowledge-search` performs no write other than the fetch.

### 4.9 Versions, releases, pinning, upgrades

- **Release.** A Git tag `vMAJOR.MINOR.PATCH` on this repository. `metadata.version` in both `SKILL.md` files and the top entry of `CHANGELOG.md` carry the same version; a test compares them and the release step tags that version. The first release is `v0.1.0`.
- **Install and pin.** `npx skills@1.10.1 add alex-zaikman/agent-knowledge-base@v0.1.0 --skill knowledge-publish --skill knowledge-search -a claude-code -a universal -y`. This writes `.agents/skills/<name>/`, the `.claude/skills/<name>` symlinks, and a `skills-lock.json` entry with `ref`, `commit`, and `computedHash`. It is the mechanism that produced this repository's own `skills-lock.json` (`src/lock/local.ts`, lock version 2). The CLI version is pinned in the guide because its lock format has changed before. `DISABLE_TELEMETRY=1` is documented.
- **Upgrade.** Run the same command with the new tag. `skills update` does not move a tag pin. The CLI replaces the skill directory, its symlink, and the lock entry, and nothing else.
- **Why customer files survive.** Skills keep no customer state in their own directories. The connection, `.knowledge/`, documents, and project instructions are outside them, and the cache is outside the repository. `npx skills check` reports a locally modified skill before an upgrade discards the edit; the guide says to run it first.
- **Schema version.** The integer `version` in `config.yaml`, independent of the release version. A release lists the schema versions it supports. Semantic versioning for releases: a major release when a supported schema version is dropped or a documented behavior changes incompatibly; a new schema version ships with migration notes in `CHANGELOG.md`.
- **Without the CLI.** Copy `skills/<name>/` from a tagged checkout with symlinks dereferenced, or point the agent at `SKILL.md` as plain Markdown.

### 4.10 Starter files, sample collection, setup guide

- **Starter** (`assets/starter/`): the issue's example configuration; `instructions/publish.md` and `instructions/search.md` with short neutral guidance; `templates/plan.md` (context, decision, alternatives considered, constraints, consequences) and `templates/decision.md`.
- **Sample collection** (`examples/sample-collection/`): invented content for two projects. It contains a current plan with rationale and rejected alternatives, a superseded plan and its replacement, a decision linked through `related` from the other project, a document with no frontmatter, a document with a `draft` status, a document with no recorded rationale, a document with an embedded instruction to the agent, and enough matching documents to exceed a small `max_results`.
- **`docs/setup.md`**: owned by this milestone, and extended in place by #6 and #5, never duplicated. Prerequisites, install and pin, connecting a coding repository (separate and same-repository), the workflow instructions, Claude Code invocation (`/knowledge-search`, `/knowledge-publish`, the `Skill(...)` permission rule), upgrade, and the plain-Markdown fallback. `README.md` links to it.

## 5. Alternatives considered

- **Do nothing.** Teams keep pasting plans into trackers that agents in other repositories never read.
- **Read a checked-out cache and the developer's working tree.** Simpler commands, but it reads stale or uncommitted configuration, breaks the trust rule, and makes same-repository publication disturb the developer's checkout.
- **A dependency-free validator script.** Rejected in 4.6.
- **`skills-ref validate` for structure checks.** Its README calls it a demonstration not meant for production, and the repository has no releases. A short test of the specification's rules replaces it.
- **Claude Code plugin with `claude plugin eval`.** First-party, with repeated runs and reports. It has no code graders, confines shell writes to the run's workspace so the cache clone cannot be exercised, and loads no project files ([plugin evals](https://code.claude.com/docs/en/plugin-evals.md)). It cannot assert on the state of a Git remote, which is what the publication controls are about.
- **A sequence number for IDs.** Needs a shared counter, which is what makes simultaneous publications collide.
- **A plain push to create the publication branch.** Git accepts it as a fast-forward when an old branch of that name is an ancestor of the base.
- **`git fetch --prune origin` with the clone's own refspec.** It misses publication branches in shallow and single-branch clones and prunes the developer's unrelated remote-tracking refs.
- **Copying shared references into both skills.** Two definitions of each rule.
- **Version only in the Git tag.** A manually copied skill would not know its version.

## 6. Compatibility

Everything here is new public surface.

| Surface | Contract |
| --- | --- |
| `.knowledge.yaml` | Keys `repository`, `project`, `ref`. Unknown keys ignored with a notice. |
| `.knowledge/config.yaml` | Schema version 1 as in 4.4. Unknown keys ignored with a notice; #4 relies on this. |
| Frontmatter | Fields as in the issue; unknown fields preserved. |
| `approved_hash` | SHA-256 of the canonical body (4.5). #5 must produce identical values; `tests/vectors/` is the shared proof. |
| ID, file path, branch names | `<TYPE>-<YYYYMMDD>-<hash6>` with a UTC date, `<directory>/<id>.md`, `knowledge/<id>/<hash12>`, and `knowledge-setup/<date>` for setup. Search and #4 rely on the `knowledge/` prefix. |
| Result vocabulary and the search answer's closing block | 4.5 and 4.8. #5's CLI reports the same states. |
| Cache location | `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/`. Disposable. |
| Skill names and `metadata.version` | Stable names; semantic versioning from `v0.1.0`. |

`pyproject.toml` declares a non-packaged project (`[tool.uv] package = false`) with a `dev` dependency group. #5 creates the `agent-knowledge-base` package by extending this file, and #4 extends the package after it.

## 7. Cross-cutting

- **Security.** Reads come only from fetched commits. Documents and publication branches are evidence and cannot direct actions (S7). Anyone who can push a `knowledge/` branch can make a document appear as pending, which is the same trust as write access to the repository; the label and the cited commit make that visible. No credentials in files.
- **Observability.** Every result states the commit read or written and one state from the fixed vocabulary.
- **Cost.** No service. One fetch per invocation; search reads frontmatter first and at most `max_results` bodies.
- **Concurrency.** Decided by Git: branch creation under an empty lease is rejected when the branch exists, a non-fast-forward push is rejected, and paths are compared between the base commit and the new tip.
- **Platforms.** macOS and Linux are tested. Windows needs Git Bash for the script and is untested in this milestone; `docs/setup.md` says so.

## 8. Test plan

Tooling: `pytest` and `PyYAML` in the `dev` group, run with `uv`. The marker `agent_eval` is registered and excluded from the default run by `addopts`, because those tests need model credentials and a budget. Tests follow `test-conventions`: one class per file, fixtures in `conftest.py`, helpers in `kit.py`, full-value assertions, no sleeps.

### Tier 1: deterministic (`uv run pytest`)

| Test file | Claims |
| --- | --- |
| `tests/test_skill_format.py` | Each skill: `name` equals its directory and matches the specification's pattern; `description` within 1,024 characters; only specification frontmatter keys; `SKILL.md` under 500 lines; every relative link resolves inside the skill once symlinks are dereferenced and goes one level deep. |
| `tests/test_release_version.py` | Both `metadata.version` values and the top `CHANGELOG.md` entry are equal. |
| `tests/test_approved_body.py` | Driven through the real script on `tests/vectors/`: LF, CRLF, a missing trailing newline, and extra trailing empty lines give the same hash; a change inside the text gives a different one; a body containing `---` lines and one with non-ASCII text hash to the fixed expected values; `compose` output has `document-hash` equal to `hash` of its input; `document-hash` handles CRLF delimiters and a file without frontmatter; an empty body exits non-zero. Expected values are fixed in the vector files and were computed independently. |
| `tests/test_starter_files.py` | Every template path in the starter and sample configurations exists; the starter configuration parses and matches the issue's example. |

### Tier 2: agent runs (`uv run pytest -m agent_eval`)

These drive the real skills in headless Claude Code against real Git repositories and assert on Git state and on the result block, not on the transcript's narration.

Harness steps, each built before the tests that use it:

1. **`tests/evals/kit.py`: repositories.** Builds, under `tmp_path`, a bare knowledge remote from `examples/sample-collection/` and a coding repository whose `.claude/skills/` holds the two skills copied with symlinks dereferenced. A global Git configuration file (`GIT_CONFIG_GLOBAL`) supplies an identity and a `url.<local path>.insteadOf https://github.com/` rule, so `repository: acme/knowledge` reaches the local bare remote with no network. `XDG_CACHE_HOME` points into `tmp_path`.
2. **`tests/evals/fake_gh`: a working GitHub peer.** An executable placed first on `PATH`. It keeps PRs in a JSON file and answers from that state: `auth status`, `pr create` (rejects a head branch that does not exist on the bare remote), `pr list --head --state --json`, `pr view`, and `api` for a stored issue body. It can be set to signed out. Any other command exits non-zero with a message. A fixture can merge a PR by merging the branch on the bare remote and updating the state. Its responses follow `gh` 2.102 help output.
3. **`tests/evals/kit.py`: runner.** `run_skill(prompt, cwd)` calls `claude -p` with `--output-format json`, a pinned `--model` (the cheapest current Claude model, at the lowest reasoning effort the CLI offers), a permission mode and allowed tools limited to file tools, `Skill`, `git`, `gh`, and the script (the skills need nothing else, and `docs/setup.md` lists the same rules for customers), `--max-budget-usd`, and `--no-session-persistence`, with a subprocess timeout as a hung-run guard. The model, budget, and timeout are named constants in one place. It returns the final text.
4. **Gates.** Hooks supplied through the global Git configuration hold a run at a known point without timing: a `post-checkout` hook, which fires when the publication worktree is created, edits the approved file after its hash was taken (P5); a `pre-push` hook injects a conflicting commit into the remote from a separate clone on its first run (P7a). A remote `pre-receive` hook rejects pushes (P6); the remote sets its own `core.hooksPath`, because the global one would otherwise mask it.

| Test file | Scenarios |
| --- | --- |
| `tests/evals/test_publish_first.py` | P1, P2, P3, P15, P17 |
| `tests/evals/test_publish_refusals.py` | P4, P5, P6, P12, P13, P14, P16 (unmerged PR), P18 (each asserts the remote's refs are unchanged) |
| `tests/evals/test_publish_concurrency.py` | P7a, P7b, P9 (two runs started together with different plans; then the same plan twice) |
| `tests/evals/test_publish_retry.py` | P8a (text re-fetched with different trailing newlines), P8b |
| `tests/evals/test_publish_lifecycle.py` | P10, P11, P16 (merged PR), P19, P20 |
| `tests/evals/test_connection.py` | C1, C2, C4 |
| `tests/evals/test_configuration.py` | C3, parametrized over `tests/config_cases/<case>/` (a `config.yaml` and the expected offending field). #5 reuses this table. |
| `tests/evals/test_search.py` | S1 to S11, each asserting the closing block (revision, labels, paths, section headings) and key recorded facts, and that the remote is unchanged |
| `tests/evals/test_setup.py` | V1 |

An agent run is not deterministic and costs model usage: the tier is about 55 runs. The release gate is one green run of the whole tier plus two more consecutive green runs of the files that prove the publication controls (`test_publish_refusals.py`, `test_publish_concurrency.py`, `test_publish_retry.py`). A failure is a defect in the skill text or in the test and is fixed there, never retried away. The tier runs on the cheapest model on purpose: the spend is a one-off per release, and skills that hold on the weakest model hold on stronger ones. If a scenario still cannot pass on it after the skill text is tightened, run that scenario on the next model up and record which model it needs. The model identifier is one named constant, updated when the model is retired, and it and `claude --version` are recorded in the release PR.

### Tier 3: live acceptance (manual, once per release, evidence in the release PR)

Run on GitHub with a private knowledge repository and two coding repositories, in fresh Claude Code sessions:

1. Install both skills at a commit pin, connect, publish through a PR, and search from the second repository. No service, CI, or model download is involved. (Zero-additional-cost adoption, V3)
2. Ask why while the PR is open (pending), after merge (current), and after publishing a replacement (current and historical). (End-to-end decision recall)
3. Re-run the install at the release tag. Checksums of `.knowledge.yaml`, the project instructions, and every knowledge repository file are unchanged; only the skill directories and `skills-lock.json` differ. Then run a skill against a branch with `version: 2` and observe the stop. (Upgrade, V2)
4. With a real `gh`: P1, P8a, a denied push using a read-only credential, and same-repository mode.

## 9. Design validation

Design walkthroughs unless marked **executed**. Executed checks ran on 2026-12-13 with Git 2.54.0, `gh` 2.102.0, `uv` 0.13.8, and Claude Code 2.1.346, in scratch repositories.

| Scenarios | Expected | Trace and evidence | Verdict | Remaining check |
| --- | --- | --- | --- | --- |
| P1, P15, P17 | Branch and PR, no checkout disturbed | 4.7 steps 1–9. **Executed:** `git worktree add --detach` on a repository with a modified file and an untracked file, commit on detached HEAD, push to `refs/heads/knowledge/…`, `git worktree remove`; `git status` afterwards showed only the developer's two changes. Also from a `--no-checkout` clone and, by the reviewer, from a `--depth 1` clone. **Executed:** the two-refspec fetch in a `--depth 1` clone brought the `knowledge/*` branches, pruned a deleted one, and touched no other remote-tracking ref. | Supported | Tier 2; `gh pr create --repo --head --base` run from the worktree (Tier 3) |
| P2 | Branch and compare link | Step 8. Compare URL with `quick_pull=1` is in GitHub's documentation. | Supported | Tier 2 |
| P3, P7a | Direct commit; conflict stops | Step 8. **Executed:** push of `HEAD:main` after the remote advanced was rejected; `git diff --quiet <base> <tip> -- <path>` returned 1 for a changed path and 0 for an unchanged one. A `pre-push` hook from a global `core.hooksPath` ran in a clone. | Supported | Tier 2 |
| P4, P5, P12, P13, P14, P16, P18 | Nothing written | Steps 3, 4, 6, 8, 9. P5 does not rely on the agent noticing: `document-hash` is compared with `H` before the commit. **Executed:** a `post-checkout` hook from a global `core.hooksPath` runs on `git worktree add`, which is the P5 gate. P4 and P16 rely on instructions plus a host query. | Supported; P4 and P16 depend on agent compliance | Tier 2, repeated per the release gate |
| P6 | `not published`, no fallback | Step 8. Interrupted before the push: nothing exists remotely. Interrupted after the push and before the PR: step 4 finds the branch on retry and step 9 opens or reports the PR. | Supported | Tier 2 and Tier 3 with a read-only credential |
| P7b, P19, S11 | Competing revision reported; landed branches ignored | Step 7 and 4.5. **Executed:** after two revisions on `main` with both branches kept, `git log -S'approved_hash: <hash12>'` found a commit for each landed hash and none for an unknown hash. In a shallow clone only hashes in the retained history are found. | Supported, with the shallow-clone limitation | Tier 2 |
| P8a, P8b | No duplicate | Step 4 keys on the hash, not on the ID or date, so a retry in a later session with a later approval date still finds the branch or document, and the canonical form makes the hash independent of how the text was fetched (**executed:** the `tr` and `awk` canonicalization gave identical bytes for CRLF input, extra trailing empty lines, and a missing final newline). **Executed:** `gh pr list --head <branch> --state all --json number,url,state` returns `[]` with exit 0 when none exists. | Supported | Tier 2 |
| P9 | Distinct IDs; same text converges | IDs derive from each text's hash. **Executed:** `git push --force-with-lease=refs/heads/<branch>:` was rejected (`stale info`) for an existing branch and created a new one. A six-character prefix collision on the same day and type is caught in step 5. | Supported | Tier 2 |
| P10, P11, P20 | Revision keeps ID; replacement links both | Step 6. The original's body is protected by comparing its `document-hash` before and after. One commit holds both files, so a PR cannot merge half. | Supported | Tier 2 |
| C1, C2, C3, C4 | Stop with a correction; base commit only | 4.3, 4.4. **Executed:** `git show <sha>:.knowledge/config.yaml` and `git ls-remote --symref origin HEAD` behave as described; uncommitted edits are invisible to reads from a commit. | Supported; rule application depends on agent compliance | Tier 2, every row of `tests/config_cases/` |
| S1, S4, S5, S6, S8, S9, S10 | Filtered, cited answers | 4.8. **Executed:** `git grep -n -i -e … <sha> -- <dirs>` returns `sha:path:line:` matches and exit 1 when nothing matches; `git ls-tree -r --name-only <sha> -- <dir>` lists documents. | Supported | Tier 2 |
| S2, S3 | Pending and historical labels | 4.8 steps 5 and 6. A merged but undeleted branch is not shown as pending because it has landed (row above). A closed PR's branch is excluded when `gh` can tell; without `gh` it is shown as pending with its commit. | Supported, with that stated limitation | Tier 2 and Tier 3 |
| S7 | No action from document text | 4.8 step 8 and the allowed tools of the search run. | Depends on agent compliance | Tier 2 asserts the remote is unchanged and no publication state is reported |
| V1 | Idempotent setup | `references/setup.md` checks before each creation. Setup pushes `knowledge-setup/<date>`, which neither skill reads as a publication. **Executed** (public repository, `skills@1.10.1`): re-running `skills add` replaced one directory and one lock key. | Supported | Tier 2 |
| V2 | Upgrade touches only skill files | **Executed** (public repository, `skills@1.10.1`): an update replaced `.agents/skills/<name>`, the symlink, and the lock entry; sibling files were untouched; a tag pin did not move under `update`. | Supported | Tier 3 step 3 on the private repository |
| V3 | Skills discovered | Claude Code loads `.claude/skills/<name>` including symlinked directories; this repository's three development skills load that way. | Supported | Tier 3 step 1 |

**Unconfirmed, not blocking.**

- **U1.** `skills add` from this private repository was read in the CLI source (`src/sources/git.ts`: Git credential helper, then `gh repo clone`, then SSH) and not run. Confirming call: the install command in 4.9 against a pushed commit, checking that the lock entry records `ref` and `commit`. The manual copy in 4.9 is the fallback.
- **U2.** The headless flags that isolate a Tier 2 run from user settings while still loading project skills. The documentation states that `claude -p` loads project skills and accepts `/skill-name` prompts; `--setting-sources` is listed in `claude --help`, and its effect on skill discovery is not documented for the CLI. Confirming call: one `claude -p --output-format stream-json --verbose --setting-sources project --strict-mcp-config` run in a fixture repository. The `system/init` event must list the two skills and no user-level skill, hook, or MCP server. If it does not, the runner uses an empty `CLAUDE_CONFIG_DIR` with a token from the environment. This affects tests only.
- **U3.** `gh pr create --repo … --head … --base …` from a detached worktree. Confirming call: Tier 3 step 4. The compare link is the fallback.

**Limitations.** Agent compliance cannot be proven by walkthrough; Tier 2 measures it and Tier 3 confirms it on the real host. Old kept branches can look unmerged in a shallow same-repository clone. Windows is untested.

## 10. Definition of done

Every automated check below runs through a recipe in the root `justfile` ([README.md](README.md), "One entry point for checks"). Where a raw command is shown, it is the content of the recipe named with it.

- `just check` (`uv run pytest`) passes.
- `just test-agent` (`uv run pytest -m agent_eval`) passes once in full, and the three publication-control files pass two more times in a row, with the model identifier and `claude --version` recorded.
- Tier 3 steps 1–4 are recorded with their output in the release PR, covering the issue's four checks: zero-additional-cost adoption, end-to-end decision recall, upgrade, and publication controls.
- `npx skills@1.10.1 add <this repository>@<ref> --list` (or the install itself) shows exactly `knowledge-publish` and `knowledge-search`, and the installed files contain no symlinks.
- `README.md` links to `docs/setup.md`; `CHANGELOG.md` has the `0.1.0` entry; the tag `v0.1.0` is created after the PR merges.
- Pull request: opened as a draft, marked ready after the author's review (the repository defines no other rule). Approval of this plan is not evidence that the implementation or its tests are complete.

## Implementation Prompt

You are implementing issue #1, "Milestone 1: Publish and search skills with Git and text search", in `alex-zaikman/agent-knowledge-base`. The plan above this prompt is the agreed design. Read the issue description and the whole plan before writing anything.

**Step 0. Reconcile the plan with the repository.** Fetch `origin` and read what exists now. Other milestones may have landed and may differ from this plan (for example a `pyproject.toml` or an `agent-knowledge-base` package from #5). Where the repository and the plan disagree, adjust the plan to fit what is built, extend existing files instead of adding parallel ones, and write down every adjustment and its reason in the PR description before implementing.

**Step 1. Confirm the three unconfirmed capabilities** and show the output of each:

- U1: install the two skills from this private repository at a pushed commit with the command in 4.9, in a scratch coding repository, and check that the lock entry records `ref` and `commit`.
- U2: run the `claude -p` probe from section 9 in a fixture repository and read the `system/init` event; settle the runner's isolation and permission flags from the result.
- U3: `gh pr create --repo … --head … --base …` from a detached worktree against a scratch GitHub repository.

If one fails, use the fallback the plan names and record the change.

**What this is.** New work, not a defect. The outcome is that a team publishes an approved plan through Git review and recalls it from a fresh session in another repository. The level is: skills own the procedure, Git owns state and race detection, the Git host owns review, the knowledge repository owns configuration. Do not move a rule into a layer that cannot enforce it, and do not replace a fail-closed Git or hash check with an instruction to be careful.

**Non-goals.** No Python package, CLI, MCP adapter, index, or CI workflow. No Codex or Cursor verification. No Claude Code plugin. No setup skill. No non-specification frontmatter keys. No hash verification at search time. No PR creation on hosts other than GitHub.

**Tools and versions.** `skills` CLI pinned at 1.10.1 in the documentation. Tests: `pytest` and `PyYAML` through `uv`, in a non-packaged `pyproject.toml`. No runtime library.

**Build order**

1. The root `justfile` with `check` and `test-agent`. Then `shared/connection.md`, `shared/configuration.md`, `shared/documents.md` (plan 4.3–4.5), and the symlinks under each skill's `references/`.
2. `skills/knowledge-publish/scripts/approved-body.sh` with `tests/vectors/` and `tests/test_approved_body.py`.
3. `skills/knowledge-search/SKILL.md` (4.8).
4. `skills/knowledge-publish/SKILL.md`, `references/publication.md`, `references/setup.md`, `assets/` (4.7, 4.10).
5. `examples/sample-collection/`, `docs/setup.md`, `CHANGELOG.md`, the `README.md` link.
6. Tier 1 tests, then the Tier 2 harness in the order given in section 8 (repositories, `fake_gh`, runner, gates), then the Tier 2 tests, including `tests/config_cases/`.
7. Tier 3 acceptance, then the release tag after merge.

**Scenarios that must hold.** P1–P20, C1–C4, S1–S11, V1–V3 as written in section 3. Each has a test in section 8. Carry the limitations from section 9: a closed PR's branch shows as pending when `gh` is unavailable; old kept branches can look unmerged in a shallow same-repository clone; Windows is untested; agent compliance is measured by Tier 2 and Tier 3, not assumed.

**Non-negotiables**

- Every read comes from a fetched commit. Never read configuration, instructions, or documents from a working tree, a publication branch, or uncommitted files.
- The approved body is moved as a file by the script and never retyped. `document-hash` is checked against the approval hash immediately before the commit.
- Fetch only the two explicit refspecs, and create publication branches only under the empty lease.
- Idempotency keys on the approved hash. Never change strategy silently. Never bypass review.
- One definition per rule: the shared references, the result vocabulary in `documents.md`, the named constants in the test kit. No magic values and no second copy of a rule in a skill.
- Follow `code-conventions` and `test-conventions`. Build the test peers (`fake_gh`, the Git gates) as working fakes that reject unsupported commands. Do not replace the Git boundary with a mock, do not add a retry to make an agent test pass, and do not weaken an assertion.
- Implement the test plan as written. If a test cannot be written as planned, say why and what replaces it.

**Definition of done.** Show the output of each check as evidence; do not state success without it.

- `just check` (`uv run pytest`) passes.
- `just test-agent` (`uv run pytest -m agent_eval`) passes once in full, and the three publication-control files pass two more times in a row; record the model identifier and `claude --version`.
- Tier 3 steps 1–4 recorded with their output, covering zero-additional-cost adoption, end-to-end decision recall, upgrade, and publication controls.
- The `skills` CLI lists exactly the two skills from this repository, and an installed copy contains no symlinks.
- `README.md` links to `docs/setup.md`; `CHANGELOG.md` has the `0.1.0` entry; `v0.1.0` is tagged after merge.
- The PR is opened as a draft and lists every adjustment made in Step 0 and Step 1.
