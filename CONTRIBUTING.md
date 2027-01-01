[![](assets/mark.svg) Takdiff](README.md) / **Contributing** · [Artwork](assets/README.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

# Contributing to Takdiff

<img align="right" width="20%" src="assets/avatars/drafting.jpg" alt="A drafter reviewing a plan.">

[Report a problem](#report-a-problem-or-propose-a-change), [run the checks](#development),
or [prepare a pull request](#pull-requests). For documentation changes,
follow the [artwork and writing guide](assets/README.md).

One person maintains Takdiff, so replies are best effort.

## What helps

- Reports of something that does not work as the [setup guide](docs/setup.md)
  or the [reference](docs/reference.md) says.
- Corrections to the documents.
- Comments on the open [issues](https://github.com/alex-zaikman/takdiff/issues).

## Report a problem or propose a change

Open an issue. Say what you ran, what you expected, and what happened. Add the
version (`takdiff --version`), your agent host, and the command's
full output when there is one.

Report a vulnerability privately, as [SECURITY.md](SECURITY.md) says, and never
in a public issue.

## Pull requests

- Open an issue first for anything larger than a small fix.
- Branch from `main`. Keep one concern per pull request.
- Open it as a draft, and mark it ready when the checks pass.
- Start the commit subject with a type and a colon, as the history does:
  `feat:`, `fix:`, `docs:`, `test:`, `build:`, `ci:`.
- The maintainer reviews and merges.

A larger change starts from a plan in its issue. No plan, draft, or notes
file is saved in this repository.

## Development

You need Git, Python 3.11 or later, [uv](https://docs.astral.sh/uv/), and
[just](https://just.systems/). Every check is a recipe in the
[justfile](justfile), and CI runs the same recipes.

```sh
just check        # lint, format check, and the deterministic tests
just ci           # what CI runs: check, build, and lint the workflows and the documents
just test-model   # search with the real embedding model; downloads it once
just test-agent   # paid tests that run a real agent; needs the Claude Code CLI
```

`just ci` never runs a paid recipe. `just docs-check`, which it includes,
checks relative Markdown links and rejects root `plans/` and `examples/` folders.

All four `just ci` jobs must pass before merging into `main`. If you change the
matrix or job names, update the required checks in GitHub too.

The [weekly dependency audit](.github/workflows/audit.yml) runs `just audit`
separately. Findings fail the audit and leave pull requests unblocked.

Edit the [workflow](docs/images/how-it-works.svg) and [search](docs/images/search.svg)
diagrams directly as SVG. Check the labels at phone width and keep the
Markdown alt text in sync with the steps.

Every clone includes the development skills from
[alex-zaikman/skills](https://github.com/alex-zaikman/skills) in
[`.agents/skills/`](.agents/skills/). Claude Code uses the links in
`.claude/skills/`. [skills-lock.json](skills-lock.json) pins each skill.
Use `plan-issue` to plan a change, `code-conventions` and `test-conventions`
to implement it, and `pr-review` to review the pull request.

The [weekly workflow](.github/workflows/update-skills.yml) runs every Monday
at 07:37 UTC and can also run manually. When the skills change, it opens or
updates one pull request. Review the changes and select **Approve workflows
to run** to start CI.

You can also restore or update the skills locally with Node.js 24 and npm.

```sh
npx skills@1.10.1 install -a claude-code -a universal -y  # restore the pinned skills and links
just update-skills                                       # also pick up new skills
```

### The paid tests

`just test-agent` runs the two skills in a real agent session and costs money
on each run. It is a one-off spend per release.

- The tests use the cheapest current Claude model at the lowest reasoning
  effort. `tests/kit.py` names both. A skill that holds there holds on a
  stronger model.
- A scenario that cannot pass on that model is run on the next one up, and
  the plan in its issue records which model it needs.

## Releasing

One `vMAJOR.MINOR.PATCH` tag covers the package, both skills, and the index
workflow. Only the maintainer releases.

1. In one pull request, set the new version in `pyproject.toml`, both skills'
   `metadata.version`, and every install command, and make that version the
   first entry of the changelog. `just check` fails until they all agree.
2. Merge it, then push the tag on that commit: `git tag -a vX.Y.Z -m "takdiff X.Y.Z" && git push origin vX.Y.Z`.
3. The [release workflow](.github/workflows/release.yml) runs `just ci`, refuses
   a tag that does not name the package version, and waits for approval in the
   `pypi` environment. Approve it, and it uploads the files it checked.

To rehearse, start the workflow by hand: it uploads to TestPyPI and never to
PyPI. Publishing uses PyPI trusted publishing, so no token is stored anywhere.
A version that is on PyPI can never be replaced; fix a mistake with a new
patch release.

## License

Contributions are accepted under the [Apache License, Version 2.0](LICENSE), as
its section 5 states. There is no contributor license agreement and no
sign-off. Files need no license header. Third-party material keeps its own
license.
