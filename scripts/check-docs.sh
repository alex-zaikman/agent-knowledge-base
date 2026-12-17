#!/bin/sh
# Every relative link in the repository's Markdown resolves. Prints each broken one and fails if there is any.
set -eu
broken=$(
  find . -name '*.md' -not -path './.*' | sort | while read -r file; do
    grep -oE '\]\([^)]+\)' "$file" | sed -E 's/^\]\(//; s/\)$//; s/#.*$//; s/ .*$//' \
      | grep -vE '^(https?:|mailto:|$)' | sort -u \
      | while read -r target; do [ -e "$(dirname "$file")/$target" ] || echo "BROKEN $file -> $target"; done
  done
)
[ -z "$broken" ] || { echo "$broken"; exit 1; }
