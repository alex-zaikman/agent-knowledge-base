#!/bin/sh
# Every relative link in the repository's Markdown resolves, and the repository holds no plan or example folder.
# Prints each broken link and each such path, and fails if there is any.
set -eu
broken=$(
  find . -name '*.md' -not -path './.*' | sort | while read -r file; do
    grep -oE '\]\([^)]+\)' "$file" | sed -E 's/^\]\(//; s/\)$//; s/#.*$//; s/ .*$//' \
      | grep -vE '^(https?:|mailto:|$)' | sort -u \
      | while read -r target; do [ -e "$(dirname "$file")/$target" ] || echo "BROKEN $file -> $target"; done
  done
)
# A plan lives in its issue and nothing is shipped as an example, so neither folder exists at the root.
removed=$(git ls-files -- plans examples | sed 's/^/REMOVED FOLDER HOLDS /')
[ -z "$broken$removed" ] || { printf '%s\n' "$broken" "$removed" | grep .; exit 1; }
