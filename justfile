# Every check in this repository is defined here. Documents and CI call these recipes.

# Deterministic tests.
check:
    uv run pytest

# Paid agent-run tests. Pass pytest arguments to narrow or parallelize, e.g. `just test-agent -n 4`.
test-agent *args:
    uv run pytest -m agent_eval {{args}}
