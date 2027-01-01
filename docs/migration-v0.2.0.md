# Migration from v0.1.0 to v0.2.0

> **Audience:** users and developers upgrading BelayPoint from v0.1.0 to v0.2.0.

**Update external `MB512`/`mb512` module, image, and repository references to `bit-engineering` when upgrading to v0.2.0.**

This note covers only the breaking organization migration, not the complete
v0.2.0 changelog. The rename itself does not require converting restic
repositories or re-encrypting the BelayPoint vault.

## Container images

Change the image reference in Compose, Kubernetes, or other deployment
manifests:

| v0.1.0 reference | v0.2.0 reference |
|---|---|
| `ghcr.io/mb512/belaypoint:0.1.0` | `ghcr.io/bit-engineering/belaypoint:0.2.0` |
| `ghcr.io/mb512/belaypoint:0.1` | `ghcr.io/bit-engineering/belaypoint:0.2` |
| `ghcr.io/mb512/belaypoint:latest` | `ghcr.io/bit-engineering/belaypoint:latest` |

Then pull and restart the container:

```sh
docker compose pull
docker compose up -d
```

The release workflow publishes `<major>.<minor>.<patch>`,
`<major>.<minor>`, and `latest` for `linux/amd64` and `linux/arm64`.
Choose the tag that matches your version-pinning policy.

The existing v0.1.0 release is also available under the new namespace as
`ghcr.io/bit-engineering/belaypoint:0.1.0` and `:0.1`, with identical
platform digests. Changing only the namespace does not upgrade the
application version.

## Source builds and repository URLs

| Reference | v0.1.0 | v0.2.0 |
|---|---|---|
| Go module and import prefix | `github.com/MB512/belaypoint` | `github.com/bit-engineering/belaypoint` |
| Repository URL | `https://github.com/MB512/BelayPoint` | `https://github.com/bit-engineering/belaypoint` |

Update external imports and any version linker flags that name the old
module, for example `-ldflags "-X github.com/MB512/belaypoint/internal/buildinfo.Version=..."`.
BelayPoint's own v0.2.0 source, Dockerfile, and workflows already use the
new module and image coordinates.

For an existing source checkout, update the remote:

```sh
git remote set-url origin https://github.com/bit-engineering/belaypoint.git
```

## Data and old packages

Keep the existing `/repos` and `/config` mounts. No data conversion is part
of this organization rename.

The old `ghcr.io/mb512/belaypoint` packages remain retained for now; you do
not need to delete them. Their eventual retirement is a separate decision.

## Verify

- `docker compose config` shows the new `ghcr.io/bit-engineering/belaypoint`
  image reference.
- The container starts and the web UI remains reachable after the restart.
- In a BelayPoint source checkout, `go list -m` prints
  `github.com/bit-engineering/belaypoint`.
