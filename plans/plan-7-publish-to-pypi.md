# Plan: #7 — Publish the package to PyPI as agent-knowledge-base

> **Changed by #1.** The package exists from milestone 1, so the name can be held on PyPI as soon as the repository is public; it no longer waits for #5. Dependencies are `pydantic`, `pydantic-settings`, `ruamel.yaml`, and `markdown-it-py`. The install commands that must change to PyPI are in `README.md`, `docs/setup.md`, both `SKILL.md` files, and `scaffold.py`; `tests/test_release_version.py` checks that they pin the release. See [README.md](README.md#engine-first).

> **Blocked until #3 and #4 land** (owner's decision of 2026-12-16, [README.md](README.md#lancedb-is-the-search-engine)). The first PyPI release carries LanceDB search, with `lancedb` and `fastembed` among its base dependencies.

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

Facts about PyPI, uv, and `just` below were read in their documentation on 2026-12-14. Nothing here has been run.

## 1. Problem

**Intended outcome.** A person installs the command-line tool with `pip install agent-knowledge-base` or `uv tool install agent-knowledge-base`. Every release tag publishes the matching version to PyPI, with no token stored anywhere.

**Constraints.**

- The package and its metadata belong to #5. This issue adds only the release path.
- One `vX.Y.Z` tag covers the skills, the schema, the package, and the workflow. The tag, the package version, the skills' `metadata.version`, and the top `CHANGELOG.md` entry must be equal. #1's `tests/test_release_version.py` compares the files, and this plan extends it to take the tag.
- A published version cannot be replaced. The checks therefore run before the upload, and a failed check uploads nothing.
- The name is not protected until the first real upload. A pending trusted publisher "does not create a project or reserve a project's name until it is actually used to publish" ([PyPI: creating a project through OIDC](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)).

**Level.** New work, small. One workflow file, two recipes, and two paragraphs of documentation. The release rule has one home, #1's `tests/test_release_version.py`. This plan extends that test to compare a tag passed in the environment, and the workflow calls it through a recipe. The rule is not restated in YAML or in the `justfile`.

## 2. Goals and non-goals

**Goals**

1. A release workflow that publishes to PyPI when a `vX.Y.Z` tag is pushed.
2. Publication through PyPI trusted publishing, in a GitHub environment that needs the maintainer's approval.
3. A rehearsal on TestPyPI before the first real release.
4. The name `agent-knowledge-base` held on PyPI by a real upload.
5. Install instructions that lead with PyPI.

**Non-goals**

- npm, a container image, Homebrew, or conda.
- Renaming the package. [README.md](README.md) already sets the names and #5 creates the package under them.
- Changing how skills are versioned or installed (#1).
- Making the repository public. This issue waits for it.
- Signing or attestations beyond what the publish step does by default.
- Automating the changelog or the version bump.

## 3. Scenarios

- **S1 Release.** Given the maintainer pushes tag `v0.2.0` on a commit whose package version is `0.2.0`, when they approve the job, then PyPI has `agent-knowledge-base 0.2.0` with a wheel and a source distribution, and `uv tool install agent-knowledge-base` on a clean machine installs it.
- **S2 Version mismatch.** Given a tag `v0.2.1` on a commit whose package version is `0.2.0`, when the workflow runs, then the build job fails naming both versions, the publish job does not start, and nothing is uploaded.
- **S3 Failing checks.** Given a tagged commit on which `just ci` fails, then nothing is uploaded.
- **S4 Not approved.** Given a pushed tag, when the maintainer does not approve the environment, then nothing is uploaded.
- **S5 Tag re-pushed.** Given a version that is already on PyPI, when its tag is pushed again, then the upload is refused by PyPI, the job fails, and the published files are unchanged.
- **S6 Rehearsal.** Given a manual run of the workflow with the target `testpypi`, then the built files are uploaded to TestPyPI and install from there.
- **S7 Fresh install runs.** Given the published wheel installed with no repository checkout, when a person runs `agent-knowledge-base --version` and `agent-knowledge-base init` in an empty Git repository, then the version prints and the starter files are created, which proves the wheel carries them.
- **S8 `uvx`.** Given the published package, `uvx agent-knowledge-base --version` prints the version with no other argument.
- **Unchanged.** Installing from a Git tag keeps working and stays documented for pinning an unreleased commit.

## 4. Approach

### 4.1 Recipes

Two recipes join the root `justfile`, beside #5's `build`:

- `just build` exists from #5: it builds the wheel and the source distribution into `dist/`.
- `just release-check TAG` is new: one pytest call that runs the release-version test with `RELEASE_TAG` set to `TAG`. The test fails unless the tag is `v` followed by the package version, and its message names both.
- `just publish INDEX` is new: `uv publish` for `pypi`, and `uv publish --publish-url https://test.pypi.org/legacy/` for `testpypi`. `uv publish` needs no credentials when it runs under a trusted publisher ([uv: building and publishing a package](https://docs.astral.sh/uv/guides/package/)).

### 4.2 Workflow

`.github/workflows/release.yml`, triggered by a pushed tag matching `v*` and by `workflow_dispatch` with one input, `index`, whose only accepted value is `testpypi`.

1. **Job `build`**, `permissions: contents: read`. Check out the tag, install `uv` and `just`, run `just ci`, `just release-check <tag>` (tag runs only), and `just build`. Upload `dist/` as a workflow artifact.
2. **Job `publish`**, `needs: build`, `environment: pypi` for a tag run or `testpypi` for a manual run, `permissions: id-token: write` set at job level. Download the artifact and run `just publish <index>`. It checks out the tagged commit only to read the `justfile`; it builds nothing, so what is uploaded is what was checked.

PyPI's documentation says the `id-token: write` permission "must" be set and recommends the job level, and calls a GitHub environment "optional, but strongly encouraged" ([PyPI: using a publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/)). The two-job split keeps the write-capable token away from the job that installs dependencies and runs tests.

All third-party actions are pinned by commit SHA.

### 4.3 One-time setup, done by the owner

The implementer asks the owner to do each of these, because they change the owner's accounts:

1. On pypi.org, add a pending trusted publisher: project `agent-knowledge-base`, this repository, workflow `release.yml`, environment `pypi`. Do the same on test.pypi.org with environment `testpypi`.
2. In the repository settings, create the environments `pypi` and `testpypi`, with the owner as required reviewer on `pypi`.
3. Approve the first release run. That first upload is what creates the project and holds the name.

### 4.4 Order of the first release

1. Rehearse: run the workflow by hand with `testpypi`, then `uv tool install --index https://test.pypi.org/simple/ agent-knowledge-base` on a clean machine. Dependencies may be missing from TestPyPI; if the install fails for that reason, install the downloaded wheel file directly and record that.
2. Release: push the tag of the current release. If #5's release tag already exists, publish that version with a manual tag re-push only if its commit contains this workflow; otherwise make a patch release.
3. Verify S1, S7, and S8 from PyPI.

### 4.5 Documentation

- The install step of `docs/setup.md` (from #5, which writes no `docs/distribution.md`): PyPI becomes the first install instruction. The Git-tag install stays, described as the way to pin an unreleased commit.
- `README.md` "Get started" and `docs/setup.md`: the install line for the command-line tool, if #6 and #5 mention one, points at PyPI. One home for the command; the others link.
- `CONTRIBUTING.md`, if #6 created it, and otherwise `docs/setup.md`: a "Releasing" paragraph with the steps: bump the version and changelog in one pull request, merge, tag, approve the job.

## 5. Alternatives considered

- **Do nothing.** Installs stay tied to Git URLs, which need Git on the machine and give no `uvx` shortcut.
- **A stored API token.** Works, but it is a long-lived secret that trusted publishing removes.
- **`pypa/gh-action-pypi-publish`.** PyPI's documentation recommends it and it would work. `uv publish` is used because `uv` already builds the package and the upload then stays a `just` recipe that can be read and run in one place. If `uv publish` fails under the trusted publisher in rehearsal, switch to the action and record why.
- **Publish on every merge to main.** No approval step, and versions would have to be generated.
- **Publish a placeholder now to hold the name.** Holds the name earlier, but puts an empty package in front of users. Rejected; the name is held by the first real release, and #5 can be released as soon as it merges.

## 6. Compatibility

- New public surface: the PyPI project `agent-knowledge-base`. Versions follow the repository's tags.
- No change to the package, the command, the skills, or any file format.
- Installing from a Git tag is unchanged.

## 7. Cross-cutting

- **Security.** No stored secret. The publishing identity is the pair of this repository's `release.yml` and the `pypi` environment, and the environment needs the owner's approval. The publish job runs no project code beyond the recipe.
- **Cost.** GitHub Actions minutes for one run per release.
- **Concurrency.** Two runs for the same tag cannot both publish: PyPI refuses a second upload of the same file.
- **Failure after a partial upload.** If the wheel uploads and the source distribution fails, re-running the job uploads the missing file and PyPI refuses the duplicate. Use `uv publish`'s option to skip files that already exist only on a re-run, and confirm its current name in `uv publish --help` first.

## 8. Test plan

Publishing cannot be tested without publishing, so the automated tests cover the gate and the live checks cover the rest.

| Scenario | Check |
| --- | --- |
| S2 | A test runs `just release-check` with a matching and a non-matching tag in a scratch copy of the repository and asserts pass and fail with both versions in the message |
| Static | `just workflow-check` (`actionlint`) passes on `release.yml`; a test asserts the workflow runs only `just` recipes |
| S6 | Live: the TestPyPI rehearsal |
| S1, S7, S8 | Live: the first release, then a clean-machine install |
| S3, S4, S5 | Live, on TestPyPI: a run on a commit with a failing check; a run left unapproved, then cancelled; a second run for an uploaded version |

## 9. Design validation

Walkthroughs only. Nothing was executed.

| Scenario | Trace | Verdict | Still needed |
| --- | --- | --- | --- |
| S1 | Tag push, build job, approval, publish job with OIDC | Supported by PyPI's and uv's documentation | Live |
| S2, S3 | `release-check` and `ci` run in the build job, and `publish` needs `build` | Supported | Test and live |
| S4 | Environment protection holds the job | Supported by GitHub's environment rules | Live |
| S5 | PyPI refuses a file name it has seen | Supported | Live on TestPyPI |
| S6 | Manual run with the `testpypi` environment and publish URL | Supported; TestPyPI needs its own publisher entry | Live |
| S7 | #5's wheel carries the starter files through `force-include` | Depends on #5 as built | Live |
| S8 | The distribution name equals the command name | Supported | Live |

**Unconfirmed, not blocking.** Whether `uv publish` picks up the trusted publisher with no flag in the current uv release, and the exact flag for skipping existing files. Both are confirmed in the rehearsal, and the fallback is the PyPI publish action.

## 10. Definition of done

Every command below is a `just` recipe that this milestone adds to the root `justfile` ([README.md](README.md), "One entry point for checks"). Run the recipe.

- `just ci` passes, including the `release-check` test and `workflow-check`.
- The TestPyPI rehearsal run is linked, with the install output.
- The first PyPI release run is linked. On a clean machine, `pip install agent-knowledge-base`, `uv tool install agent-knowledge-base`, and `uvx agent-knowledge-base --version` are shown with their output, and the version equals the tag.
- `agent-knowledge-base init` from the installed wheel creates the starter files in an empty repository.
- A mismatched tag is shown failing with nothing uploaded.
- The install step of `docs/setup.md` leads with PyPI, and each command in it was run as written.
- The issue's "Done when" boxes are ticked, each with its evidence.

Pull request: opened as a draft, marked ready after the author's review.

## Implementation Prompt

You are implementing issue #7, "Publish the package to PyPI as agent-knowledge-base", in `alex-zaikman/agent-knowledge-base`. The plan above is the agreed design. Read the issue, [README.md](README.md) in this directory, and the whole plan first.

**Step 1. Review the plan against the repository as it is now.** Fetch `origin` and read the default branch. Confirm that the repository is public and that #5 has landed: the package exists under the names in README.md, and the `justfile` has `ci` and `build`. If either is missing, stop and say so. Read how #5 built the version check, the install step of `docs/setup.md`, the missing-extra message, `scripts/install-check.sh`, and the CI workflow. Adjust the plan where the repository differs, and write down what you changed and why in the pull request description before implementing.

**Step 2. Re-read the current documentation** for PyPI trusted publishing and `uv publish`, since the facts in the plan date from 2026-12-14. Confirm the permission, the environment setting, the TestPyPI URL, and the `uv publish` flags you will use.

**What this is.** A release path, not a feature. The outcome is a tag that publishes a matching version with no stored secret and the owner's approval. Keep the version rule in its one home, #1's test, and keep every command in the `justfile`. Do not restate checks in YAML.

**Non-goals.** No npm, container, Homebrew, or conda. No renaming. No change to skill versioning. No stored token. No placeholder upload. No changelog or version automation.

**Ask the owner before each of these**, because they change the owner's accounts: adding the trusted publishers on pypi.org and test.pypi.org, creating the `pypi` and `testpypi` environments, pushing a release tag, and approving a release run. You cannot do the PyPI steps yourself; give the owner the exact values from plan 4.3.

**Build order.** The `release-check` and `publish` recipes and the test for `release-check`. Then `release.yml`. Then the owner's one-time setup. Then the TestPyPI rehearsal, the failure checks on TestPyPI, and the first release. Then the documentation.

**Scenarios to keep true.** S1 to S8 in section 3. All are unproven until run. `uv publish` under a trusted publisher is unconfirmed; if it fails in rehearsal, use `pypa/gh-action-pypi-publish` in the publish job and record why.

**Non-negotiables.** One source of truth for the version rule and for every command. A failed check uploads nothing. The publish job builds nothing. Actions pinned by commit SHA. No secret in the repository or its settings.

**Definition of done.** Section 10, each item shown with its output or a link to the run. Do not state success without it.
