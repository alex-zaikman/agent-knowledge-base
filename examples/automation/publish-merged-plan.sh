#!/usr/bin/env bash
# Publish the plan a merged planning pull request added, then search for it.
#
# Usage: publish-merged-plan.sh OWNER/NAME NUMBER PATH ISSUE [TYPE]
#
# ISSUE is the tracker identifier the plan answers, such as 42 or ENG-7.
#
# Every rule is the command's: it refuses a pull request that is not merged,
# hashes the text, finds an earlier publication of it, and opens the review.
# Prints one JSON object: {"publication": ..., "search": ...}.
# Needs agent-knowledge-base, gh, and jq.
set -euo pipefail

if [[ $# -lt 4 || $# -gt 5 ]]; then
  echo "usage: $0 OWNER/NAME NUMBER PATH ISSUE [TYPE]" >&2
  exit 2
fi
repository=$1 number=$2 path=$3 issue=$4 type=${5:-plan}

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

approved=$(agent-knowledge-base approved-text pull "$repository" "$number" "$path" --output "$scratch/approved.md" --json)
field() { jq -r --arg name "$1" '.[$name]' <<<"$approved"; }

publication=$(agent-knowledge-base publish "$(field file)" --type "$type" \
  --approved-hash "$(field approved_hash)" --source "$(field source)" \
  --approved-by "$(field approved_by)" --approved-at "$(field approved_at)" --issue "$issue" --json)
id=$(jq -r '.id' <<<"$publication")

found=$(agent-knowledge-base search --term "$id" --type "$type" --all-projects --json)
jq -n --argjson publication "$publication" --argjson search "$found" '{publication: $publication, search: $search}'
