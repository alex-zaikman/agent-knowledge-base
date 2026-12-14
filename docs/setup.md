# Setup

How to install the command and the two skills, connect a coding repository to
a knowledge repository, and upgrade later.

- `knowledge-publish` saves an approved plan through your Git review.
- `knowledge-search` finds what was decided and why, and cites the approved
  revision.

Both skills are thin. The `agent-knowledge-base` command does the exact work:
fetching, validating the configuration, hashing the approved text, committing,
pushing, and opening the pull request. The agent decides only what a program
cannot: whether a text is approved, what it is, and how to answer a question.

## What you need

- Git and Python 3.11 or later. [uv](https://docs.astral.sh/uv/) is the
  simplest way to install the command.
- A coding agent that loads [Agent Skills](https://agentskills.io/specification).
- A Git repository to hold the knowledge. It can be a separate private
  repository or the coding repository itself.
- Optional: the [GitHub CLI](https://cli.github.com/) (`gh`), signed in. It
  opens pull requests and reads a plan from an issue. Without it, a
  publication is pushed as a branch and you get a link to open the pull
  request yourself.

There is no service to run, no CI job, and no model to download.

macOS and Linux are tested. Windows is untested. Verified on Claude Code. The
skills use only the frontmatter fields of the Agent Skills specification, so
other hosts can load them, but they are not verified there yet.

## Install and pin

Install the command once on each machine, pinned to a release tag:

```sh
uv tool install "agent-knowledge-base @ git+https://github.com/alex-zaikman/agent-knowledge-base@v0.1.0"
```

Install the skills in the coding repository, pinned to the same tag:

```sh
DISABLE_TELEMETRY=1 npx skills@1.10.1 add alex-zaikman/agent-knowledge-base@v0.1.0 --skill knowledge-publish --skill knowledge-search -a claude-code -a universal -y
```

The second command writes `.agents/skills/knowledge-publish/` and
`.agents/skills/knowledge-search/`, links them under `.claude/skills/`, and
records the release in `skills-lock.json`. Commit all three. The lock file is
the pin: it holds the tag, the commit, and a hash of each skill. The `skills`
CLI version is pinned in the command because its lock file format has changed
between versions.

Without the `skills` CLI, copy `skills/knowledge-publish/` and
`skills/knowledge-search/` from a checkout of the release tag into
`.claude/skills/`.

## Set up the knowledge repository

In a checkout of the repository that will hold the knowledge:

```sh
agent-knowledge-base init
```

It adds `.knowledge/` with a configuration, short editorial instructions, and
templates for a plan and a decision, and creates the document directories. It
commits nothing: review the files and merge them through your usual review.

Run it again at any time. It never overwrites a file. It lists each file as
`created` or `kept`, names the ones that differ from the starter, and reports
how many existing documents have no explicit status or no approval record.
Search labels those as having no approval record.

Everything under `.knowledge/` is yours to edit:

| To change | Edit |
| --- | --- |
| Rules the command checks: document types, required metadata, lifecycle, publication strategy, search defaults | `.knowledge/config.yaml` ([reference](reference.md#configuration)) |
| The sections a plan or decision must have | `.knowledge/templates/` |
| Wording, language, and emphasis | `.knowledge/instructions/publish.md` and `search.md` |
| Who can write or merge | Your repository's permissions and branch protection |

Anyone who can read the knowledge repository can read all of it. Teams with
different access needs use separate knowledge repositories. The project
filter only narrows relevance.

[examples/sample-collection](../examples/sample-collection) is a complete
knowledge repository with invented content, for trying things out.

## Connect a coding repository

At the root of the coding repository:

```sh
agent-knowledge-base init --repository your-org/your-knowledge-repository --project your-project
```

It writes `.knowledge.yaml`, adds a short "Knowledge base" section to
`AGENTS.md` or `CLAUDE.md` once, and says whether the skills are installed.
You can also ask the agent: `/knowledge-publish connect this repository`.

```yaml
repository: your-org/your-knowledge-repository
project: your-project
ref: main        # optional; defaults to the knowledge repository's default branch
```

Many coding repositories can share one knowledge repository, each with its
own `project`.

**Same-repository mode.** With `--repository .` the plans live in the coding
repository itself, and `.knowledge/` sits beside `.knowledge.yaml`. The
command still reads only fetched commits and writes through a temporary
worktree, so your checkout, index, and current branch are never touched.

The command uses the Git credentials already in your environment and stores
none. A sandboxed or cloud agent needs a read-scoped credential for search
and a write-scoped one for publication.

For a separate knowledge repository, the command keeps a clone without
checked out files in `${XDG_CACHE_HOME:-$HOME/.cache}/agent-knowledge-base/`.
It is disposable.

## Tell the agent when to use the skills

`init` adds these moments to the coding repository's agent instructions.
Choose others if your workflow differs. The skills do not change.

| Moment | What to do |
| --- | --- |
| Before planning an issue | Search prior decisions and list the constraints that apply. |
| After a plan is finalized and published to the tracker | Pass the approved plan and its issue URL to `knowledge-publish`. |
| Before implementing | Retrieve the approved revision and check for a superseding decision. The plan may still be awaiting merge. |
| During pull request review | Compare the change with the agreed design and cite the reasoning behind a disputed choice. |

If publication must happen after an event, such as a merged planning pull
request, name that event in the coding repository's instructions. The command
checks the merge on the host and refuses a pull request that is not merged.

## Using the skills in Claude Code

```text
/knowledge-search why are failed status notifications not retried?
/knowledge-publish plans/draft.md is final and approved, publish it for issue https://github.com/your-org/your-project/issues/42
```

Claude Code also selects the skills on its own from their descriptions.

### Permissions

The skills run one program. To let them run without a prompt for each call,
allow it in `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["Skill(knowledge-search)", "Bash(agent-knowledge-base *)"],
    "ask": ["Skill(knowledge-publish)"]
  }
}
```

The skills need no general `git` or `gh` permission. The `ask` rule makes
Claude Code prompt before every publication. Remove it for automated
publication after an approval event.

## Using the command directly

A script or a CI job can call the command without an agent:

```sh
agent-knowledge-base search --term nats --json
agent-knowledge-base approved-text file plan.md
agent-knowledge-base publish plan.md --type plan --approved-hash <hash> --source <url>
```

The caller supplies the approval. The command guarantees that the published
body is byte for byte the text whose hash the caller stated, that the record
of who, when, and where is written, and that the configured strategy is never
bypassed. Whether the approval is real rests on the caller.

## What a publication looks like

A publication pushes a branch `knowledge/<id>/<hash>` and opens a pull
request. Until you merge it, search labels the plan `pending review`. The
result always says which state it is in:

| State | Meaning |
| --- | --- |
| `pending review` | The pull request is open. |
| `branch pushed, no pull request` | The branch is pushed. Open the pull request from the link. |
| `published` | Committed to the ref branch. Only with `publish.strategy: direct_commit`. |
| `already published` | This exact text was published before. Nothing was created. |
| `not published` | Nothing was written. The reason follows. |

Publishing the same text again never creates a second branch or pull request.
The command never switches strategy, bypasses review, or deletes a branch.

## Upgrade

1. Install the command again with the new tag (`uv tool install --force …`).
2. Run `npx skills@1.10.1 check`. It reports a skill you edited locally. An
   upgrade replaces the skill directories, so move such an edit into
   `.knowledge/instructions/` or your project instructions.
3. Run the skills install command again with the new tag. `skills update`
   does not move a tag pin.

An upgrade replaces the command, the two skill directories, their links, and
their entries in `skills-lock.json`. It touches nothing else. Your connection
file, `.knowledge/`, your documents, and your project instructions are never
rewritten: `init` only creates files that are missing.

The configuration has its own version, the integer `version` in
`.knowledge/config.yaml`. Each release lists the schema versions it supports
in the [changelog](../CHANGELOG.md). A command that meets a version it does
not support stops and names the versions it does.
