# Changelog

All notable **repository-level** changes to **server-tools** (monorepo
layout, shared CI and release workflows, top-level docs) are documented
here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The repository itself has no releases; entries are grouped by date.

Each tool keeps its own changelog and is released on its own
(`<tool>-vX.Y.Z` tags). **Changes to a tool go into that tool's
changelog, not here:**

| Tool | Changelog |
|---|---|
| config-builder | [config-builder/CHANGELOG.md](config-builder/CHANGELOG.md) |
| updater (`vanguard-update`) | [updater/CHANGELOG.md](updater/CHANGELOG.md) |
| official-servers | [official-servers/CHANGELOG.md](official-servers/CHANGELOG.md) |
| stats-shipper | [stats-shipper/CHANGELOG.md](stats-shipper/CHANGELOG.md) |

Every change adds a line under `[Unreleased]` in the matching
changelog; when a batch of repository-level changes is done, the
section here is renamed to the date.

## [Unreleased]

### Added

- New tool `stats-shipper/` (match stats from `games.log` to
  vanguardmod.com) with its own CI and release workflows
  (`stats-shipper-ci.yml`, `stats-shipper-release.yml`, tags
  `stats-shipper-v*`); README row.

### Changed

- README: the changelog links and the layout's workflow list include
  official-servers and the stats-shipper; the shared project table
  names both tools and the media asset guide.

- README: config-builder row points to the latest release v0.10.2; the
  short "Related Repositories" list is replaced by the "Project
  repositories" table shared by every public VanguardMod README (README
  sweep after mod v0.14.0).
- README: the official-servers row mentions the new Pterodactyl panel
  settings (see the official-servers changelog).

- config-builder release 0.10.2 (live ET colour preview for server
  name, MOTD and admin greetings; admin rights `war`/`insanity`).

- config-builder release 0.10.1 (presets write `g_customConfig ""` so
  `defaultpublic.config` no longer overrides them; cup `sv_wh_active 1`;
  new validator warning, see its changelog).

- config-builder release 0.10.0: rewritten in Go (native GUI with
  search, instant page switches; same CLI), see its changelog.

- README and `CONTRIBUTING.md` / `CONTRIBUTING.de.md`: build, lint and
  test the config builder with Go (gofmt, go vet, staticcheck, go test,
  GUI build headers, CLI-only `nogui` build); the Python commands stay
  as legacy until the Python code is removed. The README's tools table
  and "at a glance" list name the CLI-only platforms.

- config-builder release 0.9.1 ("Find cvar" search with Ctrl+F, greyed
  names of cvars with an unmet prerequisite, see its changelog).

- config-builder release 0.9.0 (fun-mode settings of mod v0.13.0, see
  its changelog).

### Added

- `official-servers/`: configuration package for the official
  VanguardMod servers, with its own CI workflow
  `official-servers-ci.yml` (see its changelog).

- This repository-level changelog, `CONTRIBUTING.md` and
  `CONTRIBUTING.de.md` (build, lint and test per tool, changelog and
  English + German rules); README links them.

## 2026-12-05

### Changed

- The owner's e-mail address in metadata was replaced by the handle.
- config-builder releases 0.6.0, 0.6.1, 0.7.0, 0.8.0 and 0.8.1 (see its changelog).

## 2026-12-04

### Added

- `updater/` (`vanguard-update`): second tool in the monorepo, with its
  own CI workflow (`updater-ci.yml`: lint + tests on Linux and Windows,
  Python 3.10 and 3.13). Not released yet.
- config-builder release workflow builds binaries for every platform
  through the reusable `config-builder-build.yml`; missing binaries can
  be backfilled for an existing tag
  (`.github/scripts/config-builder-sync-release.sh`).

### Fixed

- Release workflow reads `CHANGELOG.md` relative to the tool folder and
  no longer waits for macOS builds.

## 2026-05-03

### Fixed

- CI uses `shell: bash` on every runner (PowerShell broke multi-line
  `run:` blocks on Windows).

## 2026-05-02

### Added

- Monorepo layout: one folder per tool with its own `VERSION`,
  `CHANGELOG.md`, README and `<tool>-*.yml` workflows with path
  filters; tag-prefix releases (`config-builder-v0.1.0`).
- config-builder as the first tool.

## 2026-04-24

### Added

- Repository created.
