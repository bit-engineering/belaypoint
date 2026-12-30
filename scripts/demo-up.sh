#!/usr/bin/env bash
# Start and seed an isolated BelayPoint demo for documentation screenshots.
# Usage: scripts/demo-up.sh
# Env: PORT=18443 NTFY_PORT=18092 REST_PORT=18000
set -euo pipefail
cd "$(dirname "$0")/.."

WORK="$(mktemp -d "${TMPDIR:-/tmp}/belaypoint-demo.XXXXXX")"
SUFFIX="${WORK##*.}"
PROJECT="belaypoint-demo-${SUFFIX,,}"
NETWORK="${PROJECT}_demo"
PORT="${PORT:-18443}"
NTFY_PORT="${NTFY_PORT:-18092}"
REST_PORT="${REST_PORT:-18000}"
DEMO_UID="$(id -u)"
DEMO_GID="$(id -g)"
IMAGE="belaypoint-demo:dev"
ADMIN_PASSWORD="demo-admin-password"
REPO_PASSWORD="demo-repo-secret"
export DEMO_ADMIN_PASSWORD="$ADMIN_PASSWORD"
export DEMO_REPO_PASSWORD="$REPO_PASSWORD"

fail() {
	printf 'error: %s\nDemo preserved at %s\nInspect with: docker compose -f %s/compose.yml -p %s logs\nClean up with: scripts/demo-down.sh %s\n' \
		"$*" "$WORK" "$WORK" "$PROJECT" "$WORK" >&2
	exit 1
}
trap 'status=$?; if [[ $status -ne 0 ]]; then printf "demo failed; preserved at %s (clean up: scripts/demo-down.sh %s)\n" "$WORK" "$WORK" >&2; fi' EXIT

[[ -z "$(docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")" ]] \
	|| fail "Compose project $PROJECT already exists"
mkdir -p "$WORK/repos" "$WORK/config" "$WORK/shots"
chmod 700 "$WORK" "$WORK/config"
printf '%s\n' "$REPO_PASSWORD" > "$WORK/repo-password"
chmod 600 "$WORK/repo-password"

cat > "$WORK/compose.yml" <<YML
name: $PROJECT
services:
  belaypoint:
    image: $IMAGE
    user: "$DEMO_UID:$DEMO_GID"
    environment:
      BELAYPOINT_LISTEN: ":8443"
      BELAYPOINT_REPOS_DIR: /repos
      BELAYPOINT_CONFIG_DIR: /config
      BELAYPOINT_HOSTNAMES: "belaypoint,localhost"
      BELAYPOINT_NOTIFY_URL: "http://ntfy/demo"
      BELAYPOINT_LOCK_WAIT: "1s"
      TZ: "UTC"
    ports:
      - "127.0.0.1:$PORT:8443"
    volumes:
      - "$WORK/repos:/repos"
      - "$WORK/config:/config"
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    tmpfs: [/tmp]
    mem_limit: 512m
    memswap_limit: 512m
    ulimits:
      core: 0
    networks: [demo]
  rest-server:
    image: restic/rest-server:0.13.0
    user: "$DEMO_UID:$DEMO_GID"
    environment:
      OPTIONS: "--append-only --private-repos"
    volumes:
      - "$WORK/repos:/data"
    ports:
      - "127.0.0.1:$REST_PORT:8000"
    networks: [demo]
  ntfy:
    image: binwiederhier/ntfy:v2.11.0
    command: serve
    ports:
      - "127.0.0.1:$NTFY_PORT:80"
    networks: [demo]
networks:
  demo:
YML

write_env() {
	local key value
	{
		for key in WORK PROJECT NETWORK PORT NTFY_PORT REST_PORT IMAGE ADMIN_PASSWORD REPO_PASSWORD; do
			value="${!key}"
			printf '%s=%q\n' "$key" "$value"
		done
	} > "$WORK/demo-env.sh"
	chmod 600 "$WORK/demo-env.sh"
}
write_env

printf '== build %s ==\n' "$IMAGE"
docker build --quiet -f deploy/Dockerfile --build-arg VERSION=demo -t "$IMAGE" . >/dev/null
printf '== start %s ==\n' "$PROJECT"
docker compose -f "$WORK/compose.yml" -p "$PROJECT" up --detach --quiet-pull >/dev/null

ready=0
for _ in $(seq 1 120); do
	if [[ -f "$WORK/config/tls/ca.crt" ]] \
		&& curl -fsS --cacert "$WORK/config/tls/ca.crt" "https://localhost:$PORT/healthz" >/dev/null 2>&1; then
		ready=1
		break
	fi
	sleep 0.5
done
[[ $ready -eq 1 ]] || fail "BelayPoint did not become healthy"
for _ in $(seq 1 60); do
	code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$REST_PORT/" || true)"
	[[ "$code" != 000 ]] && break
	sleep 0.5
done
[[ "$code" != 000 ]] || fail "rest-server is not reachable"
for _ in $(seq 1 60); do
	curl -fsS "http://127.0.0.1:$NTFY_PORT/v1/health" >/dev/null 2>&1 && break
	sleep 0.5
done
curl -fsS "http://127.0.0.1:$NTFY_PORT/v1/health" >/dev/null 2>&1 || fail "ntfy is not healthy"

printf '== seed real demo data ==\n'
python3 scripts/demo_seed.py --work "$WORK" --port "$PORT" --ntfy-port "$NTFY_PORT" --project "$PROJECT"

trap - EXIT
printf 'DEMO_READY %s\n' "$WORK"
printf '  screenshots: scripts/shots/run-shots.sh %s\n' "$WORK"
printf '  stop:        scripts/demo-down.sh %s\n' "$WORK"
