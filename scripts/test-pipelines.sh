#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
START_USEC="${EPOCHREALTIME/./}"

die() {
	echo "Error: $*" >&2
	exit 1
}

elapsed_ms() {
	echo "$(((${EPOCHREALTIME/./} - $1) / 1000))"
}

command -v uv >/dev/null 2>&1 || die "uv not found on PATH"
echo "test pipelines: start root=$ROOT_DIR"
cd "$ROOT_DIR" || die "cannot enter $ROOT_DIR"
rc=0
uv run --project pipelines python -B -m unittest discover -s tests -t . || rc=$?
[ "$rc" -eq 0 ] || echo "Error: the test run exited with $rc" >&2
echo "test pipelines: exit code=$rc in $(elapsed_ms "$START_USEC") ms"
exit "$rc"
