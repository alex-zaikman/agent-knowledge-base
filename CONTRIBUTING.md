# Contributing

Thank you for helping. One person maintains this project, so replies are
best effort.

## What helps

- Reports of something that does not work as the [setup guide](docs/setup.md)
  or the [reference](docs/reference.md) says.
- Corrections to the documents.
- Comments on the open [issues](https://github.com/alex-zaikman/agent-knowledge-base/issues).

## Report a problem or propose a change

Open an issue. Say what you ran, what you expected, and what happened. Add the
version (`agent-knowledge-base --version`), your agent host, and the command's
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

Larger changes start from a plan in [plans/](plans/README.md). Each plan ends
with the prompt that implements it.

## Development

You need Git, Python 3.11 or later, [uv](https://docs.astral.sh/uv/), and
[just](https://just.systems/). Every check is a recipe in the
[justfile](justfile), and CI runs the same recipes.

```sh
just check        # lint, format check, and deterministic tests, under a minute
just ci           # what CI runs: check, build, and lint the workflows and the doc links
just diagrams     # after changing a diagram in the README: draw its picture again (needs Node.js)
just test-model   # search with the real embedding model; downloads it once
just test-agent   # paid tests that run a real agent; needs the Claude Code CLI
```

Code and tests follow the `code-conventions` and `test-conventions` skills, and
`plan-issue` turns an issue into a plan. They come from
[alex-zaikman/skills](https://github.com/alex-zaikman/skills) and are
committed under `.agents/skills/`, so a clone already has them.
[skills-lock.json](skills-lock.json) pins them.

```sh
npx skills@1.10.1 install    # restore them from skills-lock.json
npx skills@1.10.1 update -p  # move the project's copies forward
```

## Releasing

One `vMAJOR.MINOR.PATCH` tag covers the package, both skills, and the index
workflow. Only the maintainer releases.

1. In one pull request, set the new version in `pyproject.toml`, both skills'
   `metadata.version`, and every install command, and turn the changelog's
   "Unreleased" into that version. `just check` fails until they all agree.
2. Merge it, then push the tag on that commit: `git tag -a vX.Y.Z -m "agent-knowledge-base X.Y.Z" && git push origin vX.Y.Z`.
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
