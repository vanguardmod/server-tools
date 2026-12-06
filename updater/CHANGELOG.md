# Changelog

All notable changes to **updater** (`vanguard-update`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tags follow the monorepo prefix convention: `updater-vMAJOR.MINOR.PATCH`.

## [Unreleased]

### Changed

- Versions read from the zero-padded pk3 names of VanguardMod v0.15.1+
  (`vanguard_v000.015.001.pk3`) are printed like the release tag
  (`v0.15.1`). Detection, comparison and cleanup already handled those
  names; only the text was `v000.015.001`.

### Added

- `vanguard-update`: checks GitHub for the latest VanguardMod release
  (`--check`, exit 0 = up to date, 10 = update available), downloads
  the server zip, verifies its SHA-256 against the release asset digest,
  extracts it safely and installs it with a backup of every replaced
  file. `--rollback` restores the newest backup.
- Only manages the mod's own files (versioned pk3, game modules,
  `description.txt`, shipped Omni-bot files); `server.cfg`, other
  configs, logs and Omni-bot user data are never touched.
- Removes stale old pk3s and the loose cgame/ui modules of pre-0.8.0
  layouts.
- `--dry-run`, `--pre`, `--tag`, `--force`, `--no-verify`,
  `--keep-backups`, `--etl-dir` / `VANGUARD_ETL_DIR`.
- Refuses to run while an `etlded` process uses the server directory.
- Single stdlib-only file; runs on Linux and Windows with Python 3.10+.
