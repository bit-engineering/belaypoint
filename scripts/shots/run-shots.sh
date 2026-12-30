#!/usr/bin/env bash
# Capture documentation shots from a running scripts/demo-up.sh workspace.
# Usage: scripts/shots/run-shots.sh WORK
# Env:   ONLY=name1,name2
#        IMAGE=mcr.microsoft.com/playwright:v1.49.1
set -euo pipefail

[[ $# -eq 1 ]] || { echo "usage: $0 WORK" >&2; exit 2; }
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLAYWRIGHT_IMAGE="${IMAGE:-mcr.microsoft.com/playwright:v1.49.1}"
WORK="$(realpath "$1")"
EXPECTED_WORK="$WORK"
[[ -f "$WORK/demo-env.sh" && -r "$WORK/shots.json" ]] \
	|| { echo "not a ready BelayPoint demo workspace: $WORK" >&2; exit 1; }

# shellcheck disable=SC1090
source "$WORK/demo-env.sh"
[[ "$WORK" == "$EXPECTED_WORK" ]] \
	|| { echo "demo environment does not match $EXPECTED_WORK" >&2; exit 1; }
: "${NETWORK:?demo-env.sh must set NETWORK}"
DEMO_ADMIN_PASSWORD="${DEMO_ADMIN_PASSWORD:-${ADMIN_PASSWORD:-}}"
: "${DEMO_ADMIN_PASSWORD:?demo-env.sh must set DEMO_ADMIN_PASSWORD}"
IMAGE="$PLAYWRIGHT_IMAGE"

[[ "$IMAGE" == *:* ]] || { echo "IMAGE must include a version tag: $IMAGE" >&2; exit 1; }
PW_VERSION="${IMAGE##*:}"
PW_VERSION="${PW_VERSION#v}"
[[ -n "$PW_VERSION" ]] || { echo "cannot derive PW_VERSION from $IMAGE" >&2; exit 1; }
VOLUME="belaypoint-shots-pw-$PW_VERSION"

mkdir -p "$WORK/shots"
docker volume create "$VOLUME" >/dev/null

docker run --rm --user root --network "$NETWORK" \
	-v "$WORK:/work:ro" \
	-v "$WORK/shots:/shots" \
	-v "$SCRIPT_DIR:/scripts:ro" \
	-v "$VOLUME:/pw" \
	-e SHOTS_MANIFEST=/work/shots.json \
	-e DEMO_ADMIN_PASSWORD="$DEMO_ADMIN_PASSWORD" \
	-e ONLY="${ONLY:-}" \
	-e PW_VERSION="$PW_VERSION" \
	"$IMAGE" sh /scripts/entry.sh

echo "shots in $WORK/shots"
