#!/bin/sh
# Print mypy's real messages for the pop probes' expected errors: copy the probes
# (and the focus model they import) to a temp dir, strip every "# type: ignore[...]"
# in the pop probes, run mypy --strict there.
# Usage (repo root): sh proposals/probes/pop/show_errors.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
tmp=$(mktemp -d)
cp "$here/../focus/focus_model.py" "$tmp/"
for f in "$here"/*.py; do
  sed -E 's/  # type: ignore\[[a-z, -]+\]//' "$f" > "$tmp/$(basename "$f")"
done
cd "$root"
uv run mypy --strict --hide-error-context --no-error-summary "$tmp" 2>&1 | sed "s|$tmp/||" | grep -v ': note: ' | grep -v '^focus_model.py' || true
rm -rf "$tmp"
