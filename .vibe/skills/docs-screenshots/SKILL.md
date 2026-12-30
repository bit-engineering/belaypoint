---
name: docs-screenshots
description: Run the disposable BelayPoint demo, seed real data, capture and visually review the 11 documentation screenshots, and clean up. Load for documentation screenshots or screenshot automation.
---

# Documentation screenshots

**Hard rule: use the real HTTPS application and real restic repositories/jobs; visually review every PNG before replacing `docs/images/`; never disable TLS, CSRF, or authentication.**

> **Audience:** maintainers and agents updating BelayPoint's documentation images.

The shape is local scripts plus this skill. Do not add a screenshot CI workflow.

## Run

Prerequisites: Docker with Compose, Go, Python 3, restic, curl, and network
access for image, apt, and npm downloads. Run from the repository root:

```bash
scripts/demo-up.sh
# Use the exact path printed as DEMO_READY; for example:
WORK=/tmp/belaypoint-demo.XXXXXX  # replace with the printed path
scripts/shots/run-shots.sh "$WORK"
```

`demo-up.sh` builds `belaypoint-demo:dev`, starts an isolated Compose project,
and seeds the demo. `PORT=18443`, `NTFY_PORT=18092`, and `REST_PORT=18000` are
the loopback-only defaults; override them on `demo-up.sh` if they are busy.
The generated `demo-env.sh` records the actual values. Credentials are fixed,
public demo credentials; never put real secrets in this environment.

For a retake, `ONLY` filters captures, not login, navigation, actions, or
assertions:

```bash
ONLY=users,retention scripts/shots/run-shots.sh "$WORK"
```

The default browser image is `mcr.microsoft.com/playwright:v1.49.1`. An
`IMAGE` override must have a version tag matching the npm Playwright version.
The npm cache is versioned as `belaypoint-shots-pw-<version>`.

Every successful shot is a 1280×720 PNG in `$WORK/shots`. Missing selectors or
text, failed navigation, and browser page errors fail the run.

## Demo state

The seed creates users anna, ben, and chris and six real restic repositories.
It exercises stored and missing passwords, an owner-kept repository, an
archive, a moved missing repository, a stale lock, retention and a real
forget preview, a schedule, successful and intentionally failed checks, a
local ntfy test, and 30 days of repository/volume history. Payload bytes are
deterministic and incompressible so the MiB-scale sizes remain visible.

Direct writes are limited to documented fixtures: snapshot/lock mtimes, one
temporarily corrupted restic config (bytes and mode are restored), a moved
missing repository, and history rows. Other state comes through real forms
and restic commands.

## Automation gotchas

- **Setup and CSRF:** the one-time setup code is in the BelayPoint container
  log. The session cookie is `__Host-belaypoint_session`. Authenticated POSTs
  need the session, `csrf_token`, urlencoded forms, and consistent `Origin`
  and `Sec-Fetch-Site: same-origin` headers. Setup and login are the unseal
  endpoints and do not use a per-session CSRF field.
- **TLS:** host automation trusts `$WORK/config/tls/ca.crt` explicitly.
  Bundled Chromium uses NSS on Linux, not just the system CA bundle.
  `scripts/shots/entry.sh` therefore installs `libnss3-tools` and imports the
  CA into a fresh NSS database under `/tmp` inside the disposable Playwright
  container. Never install the demo CA on the host, use `ignoreHTTPSErrors`,
  or disable certificate verification.
- **Async work:** discovery/measurement and jobs finish in the background.
  The seeder waits for the scanner's `repository scan: done` log and expected
  database state, and polls until no job is queued or running. Do not replace
  these waits with fixed sleeps.
- **History:** write history only after the final rescan; a later scan can
  overwrite the current day. `repo_history.day` and `volume_history.day` are
  local calendar days since 1970-01-01, not Unix milliseconds. Repository and
  job timestamps use Unix milliseconds.
- **Repeat runs:** a shooter run unseals the vault. On the next run it logs
  in, uses the real **Seal now** form if needed, verifies and captures the
  sealed login page, then logs in again. Do not edit the database to reseal.
- **Framing:** use the manifest's `scroll` target where a control or result is
  below the fold. Users anchors to `footer`; Retention anchors to `.preview`.
  Do not hide application content or substitute static HTML.

## Review and install

Inspect **every** `$WORK/shots/*.png` with `read_file`. Check real demo content,
ready assertions, clipping, scroll position, and readability. Fix and retake
any bad shot, then review it again. Only after all 11 pass:

```bash
cp "$WORK"/shots/*.png docs/images/
```

The expected files are `login`, `overview`, `users`, `storage`,
`storage-trend`, `repo-password`, `run-now`, `retention`, `schedule`,
`job-log`, and `settings` (`.png`).

## Logs and cleanup

Stop and diagnose every new warning. Expected entries are the initial
vault/setup warning, rest-server's no-user warning before the first user is
created, and the intentionally failed check's warning. The debconf apt-utils
message and npm update notice are informational, not failures.

Always pass the explicit printed workspace to cleanup:

```bash
scripts/demo-down.sh "$WORK"
```

Cleanup validates the workspace and Compose project, runs `down
--remove-orphans`, and removes only that workspace. It intentionally retains
the demo image and versioned npm cache. A failed startup preserves its
workspace and prints the same cleanup command. Never select a newest temp
directory, mount the Docker socket into BelayPoint, or use broad container
deletion.
