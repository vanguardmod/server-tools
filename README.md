# server-tools

Utilities and helper applications for VanguardMod server administrators.

This repository is a **monorepo** — each tool lives in its own subfolder
and is versioned and released independently using a tag-prefix convention.

## Tools

| Tool | Latest release | Description |
|---|---|---|
| [config-builder](config-builder/) | [v0.12.0](https://github.com/vanguardmod/server-tools/releases/tag/config-builder-v0.12.0) | Desktop GUI + CLI to generate and validate VanguardMod `server.cfg` files, written in Go (profiles cup / public / scrim, YAML cvar database, cross-cvar checks, cvar search, admin levels editor; every server cvar of ETLegacy 2.83.2 and VanguardMod up to v0.16.0) |
| [official-servers](official-servers/) | not released (run from `main`) | Ready configuration of the three official VanguardMod servers (Cup, Fun, Insanity/War): profiles, map rotations, per-map fun overrides, Omni-bot settings, admin levels, systemd units, placeholder check, Pterodactyl panel settings (egg); [README](official-servers/README.md) / [Deutsch](official-servers/README.de.md) |
| [stats-shipper](stats-shipper/) | [v0.1.0](https://github.com/vanguardmod/server-tools/releases/tag/stats-shipper-v0.1.0) | `vanguard-stats-shipper`: follows a server's `games.log` and sends every finished match to vanguardmod.com (fun leaderboard, profiles, official server cards); static Go binary for Linux x86_64/aarch64, spool + retry, used by the Pterodactyl egg and the official-servers systemd units; [README](stats-shipper/README.md) / [Deutsch](stats-shipper/README.de.md) |
| [updater](updater/) | not released yet (run from `main`) | `vanguard-update`: checks for and installs VanguardMod server updates from GitHub releases, with SHA-256 verification, backup and rollback |

Future tools will be added here as they appear.

### config-builder at a glance

- **Download:** standalone binaries on the
  [Releases page](https://github.com/vanguardmod/server-tools/releases)
  (`config-builder-v*` tags), named
  `vanguard-config-builder-<platform>-<version>[.exe]`, one
  self-contained file each: with GUI for Linux x64 / ARM64, Windows
  x64 / x86 (32-bit) and macOS Apple Silicon / Intel; **CLI only** for
  Linux x86 (32-bit), Linux ARMv7 and Windows ARM64 (since v0.10.0).
  Linux x64 and Windows x64 are in every release, the others are
  attached when their build succeeds (see the
  [download table](config-builder/README.md#download), also for the
  Linux GUI libraries). Anything else: build from source with Go 1.24+.
- **GUI:** start the binary without arguments. Ctrl+F searches all
  ~490 cvars.
- **CLI:** `generate --profile cup -o server.cfg`, `validate server.cfg`,
  `list-profiles`, `list-cvars`, `diff a.cfg b.cfg` — see
  [CLI Usage](config-builder/docs/CLI_USAGE.md).
- **Severity levels** (since v0.4.0):
  validation issues are **errors** (broken config → exit `2`) or
  **warnings** (probably unintended → printed, exit `0`);
  `--warnings-as-errors` fails on warnings too. Exit `3` = IO error.

### updater (vanguard-update) at a glance

- **Install:** `pipx install "git+https://github.com/vanguardmod/server-tools#subdirectory=updater"`,
  or download the single file
  [`updater/vanguard_update.py`](updater/vanguard_update.py) and run it
  with Python 3.10+ (no dependencies). Linux and Windows.
- **Use:** in the ETLegacy server directory, stop the server, run
  `vanguard-update`, restart the server. `--check` only compares
  versions (exit `0` = up to date, `10` = update available, other =
  error), `--rollback` undoes the last update, `--dry-run` shows the
  changes. Details, cron and Task Scheduler examples:
  [updater/README.md](updater/README.md).
- Only the mod's own files are replaced (backup first); `server.cfg`
  and other admin files are never touched.

## Repository Layout

```
server-tools/
├── README.md                       (this file)
├── LICENSE                         GPL-3.0-or-later
├── CHANGELOG.md                    repository-level changes (tools: <tool>/CHANGELOG.md)
├── CONTRIBUTING.md                 how to contribute (.de.md: German)
├── .github/
│   ├── workflows/                  CI + release workflows per tool
│   │                               (config-builder: -ci, -release and the
│   │                               reusable per-platform -build workflow;
│   │                               updater: -ci only, no release yet;
│   │                               stats-shipper: -ci and -release;
│   │                               official-servers: -ci only, run from main)
│   └── scripts/                    helper scripts the workflows call
└── <tool-name>/                    each tool is fully self-contained
    ├── README.md
    ├── VERSION
    ├── CHANGELOG.md
    └── (tool source)
```

Every tool ships with:
- its own `README.md` with install + usage instructions
- its own `VERSION` file (single-line, e.g. `v0.1.0`)
- its own `CHANGELOG.md` in [Keep a Changelog](https://keepachangelog.com/) format
- its own GitHub Actions workflows in `.github/workflows/<tool-name>-*.yml`

## Versioning and Releases

Each tool is tagged with its own prefix, e.g.:

```
config-builder-v0.1.0
log-analyzer-v0.3.2
admin-bot-v1.0.0
```

Pushing a tag with one of these prefixes triggers **only** that tool's
release workflow, which builds artifacts and creates a GitHub Release
(draft) with the tag-prefixed name.

A binary that is missing from a release (e.g. a cancelled macOS build)
can be added later without re-tagging: run the release workflow
manually with `release_tag` = the existing tag and `platforms` = the
missing platform ids (see the header of
[`config-builder-release.yml`](.github/workflows/config-builder-release.yml)):

```bash
gh workflow run config-builder-release.yml \
  -f release_tag=config-builder-v0.4.0 -f platforms=macos-arm64,macos-x64
```

It builds from the tagged source and only uploads files that are not
attached yet; existing binaries are never replaced. If the tag has no
release at all yet (its tag run failed), run it with `platforms=all`
(or a list that includes `linux-x64,windows-x64`) and it creates the
draft release too.

CI runs are also scoped per tool via path filters — a change inside
`config-builder/` only triggers `config-builder-ci.yml`, never the
others. This keeps the build pipeline fast even as the repo grows.

## Adding a New Tool

1. Create a new folder at the repo root, e.g. `log-analyzer/`
2. Add `VERSION`, `README.md`, `CHANGELOG.md`, and your source
3. Copy `.github/workflows/config-builder-ci.yml` →
   `.github/workflows/log-analyzer-ci.yml` and replace every occurrence
   of `config-builder` with `log-analyzer`
4. Same for the release workflow, its reusable build workflow
   (`config-builder-build.yml`) and the release sync script in
   `.github/scripts/`
5. Update the table at the top of this README

## Contributing and changelogs

- How to build, lint and test each tool and the rules for pull
  requests: [`CONTRIBUTING.md`](CONTRIBUTING.md) (Deutsch:
  [`CONTRIBUTING.de.md`](CONTRIBUTING.de.md)); rules shared by all
  VanguardMod repositories: the
  [organisation guide](https://github.com/vanguardmod/.github/blob/main/CONTRIBUTING.md).
- What changed: each tool's `CHANGELOG.md`
  ([config-builder](config-builder/CHANGELOG.md),
  [official-servers](official-servers/CHANGELOG.md),
  [stats-shipper](stats-shipper/CHANGELOG.md),
  [updater](updater/CHANGELOG.md)); repository-level changes
  (workflows, layout): the root [`CHANGELOG.md`](CHANGELOG.md).
- Security problems: report privately, see
  [SECURITY.md](https://github.com/vanguardmod/.github/blob/main/SECURITY.md).

## License

GPL-3.0-or-later — see [LICENSE](LICENSE).
Matches the VanguardMod main repository license.

## Project repositories

<!-- Keep this table identical in every public VanguardMod README
     (vanguard, docs, server-tools, media, pterodactyl, org profile);
     only public repositories, the website and the manual. -->

| Repo | What |
|---|---|
| [vanguardmod/vanguard](https://github.com/vanguardmod/vanguard) | The mod. GPL-3.0-or-later. Releases: <https://github.com/vanguardmod/vanguard/releases> |
| [vanguardmod/docs](https://github.com/vanguardmod/docs) | The manual, English and German (AsciiDoc → PDF/HTML). Releases: <https://github.com/vanguardmod/docs/releases> |
| [vanguardmod/server-tools](https://github.com/vanguardmod/server-tools) | Tools for server operators: the config builder (GUI + CLI for `server.cfg`), the updater `vanguard-update`, the stats-shipper (finished matches to vanguardmod.com) and the configuration of the official servers (this repository) |
| [vanguardmod/pterodactyl](https://github.com/vanguardmod/pterodactyl) | Pterodactyl egg and Docker image (`ghcr.io/vanguardmod/gameserver`) for VanguardMod game servers. MIT |
| [vanguardmod/media](https://github.com/vanguardmod/media) | Screenshots and GIFs used by the manual, the website and these READMEs, plus the asset guide and check scripts for model, texture and sound makers. All rights reserved (check scripts: MIT) |
| [vanguardmod.com](https://vanguardmod.com) | Website. Downloads, online manual, public server list and WolfGuard ban list are being rolled out (the live site still shows "coming soon") |
