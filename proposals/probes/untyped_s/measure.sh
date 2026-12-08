#!/bin/sh
# Cost of each candidate change (triefocals-4az.86.15): apply the throwaway patch to
# src/, count mypy errors over src tests examples, revert. Refuses on a dirty src/.
# Usage (repo root): sh proposals/probes/untyped_s/measure.sh [p1_attr p2_then ...]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
cd "$root"
git diff --quiet -- src || { echo "src/ has local changes; refusing" >&2; exit 2; }
for p in ${*:-p1_attr p2_then p4_anyfocus p5_path_t}; do
  git apply "$here/$p.patch"
  echo "== $p"
  uv run mypy src tests examples 2>&1 | grep -E 'error:|^Found|^Success' || true
  git apply -R "$here/$p.patch"
done
