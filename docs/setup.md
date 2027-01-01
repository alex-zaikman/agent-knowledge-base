[![](../assets/mark.svg) Takdiff](../README.md) / **Setup** · [Usage](usage.md) · [Search](search.md) · [Hosts](hosts.md) · [MCP](mcp.md) · [Reference](reference.md)

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="../assets/banners/blueprint.gif">
  <img alt="Takdiff. Record the decision. Cite it in the next change." src="../assets/banners/blueprint.jpg">
</picture>

# Setup guide

In about ten minutes, you’ll connect two Git repositories. Your team reviews
decisions in the **knowledge repository**. Your agent looks them up from
the **coding repository** where you work.

[Check the prerequisites](#before-you-start) or [upgrade an existing installation](#upgrade-to-takdiff).

1. [Install Takdiff](#1-install)
2. [Create a knowledge repository](#2-create-a-knowledge-repository)
3. [Connect a coding repository and install the skills](#3-connect-a-coding-repository)
4. [Publish a first decision](#4-publish-a-first-decision)
5. [See when your agent acts on its own](#5-the-moments)

**Customize** · [Revise a decision](#change-or-retire-a-decision) · [Document types](#turn-on-whole-plans-or-reference-documents) · [Templates](#change-the-template)

**Operations** · [CI index](#publish-the-search-index-from-ci) · [Claude Code permissions](#permissions-in-claude-code) · [Troubleshooting](#troubleshooting)

## Before you start

| You need | Why |
| --- | --- |
| Git | Everything is stored and reviewed in Git. |
| Python 3.11 to 3.14, and [uv](https://docs.astral.sh/uv/) | To install the `takdiff` command. It takes about 470 MB with its search engine, LanceDB, and the model runtime. |
| A coding agent that loads [Agent Skills](https://agentskills.io/specification) | To use the two skills. [Hosts](hosts.md) says where Codex, Claude Code, and Cursor find them. |
| A Git repository for the knowledge | A repository of its own, usually private. It is never the coding repository. |
| *Optional:* the [GitHub CLI](https://cli.github.com/) (`gh`), signed in | Opens the pull request and downloads the search index your CI published. Without it, you get a branch and a link to open the pull request yourself, and the first search builds the index on your machine. |

There is no service to run. The first search downloads the embedding model,
`sentence-transformers/all-MiniLM-L6-v2` (90 MB), into the Hugging Face cache
and puts a search index in the cache directory: the one
[your CI published](#publish-the-search-index-from-ci) when there is one, else
one it builds. Later searches embed only the documents that changed.
`takdiff build` does both ahead of time, for example in a
container image or before going offline.

> [!NOTE]
> macOS on Apple silicon and Linux are tested. Intel macOS is not supported:
> LanceDB publishes no package for it. Windows is not supported: the index
> lock uses `fcntl`.

## 1. Install

Install the command once on each machine:

```sh
uv tool install "takdiff==0.7.0"
```

Check that it works:

```sh
takdiff --version
```

Other ways to install the same release:

| To | Run |
| --- | --- |
| Add the [MCP server](mcp.md) | `uv tool install --force "takdiff[mcp]==0.7.0"` |
| Install with pip, in an environment you manage | `pip install "takdiff==0.7.0"` |
| Install a commit that is not released | `uv tool install --force "takdiff @ git+https://github.com/alex-zaikman/takdiff@<commit ID>"` |

Check [PyPI](https://pypi.org/project/takdiff/) for published versions.
For an unreleased version, use the commit install above. Install the skills
per coding repository in [step 3](#3-connect-a-coding-repository).

> [!TIP]
> Pin the command, the skills, and the index workflow to the same release
> tag. They are released together and tested together. To move to another
> release, run the same install commands with its version and update both
> the approval command and the index workflow in `.github/workflows/knowledge.yml`.

### Upgrade to Takdiff

**Update the workflow path now, even if you stay on 0.5.0.** In the knowledge
repository's `.github/workflows/knowledge.yml`, change the owner and repository
in the index job to `alex-zaikman/takdiff`. Keep your existing tag until you
upgrade. [GitHub Actions does not redirect reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#access-to-reusable-workflows).

When moving from `agent-knowledge-base` to Takdiff, keep `.knowledge.yaml`,
`.knowledge/`, and your documents in place.

1. Install `takdiff` as above. If you use the [MCP server](mcp.md), install
   the extra and update its [host configuration](hosts.md).
2. Rename every `AKB_*` variable to [`TAKDIFF_*`](reference.md#environment-variables)
   before running commands. Check the repository and project with `takdiff config`.
3. In `.github/workflows/knowledge.yml`, update the approval step and index
   job together. Keep your branch filters and permissions. The two lines are

   ```yaml
   run: uvx --no-config --from "takdiff==0.7.0" takdiff verify-approvals --base "$BASE"
   ```

   ```yaml
   uses: alex-zaikman/takdiff/.github/workflows/knowledge-index.yml@v0.7.0
   ```

4. Reinstall both skills using [step 3](#3-connect-a-coding-repository).
   Replace the old command in agent instructions, shell permissions, and
   scripts. Change Python imports from `agent_knowledge_base` to `takdiff`.
   `init` preserves existing instructions and workflows.

The first search uses a new cache and looks for the `takdiff-index` artifact.
It builds locally if the workflow has yet to run. After you verify the new
command, you can remove the old tool with `uv tool uninstall agent-knowledge-base`
if you installed it with uv.

## 2. Create a knowledge repository

In a checkout of the repository that will hold the decisions:

```sh
takdiff init
```

This creates:

```text
.knowledge/
  approvals.yaml           optional reviewer hashes by exact source URL
  config.yaml              rules the command checks
  instructions/
    publish.md             your wording and emphasis for publishing
    search.md              your wording and emphasis for answers
  templates/
    decision.md            the sections a decision must have
.github/workflows/
  knowledge.yml            checks decision approvals on PRs and builds the index on push
decisions/                 where decisions are stored
```

`init` commits nothing. Review the files, commit them, and merge them the way
you merge any change.

You can run `init` again at any time. It never overwrites a file. It lists
each file as `created` or `kept`, names the ones that differ from the starter,
and counts existing documents that have no status or no approval record.

> [!IMPORTANT]
> Anyone who can read the knowledge repository can read all of it. Teams with
> different access needs should use separate knowledge repositories. The
> project filter only narrows what a search returns.

## 3. Connect a coding repository

At the root of the coding repository:

```sh
takdiff init --repository your-org/your-knowledge --project your-app
```

```sh
DISABLE_TELEMETRY=1 npx skills@1.10.1 add alex-zaikman/takdiff@v0.7.0 --skill knowledge-publish --skill knowledge-search -a claude-code -a universal -y
```

Together they add:

| File | Purpose |
| --- | --- |
| `.knowledge.yaml` | Names the knowledge repository and this project. |
| A "Knowledge base" section in `AGENTS.md`, or in `CLAUDE.md` when only that file exists | [The moments](#5-the-moments). Added once. |
| `.agents/skills/knowledge-publish/` and `knowledge-search/`, linked under `.claude/skills/` | The two skills. |
| `skills-lock.json` | The pin: the tag, the commit, and a hash of each skill. |

Commit all of them.

The connection file is short:

```yaml
repository: your-org/your-knowledge
project: your-app
ref: main        # optional; defaults to the knowledge repository's default branch
```

`repository` is `owner/name` on GitHub or a Git URL. It names a repository of
its own: the coding repository itself is refused, however it is named. Many
coding repositories can share one knowledge repository, each with its own
`project`. The
[reference](reference.md#connection) lists the environment variables that set
the same values in CI.

<details>
<summary><b>Install the skills without the <code>skills</code> CLI</b></summary>

Copy `skills/knowledge-publish/` and `skills/knowledge-search/` from a checkout
of the release tag into `.claude/skills/`.

</details>

## 4. Publish a first decision

Confirming the exact text is enough by default. Takdiff always checks its
hash. To require a second approval, [enable independent review](#require-independent-approval)
before publishing.

> [!IMPORTANT]
> Takdiff 0.5 and 0.6 require a separate record. To preserve that policy when
> upgrading, set `publish.require_independent_approval: true` first.
> Update the publishing CLI and the knowledge workflow together. An older
> verifier will still reject decisions without a separate record.

Tell the agent:

```text
/knowledge-publish The plan in https://github.com/your-org/your-app/issues/42 is approved as final.
```

1. The agent reads the plan from the ticket, its description or a comment,
   and drafts the decision in the sections the
   [template](#change-the-template) names. When it cannot read the ticket, it
   asks you to paste the plan.
2. It shows you the exact text once. Say yes, ask for a change and see the
   text again, or say no.
3. On your yes, the command pushes a branch `knowledge/<id>/<hash>` in the
   knowledge repository and opens a pull request. The decision records the
   ticket's URL as its `source`.
4. Merge the pull request. Until then, search labels the decision
   `pending review`.

Then ask about it, in a fresh session:

```text
/knowledge-search Why are failed status notifications not retried?
```

Nothing is saved in the coding repository at any point: the plan stays in its
ticket, and the text travels to the command in a temporary file outside the
repository. [Day-to-day use](usage.md) has more prompts, and the
[reference](reference.md#publication-states) lists the states a publication
reports. Publishing the same text again never creates a second branch or pull
request.

### Require independent approval

In the knowledge repository, add this setting under the existing
`publish` section in `.knowledge/config.yaml` on the default branch.

```yaml
publish:
  require_independent_approval: true
```

Protect the knowledge repository's default branch. Require pull requests,
the **Verify decision approvals** check with an up-to-date base, and independent
code-owner review of `.knowledge/approvals.yaml`, `.knowledge/config.yaml`,
the workflow and the CODEOWNERS file itself. Dismiss stale reviews. Keep the
publishing identity out of the reviewer and bypass lists. Use the pull request
strategy. A workflow alone cannot prevent a direct push.

Existing installations must add the approval job from the generated
`.github/workflows/knowledge.yml` for the release they install. Run `init`
in a fresh directory to see it. Protect the rules before accepting publications.

A reviewer computes the hash from the original approved input independently
of the publishing agent. For a plan, run `takdiff approved-text
constraints FILE --hash-only` on the single approved `## Constraints` section. For a
standalone decision, run `takdiff approved-text file FILE` on
the complete final text. Files can live outside both repositories.

In a separate review, merge the applicable entry into
`.knowledge/approvals.yaml` on the default branch. Use one current entry
per exact source URL, including the comment fragment when applicable.
Replace the placeholders with the printed hashes.

```yaml
"https://github.com/your-org/your-app/issues/42":
  constraints_hash: "<hash of the approved constraints>"
"https://github.com/your-org/your-app/issues/57":
  decision_hash: "<hash of the standalone decision>"
```

Only the constraints are fixed for a plan. Review the remaining prose when
confirming the decision. A changed standalone text requires fresh approval.

## 5. The moments

`init --repository` adds a "Knowledge base" section to the coding
repository's agent instructions. Its text is
[workflow-instructions.md](../src/takdiff/workflow-instructions.md).
It names the four moments at which the agent uses the knowledge base without
being asked: before planning a change that alters behavior others rely on,
when you approve a plan, before implementing an approved plan, and when a
review disputes a design choice. It also says which changes need no search.

The section is yours once it is written. Edit it if your workflow differs;
`init` never adds it twice and never rewrites it.

## Change or retire a decision

| You want to | Do this |
| --- | --- |
| Amend a decision, same outcome | Publish the new text and say which decision it revises. The file keeps its path and ID. |
| Replace a decision, new outcome | Publish the new text and say which decision it replaces. The old one becomes `superseded` and points to the new one. |
| Retire a decision with no replacement | Edit its `status` to `deprecated` in the knowledge repository, in an ordinary pull request. Search then lists it only when asked for history. |

At the command line these are `publish --revises ID` and
`publish --supersedes ID`. Never edit the body of a published decision by
hand: its recorded hash would not match the text.

## Turn on whole plans or reference documents

A knowledge repository stores the document types its configuration defines.
The starter defines `decision` alone. Two more types are ready to turn on:

| Type | Keeps | Turn it on in a new knowledge repository |
| --- | --- | --- |
| `plan` | A whole plan, as written | `takdiff init --with-plans` |
| `doc` | A reference document, as written | `takdiff init --with-docs` |

In a knowledge repository that already has a configuration, add the type
under `documents` in `.knowledge/config.yaml` and merge the change:

```yaml
documents:
  decision:
    directory: decisions
    template: templates/decision.md
    required_metadata: [project, status]
  plan:
    directory: plans
    required_metadata: [project, issue, status]
  doc:
    directory: docs
```

The same key defines a type of your own; the
[reference](reference.md#configuration) has every field.

A type is on when the configuration on the ref branch defines it, and off
otherwise. Off means that no document of it is published, searched, listed,
or read, also when the repository holds files in its directory. A request to
publish a type that is off is refused, and the agent publishes nothing.

With a type on, the agent publishes a document of it only when you ask for
that type by name, such as "publish the whole plan", and after the same one
confirmation. The text is stored whole. In an answer, the agent reads a
decision whole, and of any other type only the sections a search matched.

## Change the template

Everything under `.knowledge/` is yours to edit.

| To change | Edit |
| --- | --- |
| The sections a decision must have | `.knowledge/templates/decision.md` |
| Document types, required fields, statuses, publication strategy, search defaults | `.knowledge/config.yaml` ([reference](reference.md#configuration)) |
| Directories, sub-folders, and file names of documents | `directory` and `path` per type in `.knowledge/config.yaml` ([file layout](reference.md#file-layout)) |
| Wording, language, and emphasis | `.knowledge/instructions/publish.md` and `search.md` |
| Who can write or merge | Your repository's permissions and branch protection |

A template names required sections by its level-two headings. A published
text must have each of them, and may have any others. A section that does not
apply keeps its heading with `n/a` as its body. To require nothing, remove
the type's `template` key: a type with no template accepts any text.

The instruction files shape how the agent writes. They cannot relax a rule,
define what counts as approved, or change where a publication goes.

## Publish the search index from CI

`.github/workflows/knowledge.yml` calls this project's reusable workflow at
the release you installed. On every push to the default branch it brings the
index up to that commit, starting from the one it published last, uploads it
as the workflow artifact `takdiff-index`, and deletes all but
the two newest. A machine with no index then downloads the newest one and
embeds only what changed since, instead of embedding every document.

| To check | Why |
| --- | --- |
| `branches: [main]` in the file names your default branch | Only an index built by a run on the default branch of the repository itself is ever used. One from another branch or a fork is ignored. |
| Each reader has `gh` signed in, or a token with "Actions: read" and "Metadata: read" on the knowledge repository | GitHub serves artifacts only to signed-in callers, also for a public repository. |
| The release tag in `uses:` matches the release your readers install | An index is used only by the engine, model, and index format that built it. A reader on another one builds locally and says which of them differs. |

The workflow takes no input and no secret. Its build job reads the repository
and its artifacts; a second job, which reads no content, may delete artifacts.
A private knowledge repository can call it, because this repository is
public. Skipping the workflow changes nothing but the time of a first search:
the result is the same either way, and every search says when it could not
use a published index and why. The [reference](reference.md#the-published-index)
says which index is trusted.

A reader can also start from an index file another build made:
`takdiff build --json` prints the index `directory`, and
`takdiff build --from FILE` installs a zip of it.

## Permissions in Claude Code

The search skill runs one program. To let it run without a prompt for each
call, add this to `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["Skill(knowledge-search)", "Bash(takdiff *)"]
  }
}
```

The publish skill runs the same program. It writes the confirmed text to
the path from `approved-text new`. The command reads and removes that input
with `publish --temporary` before contacting the knowledge repository.
Handed a link to a ticket, it reads the ticket with the tool your session
has for that tracker: for GitHub,
`gh issue view <number> --repo <owner>/<name> --comments`. Neither skill needs
any other `git` or `gh` permission.

The command uses the Git credentials already in your environment and stores
none. A sandboxed or cloud agent needs a credential that can read the
knowledge repository to search, and one that can push to publish.

## Troubleshooting

| You see | What to do |
| --- | --- |
| `This repository is not connected: no repository in .knowledge.yaml …` | Run `takdiff init --repository … --project …` at the root of the coding repository. |
| `repository: … names this repository itself …` | Name the knowledge repository as `owner/name` or as a Git URL. It is a repository of its own. |
| `… is not a configured document type` | The type is off in this knowledge repository. Use one of the types the message lists, or [turn the type on](#turn-on-whole-plans-or-reference-documents). |
| `Every word of the question is too short or too common` | Add the subject of the question, or pass the identifier with `--term`. |
| `takdiff: command not found`, from you or the agent | Install the command ([step 1](#1-install)) and check that `~/.local/bin` is on your `PATH`. |
| `Configuration error: <field>: …` | Fix the named field in `.knowledge/config.yaml` on the knowledge repository's branch. The message includes a suggested correction. |
| `… has no default branch` | The knowledge repository is empty. Push a first commit, or set `ref` in `.knowledge.yaml`. |
| You are not sure which repository, branch, or rule is in effect | Run `takdiff config`. It shows every value and whether it comes from a file or an environment variable. |
| The fetch fails | Check that your Git credentials can read the knowledge repository. The command never answers from an older copy. |
| `the text changed after it was approved` | The file does not match the hash it was published with. Confirm the text as it is and publish again. |
| `The text lacks the template's sections: …` | The agent shows you the text with those sections added. Confirm it, or say what belongs in them. `n/a` is the body of a section that does not apply. |
| `The configuration requires <field> for this document type …` | Give the value, or say to record `n/a`. The agent never fills one in on its own. |
| `The source … already has … published decision document(s)` | Say whether the text amends one of them or replaces it. The command then needs `--revises` or `--supersedes`. |
| `branch pushed, no pull request` | `gh` is missing or not signed in. Open the pull request from the link in the result. |
| A decision you merged still shows as `pending review` | Check that the pull request was merged into the branch that `.knowledge.yaml` reads. |
| `No index is published for this repository yet` | The search built its index locally, which is correct and slower. To publish one, merge `.github/workflows/knowledge.yml` in the knowledge repository and let it run once. |
| `The published index was not used: …` | The reason follows. Without `gh` or a login, install it and run `gh auth login`. `it was built with another …` means the workflow and this machine run different releases: move the tag in the workflow, or install the matching release. |

The command keeps a disposable clone of the knowledge repository and its
search index in `${XDG_CACHE_HOME:-$HOME/.cache}/takdiff/`.
Deleting it is safe.
