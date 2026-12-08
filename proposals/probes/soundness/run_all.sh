#!/bin/sh
# Run every soundness probe both ways (repo root): sh proposals/probes/soundness/run_all.sh
# mypy must be clean on every file; each runtime probe prints its HOLE lines.
set -u
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
uv run mypy --strict "$here"
for f in "$here"/s*.py; do
  echo "== $(basename "$f")"
  uv run python "$f"
done
