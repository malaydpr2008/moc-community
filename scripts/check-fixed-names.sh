#!/usr/bin/env bash
# Fails when a samaj name from scripts/fixed-names.txt appears in the code (spec 015 FR-011).
set -euo pipefail
cd "$(dirname "$0")/.."

patterns=$(grep -v '^\s*#' scripts/fixed-names.txt | grep -v '^\s*$' || true)
[ -n "$patterns" ] || { echo "no patterns in scripts/fixed-names.txt" >&2; exit 1; }

found=0
while IFS= read -r pattern; do
  if git grep -n -i -F -e "$pattern" -- apps packages ':!**/migrations/**' ':!**/*.lock' ':!**/pnpm-lock.yaml'; then
    found=1
  fi
done <<< "$patterns"

if [ "$found" -ne 0 ]; then
  echo "Fixed samaj names found in the code. Read them from the site settings instead." >&2
  exit 1
fi
echo "No fixed samaj names in the code."
