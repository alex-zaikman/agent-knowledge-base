# Setup guide

Install the command and the two skills, connect your repositories, and keep
them up to date. A first setup takes about ten minutes.

**On this page**

1. [Before you start](#before-you-start)
2. [Install](#1-install)
3. [Set up the knowledge repository](#2-set-up-the-knowledge-repository)
4. [Connect a coding repository](#3-connect-a-coding-repository)
5. [Publish and search](#4-publish-and-search)
6. [Make it yours](#make-it-yours)
7. [Permissions in Claude Code](#permissions-in-claude-code)
8. [Use the command without an agent](#use-the-command-without-an-agent)
9. [Upgrade](#upgrade)
10. [Troubleshooting](#troubleshooting)

## Before you start

| You need | Why |
| --- | --- |
| Git | Everything is stored and reviewed in Git. |
| Python 3.11 to 3.14, and [uv](https://docs.astral.sh/uv/) | To install the `agent-knowledge-base` command. It takes about 470 MB with its search engine, LanceDB, and the model runtime. |
| A coding agent that loads [Agent Skills](https://agentskills.io/specification) | To use the two skills. [Hosts](hosts.md) records what was checked on Codex, Claude Code, and Cursor. |
| A Git repository for the knowledge | A separate private repository, or the coding repository itself. |
| *Optional:* the [GitHub CLI](https://cli.github.com/) (`gh`), signed in | Opens the pull request, reads a plan from an issue, and downloads the search index your CI published. Without it, you get a branch and a link to open the pull request yourself, and the first search builds the index on your machine. |

There is no service to run. The first search downloads the embedding model,
`sentence-transformers/all-MiniLM-L6-v2` (90 MB), into the Hugging Face cache and puts a search index in
the cache directory: the one [your CI published](#publish-the-search-index-from-ci) when there is one, else
one it builds. Later searches embed only the documents that changed. `agent-knowledge-base build` does both
ahead of time, for example in a container image or before going offline. An agent that speaks MCP but loads
no skills can search through the optional [MCP server](mcp.md), which also loads the search engine once
and so saves about a second on every search after the first.

> [!NOTE]
> macOS on Apple silicon and Linux are tested. Intel macOS is not supported: LanceDB publishes no package
> for it. Windows is not supported: the index lock uses `fcntl`. The skills use only the
> standard skill fields; [Hosts](hosts.md) records each host that was checked.

## 1. Install

Install the command once on each machine:

```sh
uv tool install "agent-knowledge-base==0.3.2"
```

Check that it works:

```sh
agent-knowledge-base --version
```

Other ways to install the same release:

| To | Run |
| --- | --- |
| Add the [MCP server](mcp.md) | `uv tool install --force "agent-knowledge-base[mcp]==0.3.2"` |
| Install with pip, in an environment you manage | `pip install "agent-knowledge-base==0.3.2"` |
| Install a commit that is not released | `uv tool install --force "agent-knowledge-base @ git+https://github.com/alex-zaikman/agent-knowledge-base@<commit ID>"` |

The package is on [PyPI](https://pypi.org/project/agent-knowledge-base/), so no credential is needed to install.

The skills are installed per coding repository, in [step 3](#3-connect-a-coding-repository).

> [!TIP]
> Pin the command and the skills to the same release tag. They are released
> together and tested together.

## 2. Set up the knowledge repository

In a checkout of the repository that will hold the knowledge:

```sh
agent-knowledge-base init
```

This creates:

```text
.knowledge/
  config.yaml              rules the command checks
  instructions/
    publish.md             your wording and emphasis for publishing
    search.md              your wording and emphasis for answers
  templates/
    plan.md                the sections a plan must have
    decision.md            the sections a decision must have
.github/workflows/
  knowledge.yml            builds and publishes the search index on every push
plans/  decisions/  docs/  where documents are stored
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

### Publish the search index from CI

`.github/workflows/knowledge.yml` calls this project's reusable workflow at
the release you installed. On every push to the default branch it brings the
index up to that commit, starting from the one it published last, uploads it
as the workflow artifact `agent-knowledge-base-index`, and deletes all but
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
use a published index and why.

On another CI system, run `agent-knowledge-base build --json` in a checkout
of the knowledge repository with `AKB_REPOSITORY=.`, and keep a zip of the
`directory` it prints. A reader installs that file with
`agent-knowledge-base build --from FILE`.

## 3. Connect a coding repository

At the root of the coding repository:

```sh
agent-knowledge-base init --repository your-org/your-knowledge --project your-app
```

```sh
DISABLE_TELEMETRY=1 npx skills@1.10.1 add alex-zaikman/agent-knowledge-base@v0.3.2 --skill knowledge-publish --skill knowledge-search -a claude-code -a universal -y
```

Together they add:

| File | Purpose |
| --- | --- |
| `.knowledge.yaml` | Names the knowledge repository and this project. |
| A "Knowledge base" section in `AGENTS.md` or `CLAUDE.md` | Tells the agent when to search and when to publish. Added once. |
| `.agents/skills/knowledge-publish/` and `knowledge-search/`, linked under `.claude/skills/` | The two skills. |
| `skills-lock.json` | The pin: the tag, the commit, and a hash of each skill. |

Commit all of them.

The connection file is short:

```yaml
repository: your-org/your-knowledge
project: your-app
ref: main        # optional; defaults to the knowledge repository's default branch
```

Many coding repositories can share one knowledge repository, each with its own
`project`.

<details>
<summary><b>Keep the plans in the coding repository itself</b></summary>

Use `--repository .` and run both `init` forms in the same repository.
`.knowledge/` then sits beside `.knowledge.yaml`.

The command still reads only fetched commits and writes through a temporary
worktree, so your checkout, your index, and your current branch are never
touched.

</details>

<details>
<summary><b>Install the skills without the <code>skills</code> CLI</b></summary>

Copy `skills/knowledge-publish/` and `skills/knowledge-search/` from a checkout
of the release tag into `.claude/skills/`.

</details>

## 4. Publish and search

Ask the agent in plain words:

```text
/knowledge-publish plan.md is final and approved, publish it for issue https://github.com/your-org/your-app/issues/42
```

```text
/knowledge-search why are failed status notifications not retried?
```

Claude Code also picks the skills on its own from their descriptions.

A publication pushes a branch `knowledge/<id>/<hash>` and opens a pull request.
Until you merge it, search labels the plan `pending review`. The result always
names one of these states:

| State | Meaning |
| --- | --- |
| `pending review` | The pull request is open. |
| `branch pushed, no pull request` | The branch is pushed. Open the pull request from the link. |
| `published` | Committed to the ref branch. Only with `publish.strategy: direct_commit`. |
| `already published` | This exact text was published before. Nothing was created. |
| `not published` | Nothing was written. The reason follows. |

Publishing the same text again never creates a second branch or pull request.

### What counts as approved

The skill publishes only when one of these is true:

- You said, in the same conversation, that this text is final and is to be
  published.
- Your project instructions name an approval event, such as a merged planning
  pull request, and the request names that event. The command then checks the
  merge on GitHub and refuses a pull request that is not merged.

Otherwise it publishes nothing and asks you to confirm. A text marked as a
draft, or one with open questions or placeholders, is never published. A
section you approved with body `n/a` records that the section does not apply.

When a required field such as `issue` or `source` does not apply, say to
record `n/a`. The agent never fills `n/a` on its own. When the text lacks a
template section, add the heading yourself, use `n/a` as the body if the
section does not apply, and approve the text again.

### When the agent uses the skills

`init` adds these moments to the coding repository's agent instructions.
Change them if your workflow differs.

| Moment | What the agent does |
| --- | --- |
| Before planning an issue | Searches prior decisions and lists the constraints that apply. |
| After a plan is final and published to the tracker | Passes the approved plan and its issue URL to `knowledge-publish`. |
| Before implementing | Retrieves the approved revision and checks for a later decision that replaced it. |
| During pull request review | Compares the change with the agreed design and cites the reasoning behind a disputed choice. |

### Change or retire a published document

| You want to | Do this |
| --- | --- |
| Amend a plan, same outcome | Publish the new text and say which plan it revises. The file keeps its path and ID. |
| Replace a plan, new outcome | Publish the new text and say which plan it replaces. The old one becomes `superseded` and points to the new one. |
| Retire a plan with no replacement | Edit its `status` to `deprecated` in the knowledge repository, in an ordinary pull request. Search then lists it only when asked for history. |

Never edit the body of a published plan by hand: its recorded hash would no
longer match the text.

## Make it yours

Everything under `.knowledge/` is yours to edit.

| To change | Edit |
| --- | --- |
| Document types, required fields, statuses, publication strategy, search defaults | `.knowledge/config.yaml` ([reference](reference.md#configuration)) |
| Directories, sub-folders, and file names of documents | `directory` and `path` per type in `.knowledge/config.yaml` ([file layout](reference.md#file-layout)) |
| The sections a plan or decision must have | `.knowledge/templates/` |
| Wording, language, and emphasis | `.knowledge/instructions/publish.md` and `search.md` |
| Who can write or merge | Your repository's permissions and branch protection |

The instruction files shape how the agent writes. They cannot relax a rule,
define what counts as approved, or change where a publication goes.

## Permissions in Claude Code

The skills run one program. To let them run without a prompt for each call,
add this to `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["Skill(knowledge-search)", "Bash(agent-knowledge-base *)"],
    "ask": ["Skill(knowledge-publish)"]
  }
}
```

The skills need no general `git` or `gh` permission. The `ask` rule makes
Claude Code prompt before every publication. Remove it if you publish
automatically after an approval event.

The command uses the Git credentials already in your environment and stores
none. A sandboxed or cloud agent needs a credential that can read the
knowledge repository to search, and one that can push to publish.

## Use the command without an agent

A script or a CI job can call the command directly. Every command has
`--help`, and `search`, `list`, `approved-text`, and `publish` print JSON with
`--json`. [examples/](../examples/README.md) has a script and a custom skill
that publish a merged planning pull request.

**Find and read**

```sh
agent-knowledge-base list
```

```sh
agent-knowledge-base search "why are status notifications not retried" --brief
```

```sh
agent-knowledge-base show PLAN-20261214-90b758
```

`list` shows every document, one line each. `--brief` gives the same short
form for a search; without it, the output also carries the source lines and
guidance an agent needs to write a cited answer.

**Prepare a machine**, such as a container image or a CI runner, so that its
first search downloads and embeds nothing:

```sh
agent-knowledge-base build
```

**Publish**, in two steps:

```sh
agent-knowledge-base approved-text file plan.md
```

```sh
agent-knowledge-base publish plan.md --type plan --approved-hash <hash> --source https://github.com/your-org/your-app/issues/42
```

The first step prints the hash and the second command, filled in. The starter
configuration requires an issue for a plan: give an issue URL as the source,
or add `--issue`.

> [!WARNING]
> Called directly, the command trusts the caller that the text was approved.
> It still guarantees that the published body is exactly the text whose hash
> you gave, that who, when, and where are recorded, and that your review
> strategy is never bypassed.

### Environment variables

Every connection setting can come from the environment, which suits CI and
containers. No `.knowledge.yaml` is needed when both of the first two are set.

```sh
export AKB_REPOSITORY=your-org/your-knowledge
export AKB_PROJECT=your-app
agent-knowledge-base search "why are status notifications not retried"
```

The [reference](reference.md#environment-variables) lists all of them. To see
what is in effect and where each value comes from:

```sh
agent-knowledge-base config
```

## Upgrade

1. Install the command again with the new version:

   ```sh
   uv tool install --force "agent-knowledge-base==<new version>"
   ```

2. In each coding repository, check for skills you edited locally:

   ```sh
   npx skills@1.10.1 check
   ```

   An upgrade replaces the skill directories. Move any local edit into
   `.knowledge/instructions/` or your project instructions first.

3. Run the skills install command from [step 3](#3-connect-a-coding-repository)
   with the new tag. `skills update` does not move a tag pin.

4. In the knowledge repository, move the tag in `.github/workflows/knowledge.yml`
   to the new one. Until you do, a release that changes the search engine,
   the model, or the index format builds its index locally on each machine.
   The [changelog](../CHANGELOG.md) names those releases.

An upgrade replaces the command, the two skill directories, and their entries
in `skills-lock.json`. It never rewrites your connection file, `.knowledge/`,
your documents, or your project instructions.

The configuration has its own version, the `version` number in
`.knowledge/config.yaml`. The [changelog](../CHANGELOG.md) lists the versions
each release supports. A command that meets a version it does not support
stops and says which versions it does.

## Troubleshooting

| You see | What to do |
| --- | --- |
| `This repository is not connected: .knowledge.yaml is missing` | Run `agent-knowledge-base init --repository … --project …` at the root of the coding repository. |
| `Every word of the question is too short or too common` | Add the subject of the question, or pass the identifier with `--term`. |
| `agent-knowledge-base: command not found`, from you or the agent | Install the command ([step 1](#1-install)) and check that `~/.local/bin` is on your `PATH`. |
| `Configuration error: <field>: …` | Fix the named field in `.knowledge/config.yaml` on the knowledge repository's branch. The message includes a suggested correction. |
| `… has no default branch` | The knowledge repository is empty. Push a first commit, or set `ref` in `.knowledge.yaml`. |
| You are not sure which repository, branch, or rule is in effect | Run `agent-knowledge-base config`. It shows every value and whether it comes from a file or an environment variable. |
| The fetch fails | Check that your Git credentials can read the knowledge repository. The command never answers from an older copy. |
| `the text changed after it was approved` | The file no longer matches the hash that was approved. Approve the text as it is now and publish again. |
| `The text lacks the template's sections: …` | Add the missing sections yourself and approve the text again. Use `n/a` as the body of a section that does not apply. The agent never adds them. |
| `The configuration requires issue …` | Give the issue, or say to record `n/a`. |
| `The source … already has … published document(s)` | Say whether the text amends one of them or replaces it. The command then needs `--revises` or `--supersedes`. |
| `branch pushed, no pull request` | `gh` is missing or not signed in. Open the pull request from the link in the result. |
| A plan you merged still shows as `pending review` | Check that the pull request was merged into the branch that `.knowledge.yaml` reads. |
| `No index is published for this repository yet` | The search built its index locally, which is correct and slower. To publish one, merge `.github/workflows/knowledge.yml` in the knowledge repository and let it run once. |
| `The published index was not used: …` | The reason follows. Without `gh` or a login, install it and run `gh auth login`. `it was built with another …` means the workflow and this machine run different releases: move the tag in the workflow, or upgrade the command. |

The command keeps a disposable clone of a separate knowledge repository and
its search index in `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/`.
Deleting it is safe.
