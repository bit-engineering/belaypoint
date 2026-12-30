#!/bin/sh
# Run inside the official Playwright image started by run-shots.sh.
set -eu

: "${PW_VERSION:?PW_VERSION must match the Playwright image tag}"

apt-get update -qq
apt-get install -y -qq --no-install-recommends libnss3-tools

INSTALLED=""
if [ -f /pw/node_modules/playwright/package.json ]; then
	INSTALLED="$(node -p "require('/pw/node_modules/playwright/package.json').version" 2>/dev/null || true)"
fi
if [ "$INSTALLED" != "$PW_VERSION" ]; then
	echo "installing playwright@$PW_VERSION into the /pw cache volume"
	npm install --prefix /pw --no-audit --no-fund --save-exact "playwright@$PW_VERSION"
fi

# Bundled Chromium uses NSS rather than the system CA bundle on Linux.
# Keep the trust database in this disposable container, never on the host.
export HOME=/tmp/belaypoint-home
mkdir -p "$HOME/.pki/nssdb"
certutil -N -d "sql:$HOME/.pki/nssdb" --empty-password
certutil -A -d "sql:$HOME/.pki/nssdb" -n belaypoint-demo -t 'CT,C,C' \
	-i /work/config/tls/ca.crt

export NODE_PATH=/pw/node_modules
export NODE_EXTRA_CA_CERTS=/work/config/tls/ca.crt
exec node /scripts/shoot.cjs
