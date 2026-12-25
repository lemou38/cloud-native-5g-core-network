#!/usr/bin/env bash
# Fetch the upstream lab at a pinned commit so that runs stay comparable.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/vendor/docker_open5gs"
REF="${UPSTREAM_REF:-da68435950ae1a761e5d812aace5b6281b855da2}"
command -v git >/dev/null || { echo 'Install git first' >&2; exit 1; }
if [[ -e "$DEST" ]]; then echo "Existing upstream checkout: $DEST"; exit 0; fi
mkdir -p "$ROOT/vendor" "$ROOT/results"
git clone https://github.com/herlesupreeth/docker_open5gs.git "$DEST"
git -C "$DEST" -c advice.detachedHead=false checkout "$REF"
git -C "$DEST" rev-parse HEAD | tee "$ROOT/results/upstream_commit.txt"
echo 'Next: bash scripts/run_lab.sh (see docs/DEPLOYMENT.md)'
