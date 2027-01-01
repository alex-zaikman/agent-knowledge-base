# Every check in this repository is defined here. Documents and CI call these recipes.

# Lint, format check, and the deterministic tests. No paid run.
check: lint format-check test

lint:
    uv run ruff check .

format-check:
    uv run ruff format --check .

# Deterministic tests, the MCP adapter's included, in parallel. Pass pytest arguments to narrow them.
test *args:
    uv run --all-extras pytest -n auto {{args}}

# Paid agent-run tests. Pass pytest arguments to narrow or parallelize, e.g. `just test-agent -n 4`.
test-agent *args:
    uv run --all-extras pytest -m agent_eval {{args}}

# Search with the real embedding model: retrieval quality and cold start. Downloads the model once.
test-model *args:
    uv run --all-extras pytest -m model {{args}}

# Write a generated knowledge repository's content, 1,000 documents unless told otherwise, into a new directory.
corpus directory *size:
    uv run python -m tests.corpus {{directory}} {{size}}

# The wheel and the source distribution.
build:
    uv build

workflow-check:
    uv run actionlint

# Every relative link in the Markdown resolves.
docs-check:
    scripts/check-docs.sh

# What CI runs.
ci: check build workflow-check docs-check

# Run separately from CI so new advisories don't block pull requests.
audit:
    uv audit --locked

# Refresh every shared development skill and create Claude Code links for new ones.
update-skills:
    DISABLE_TELEMETRY=1 npx --yes skills@1.10.1 add alex-zaikman/skills --skill '*' -a claude-code -a universal -y

# Fail unless TAG is `v` followed by the version the package, the skills, and the changelog carry.
release-check tag:
    RELEASE_TAG={{quote(tag)}} uv run --all-extras pytest tests/test_release_version.py

# Upload dist/ to `pypi` or `testpypi` as this repository's trusted publisher. Only the release workflow can.
publish index:
    uv publish --trusted-publishing always {{ if index == "pypi" { "" } else if index == "testpypi" { "--publish-url https://test.pypi.org/legacy/ --check-url https://test.pypi.org/simple/" } else { error("index is pypi or testpypi") } }}

# Install a public tag or commit with no credential, four ways, and check each install.
install-check ref:
    scripts/install-check.sh {{ref}}
