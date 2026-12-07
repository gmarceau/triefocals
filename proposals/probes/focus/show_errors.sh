#!/bin/sh
# Print mypy's real messages for the probes' expected errors: copy the probes to a
# temp dir, strip every "# type: ignore[...]", run mypy --strict there.
# Usage (repo root): sh proposals/probes/focus/show_errors.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
tmp=$(mktemp -d)
for f in "$here"/*.py; do
  sed -E 's/  # type: ignore\[[a-z, -]+\]//' "$f" > "$tmp/$(basename "$f")"
done
cd "$root"
uv run mypy --strict --hide-error-context --no-error-summary "$tmp" 2>&1 | sed "s|$tmp/||" | grep -v ': note: ' || true
rm -rf "$tmp"
