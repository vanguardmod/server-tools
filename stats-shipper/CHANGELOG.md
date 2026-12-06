# Changelog — stats-shipper

All notable changes to `vanguard-stats-shipper`. Format:
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Tags:
`stats-shipper-vX.Y.Z`.

## [Unreleased]

### Changed

- README (EN + DE): the Hide 'n Seek lines `VG_HnS:` of mod v0.16.0 are
  named as not shipped yet (the parser skips them); format in the mod's
  `docs/VG_FUN_MODE.md`.

## [0.1.0] - 2026-12-06

### Added

- First release: follows a VanguardMod server's `games.log` (partial
  lines, rename and copytruncate rotation, resume offset in
  `state.json`), assembles every finished match (`InitGame` … `Exit:` …
  `ShutdownGame`) with participants, kills/deaths, score, play time,
  shots/hits/headshots/damage, team scores, the winner (mod `VG_Match`
  line or LMS/surrender exit texts), GUID hashes from the mod's
  `VG_Player` / `VG_DogTag` lines and dog tags, and sends it to
  vanguardmod.com (`POST /api/v1/matches`, `schema: 1`) with a server
  API key (ability `matches.submit`).
- Local spool with retry, exponential backoff (5 s to 10 min, jitter),
  `Retry-After` support, `rejected/` for invalid matches, and a
  deterministic match id so re-reads never double-count.
- Config via flags or env (`STATS_URL`, `STATS_KEY`, `STATS_KEY_FILE`,
  `STATS_LOG`, `STATS_STATE_DIR`), `-parent-pid` for the Pterodactyl
  egg, `-dry-run`, `-once`, `-from-start`.
- Static binaries for Linux x86_64 and aarch64; README in English and
  German.
