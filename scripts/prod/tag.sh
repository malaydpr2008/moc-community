#!/usr/bin/env bash
# Tag freshly built images with the next free date tag: vYYYY.MM.DD (India date), then -2, -3 … the same day.
# Usage: scripts/prod/tag.sh <commit sha>   → prints the date tag. Same scheme as malay-online-classes.
set -eu
sha="${1:?usage: tag.sh <commit sha>}"
images="moc-community-api moc-community-web"
base="$(TZ=Asia/Kolkata date +v%Y.%m.%d)"
tag="$base"; n=1
while docker image inspect "moc-community-api:$tag" >/dev/null 2>&1; do n=$((n + 1)); tag="$base-$n"; done
for image in $images; do
  docker image inspect "$image:$sha" >/dev/null || { echo "tag: $image:$sha was not built" >&2; exit 1; }
  docker tag "$image:$sha" "$image:$tag"
done
echo "$tag"
