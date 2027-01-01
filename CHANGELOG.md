[![](assets/mark.svg) Takdiff](README.md) / [Contributing](CONTRIBUTING.md) · [Artwork](assets/README.md) · **Changelog** · [Security](SECURITY.md)

# Changelog

One version covers everything in this repository: the package, both skills,
and the index workflow. Releases are Git tags `vMAJOR.MINOR.PATCH`. Before
1.0.0, a minor release can change a documented behavior incompatibly, and its
entry names what breaks.

## 0.7.0

- **Breaking change** — Independent decision approval is now opt-in. To keep
  the previous policy, set `publish.require_independent_approval: true` in
  `.knowledge/config.yaml` on the default branch before upgrading. The verifier
  uses the base policy even when a pull request changes that setting.
- The publishing skill still asks you to confirm the exact text. Publication
  and CI check the decision source and full text hash in both modes.
  [Update the CLI and workflow together](docs/setup.md#require-independent-approval).

## 0.6.1

- The [README](README.md) and PyPI project page now show both the decision
  workflow and the search diagram. Both fit narrow screens without viewer controls.
- The [guides](docs/setup.md) use Takdiff illustrations and shared navigation.
  The [usage guide](docs/usage.md) links each illustration to its prompts.

## 0.6.0

- **Breaking change** — The GitHub repository, Python distribution, import
  package, command and MCP server now use `takdiff`. Install the new package
  separately. Releases through 0.5.0 remain under `agent-knowledge-base`.
- Update reusable workflow callers to `alex-zaikman/takdiff` and rename
  `AKB_*` variables to `TAKDIFF_*`. The local cache and the `takdiff-index`
  artifact start fresh. [Upgrade instructions](docs/setup.md#upgrade-to-takdiff)
  cover existing installations.
- The README and guides use the new [Takdiff artwork](assets/README.md).

## 0.5.0

- **Breaking change** — Publishing a decision now requires an independently
  reviewed entry for its exact source in `.knowledge/approvals.yaml` on
  the default branch. Existing installations must install the new workflow
  and [protect the branch](docs/setup.md#4-publish-a-first-decision).
- Plan-derived decisions preserve the approved Constraints section without
  storing the plan. Standalone decisions require approval of the entire text.
- The publish skill uses a temporary input outside the working repository.
  The search skill checks applicable decisions before implementation and review.

## 0.4.1

- The index workflow installs its toolkit when a knowledge repository pins it
  by a release tag. Release tags are annotated, and the workflow passed the
  tag object to `uv`, which accepts only a commit, so every index build
  failed and no prebuilt index was published. Search was unaffected: a
  machine without a prebuilt index builds its own.

## 0.4.0

agent-knowledge-base keeps the decisions a team approved: what was chosen,
what was rejected, and what must stay true. Whole plans and reference
documents are document types the installing user turns on.

This release breaks existing installations and migrates nothing.

| Surface | What breaks |
| --- | --- |
| Default document types | A knowledge repository whose configuration has no `documents` key stops reading `plans/` and `docs/`, with no notice. The default is `decision` in `decisions/`. To keep reading them, define the types under `documents`. |
| Both skills | They publish and read decisions. Publishing a whole plan or a reference document needs the `plan` or `doc` type in the knowledge repository's configuration, and a request that names the type. |
| Installed instructions and starter files | A repository set up with an earlier release keeps its old "Knowledge base" section, templates, and guidance until its maintainer replaces them. `init` never overwrites a file. |
| `repository: .` in a connection | Refused by every command except `build`, which the index workflow runs in a checkout of the knowledge repository. A connection that names the working repository in any other form is refused too. The documents move to a repository of their own. |
| `approved-text issue` and `approved-text pull` | Removed. `approved-text file` reads the text from a file, and with `--json` it prints `file` and `approved_hash` only. |
| `examples/` | Removed. |

Not broken: a configuration that names its own types, published documents,
the configuration schema, the index format, the labels, and the closing block
of a search answer.

What it does:

- The publish skill takes an approved plan, drafts its decision in the
  sections the template names, shows the exact text once, and publishes it on
  the developer's yes. The text reaches the command in a temporary file
  outside the working repository.
- The starter configuration defines `decision` alone, and the decision
  template names Context, Decision, Alternatives considered, Constraints, and
  Consequences. `init --with-plans` and `init --with-docs` also define the
  `plan` and `doc` types.
- A document type is on when the configuration defines it. A type that is off
  is refused by `publish` and is not searched, listed, or shown.
- A publication is matched within its type, so a ticket can have a decision
  and, where plans are on, its plan.
- The installed instructions tie a search to what a change does: one search
  before a change that alters behavior others rely on, one listing before
  implementing an approved plan, and none for a change that leaves behavior
  as it is.
- The search skill reads a decision whole and, of any other type, the
  sections a search matched. The search output names each document's type.
- A required field or a template section that does not apply is recorded as
  `n/a` when the developer says so.

Supported configuration schema versions: 1.

Earlier releases, 0.1.0 to 0.3.2, are described on the
[GitHub releases page](https://github.com/alex-zaikman/takdiff/releases).
