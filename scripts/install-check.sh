#!/usr/bin/env bash
# Install a public ref of agent-knowledge-base with no credential, four ways, and check each install:
# uv and pip, each with and without the [mcp] extra.
#
# Usage: scripts/install-check.sh REF    (a tag such as v0.2.0, or a commit)
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 REF" >&2
  exit 2
fi
ref=$1
# The repository scaffold.SOURCE_REPOSITORY names; tests/test_release_version.py keeps them equal.
repository=alex-zaikman/agent-knowledge-base
source="git+https://github.com/$repository@$ref"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# No credential can answer: no token, no Git configuration with a credential helper, no prompt.
unset GH_TOKEN GITHUB_TOKEN GIT_ASKPASS SSH_ASKPASS
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 UV_CACHE_DIR="$work/cache"

check() {
  local installer=$1 extra=$2
  local environment="$work/$installer${extra:+-$extra}" repo="$work/$installer${extra:+-$extra}-repo"
  local requirement="agent-knowledge-base${extra:+[$extra]} @ $source"
  echo "== $installer, ${extra:-no extra}"
  uv venv --quiet --seed "$environment"
  if [[ $installer == uv ]]; then
    uv pip install --quiet --python "$environment" "$requirement"
  else
    "$environment/bin/python" -m pip install --quiet --disable-pip-version-check "$requirement"
  fi
  local command="$environment/bin/agent-knowledge-base" version
  version=$("$command" --version)
  echo "version: $version"
  if [[ $ref == v* && $version != "${ref#v}" ]]; then
    echo "expected version ${ref#v}" >&2
    return 1
  fi

  git init --quiet "$repo"
  "$command" -C "$repo" init >/dev/null
  test -f "$repo/.knowledge/config.yaml"
  echo "init: created the starter files"

  local status=0 output
  output=$("$command" -C "$repo" mcp </dev/null 2>"$work/stderr") || status=$?
  if [[ -n $extra ]]; then
    [[ $status -eq 0 && -z $output ]] || { cat "$work/stderr" >&2; return 1; }
    echo "mcp: served and exited cleanly"
  else
    [[ $status -eq 1 ]] && grep -q "\[mcp\]" "$work/stderr" || { cat "$work/stderr" >&2; return 1; }
    echo "mcp: names the missing extra"
  fi
}

for installer in uv pip; do
  for extra in "" mcp; do
    check "$installer" "$extra"
  done
done
echo "All four installs of $ref passed."
