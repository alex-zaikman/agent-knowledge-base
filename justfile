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

# Install a public tag or commit with no credential, four ways, and check each install.
install-check ref:
    scripts/install-check.sh {{ref}}
