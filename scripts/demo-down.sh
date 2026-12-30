#!/usr/bin/env bash
# Stop and remove one BelayPoint demo created by demo-up.sh.
# Usage: scripts/demo-down.sh WORK
set -euo pipefail

[[ $# -eq 1 ]] || { echo "usage: $0 WORK" >&2; exit 2; }
WORK="$(realpath "$1")"
case "$WORK" in
	"${TMPDIR:-/tmp}"/belaypoint-demo.*) ;;
	*) echo "refusing to remove unexpected path: $WORK" >&2; exit 1 ;;
esac
[[ -f "$WORK/demo-env.sh" && -f "$WORK/compose.yml" ]] \
	|| { echo "not a BelayPoint demo workspace: $WORK" >&2; exit 1; }

EXPECTED_WORK="$WORK"
# shellcheck disable=SC1090
source "$WORK/demo-env.sh"
[[ "$WORK" == "$EXPECTED_WORK" && "$PROJECT" == belaypoint-demo-* ]] \
	|| { echo "demo environment does not match $EXPECTED_WORK" >&2; exit 1; }

docker compose -f "$WORK/compose.yml" -p "$PROJECT" down --remove-orphans >/dev/null
rm -rf -- "$WORK"
printf 'demo instance %s removed (images and Playwright npm cache retained)\n' "$WORK"
