# AGENTS.md — BelayPoint

> **Audience:** everyone working in BelayPoint — humans and coding agents; start here for binding project rules and conventions sync.

<!-- conventions-sync: 435db4d16f60b6a05881d52a632ab28c6ad089a7 -->
<!-- conventions-version: v0.1.4 -->

Binding: read [docs/CODING-STYLE.md](docs/CODING-STYLE.md) before writing or reviewing code or docs, before committing, before pushing, and before filing or closing issues. Not sure which doc you need? [docs/README.md](docs/README.md) is the router.

## External posting rule (standing)

Before posting, commenting, filing issues/PRs, or changing anything in any project or service outside the repository currently being worked in, always: 1. Ask first. 2. Display the FULL text to be posted or changed. 3. Wait for explicit confirmation. Reading, searching, and drafting need no confirmation.

workflow: dev-main

Task-triggered pointers (binding — agents don't auto-load pointed-to files):
- Before writing or reviewing Go code, read [docs/lang/go.md](docs/lang/go.md) and follow it.
- Before running any tests, read [docs/TESTING.md](docs/TESTING.md) and follow it.
- Before a release, read [docs/RELEASE.md](docs/RELEASE.md) and follow it.
- Before structural changes, read [docs/architecture.md](docs/architecture.md) and [docs/security.md](docs/security.md), and keep them in sync with the code.
- Before checking or adopting conventions updates, read [.vibe/skills/conventions-sync/SKILL.md](.vibe/skills/conventions-sync/SKILL.md) and follow it.

## Synced from conventions — [sync] pointers (diffed by scripts/conventions-sync.sh, patch suggested)

- [sync] docs/CODING-STYLE.md
- [sync] docs/TESTING.md
- [sync] docs/RELEASE.md
- [sync] docs/README.md
- [sync] docs/workflows/dev-main.md
- [sync] docs/lang/go.md            <!-- one line per language this repo uses; delete unused -->
- [sync] .vibe/skills/              <!-- shared skills: audit-and-fix, maintain-and-fix, conventions-sync -->
- [sync] scripts/conventions-sync.sh

## Template sync (3-way merge suggested into the target, never applied)

- [template] docs/AGENTS.template.md → AGENTS.md

## Project files — [project] pointers (never touched by the sync script)

- [project] CLAUDE.md — maintainer context, project decisions, layout and security-critical rules
- [project] README.md — project overview and quick start
- [project] docs/architecture.md — components and data flow
- [project] docs/development.md — developer setup
- [project] docs/security.md — threat model
- [project] docs/configuration.md — configuration reference

BelayPoint's user documentation also lives in `docs/`, next to the synced
conventions docs; `docs/README.md` routes the conventions docs.

Project-specific content (build commands, layout, architecture) lives in the
[project] files above — prefer these. Local modifications of synced files are
allowed when they stay diff-friendly (additive; no rewrites of upstream lines);
the sync script flags patches that no longer apply cleanly for hand-merging.
