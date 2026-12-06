# Changelog — official-servers

All notable changes to the official VanguardMod server package are
documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Not released as a tool archive yet: hosts use a checkout of `main`
(README "Install"); `VERSION` names the package state.

## [Unreleased]

### Changed

- Discord link in the intermission banner of `official-cup`,
  `official-fun` and `official-insanity` (`vg_banners.cfg`) is now
  `vanguardmod.com/discord`: the website forwards it to the current
  invite (set once in the site's `VGM_DISCORD_INVITE`), so a new invite
  never needs a banner change again. The package tests reject a raw
  `discord.gg` address in the banners. `install.sh`
  copies `vg_banners.cfg` only when an instance has none yet, so a
  running server keeps the old text: change it in-game with `!banner`
  (or the admin menu's BANNERS page) or copy the file over by hand.
- `official-fun`: trip mines ON (`vg_fun_tripmines 1`, owner decision
  2026-12-06). Engineers carry the trip mine next to their landmines
  (same weapon key; the mod release after v0.15.0 also lists it in the
  limbo loadout and makes it engineer-only). On v0.15.0 it already
  works through the landmine key / `vg_tripmine`. `official-insanity`
  inherits 1 as its base; every insanity map still sets the key in its
  sidecar, so the per-map behaviour is unchanged. `profile.cfg` files
  re-rendered.
- FastDL for systemd servers (README "FastDL", `common/local.cfg`):
  `sv_wwwDlDisconnected 1` instead of `0`. With `0` a player who
  downloaded the 20+ MB mod pk3 while bots played was dropped with
  "CL_GetServerCommand: a reliable command was cycled out" (more than
  256 queued server commands); with `1` he disconnects for the download
  and reconnects. Same change as the Pterodactyl egg v1.3.0.
- `common/vg_adminlevels.cfg`: level 5 gets `leveledit` (mod v0.16.0
  level editor; not part of `*`), tested offline.

### Added

- Server banners (mod v0.16.0): `instances/<x>/vg_banners.cfg` per
  instance (English + German texts; vanguardmod.com, the community
  Discord, `!help`, `/vg_funinfo` on fun/insanity only), installed by
  `install.sh` only when missing (admin-owned: the mod rewrites it on
  `!banner`); README (EN + DE) and offline tests.
- Profiles: persistent player progress (needs mod v0.15.0, which
  ships SQLite in the release builds). `official-fun` (and with it
  `official-insanity`) sets `g_xpSaver 15` (save/restore by GUID, keep
  over map_restart, never reset, duplicate GUID drops the old client)
  and `g_xpSaverMaxAge 0` (keep forever, long-term ranks), plus
  `g_prestige 1` and `g_skillRating "2"` stated explicitly.
  `official-cup` states `g_xpSaver 0` (every match starts at 0 XP) and
  keeps the upstream prestige/rating defaults (not updated in
  stopwatch). The data lives in the mod's own `vanguard/vg_progress.db`,
  not in the engine's `etl.db`. README (EN + DE) explains location,
  backup and wipe. `profile.cfg` files re-rendered.
- Match stats: `systemd/vanguard-stats@.service` runs the server-tools
  `stats-shipper` next to an instance (BindsTo/PartOf its
  `vanguard-official@` unit, starts only when
  `/etc/vanguard-official/<instance>.stats-key` exists, key passed as a
  systemd credential), installed by `install.sh`; `VG_STATS_URL` in
  `/etc/default/vanguard-official`; README section "Match stats" (EN +
  DE); offline tests for the unit.

- Trip mines (mod v0.15.0): the insanity server turns them on for
  railgun and fueldump (the two maps without a weapon war; a war
  refuses them anyway) via the map sidecars, which now list ten
  rotating keys; the fun server keeps `vg_fun_tripmines 0` explicitly
  (archived cvar). Older mod versions ignore the unknown sidecar key
  with a log line.

- README (EN + DE), Pterodactyl settings: `AUTO_UPDATE` = `1` (egg
  v1.1.0): mod and profile update on every restart, with a daily panel
  schedule restart as the recommended way to stay current.

- README (EN + DE): section "FastDL (fast downloads)": the web space
  `https://dl.vanguardmod.com` and its layout (`vanguard/`, `etmain/`,
  `etmain/maps.txt`), `FASTDL_URL` for the panel servers (egg v1.1.0+,
  automatic map sync at start), and for systemd servers the four cvars
  for `local.cfg` with the reasons for each value plus a checksum-verified
  shell loop that fetches the maps listed in `maps.txt`.
  `common/local.cfg` carries the same cvars as a commented example.
- README (EN + DE): section "Pterodactyl (panel)" with the exact panel
  settings for Official Cup, Fun and Insanity/War on the VanguardMod egg
  (egg-v1.0.1 or later): egg import/update and the Docker image line,
  core details, UDP allocation, CPU/memory/swap/disk/OOM killer, every
  service variable with its value or "empty = profile", first start
  (`Opening IP socket`, owner level 5), `local.cfg`, what a reinstall
  replaces and keeps, and website registration as official.
- Package for the three official servers, systemd variant: Official Cup
  (27960, 6v6 stopwatch, cup rules, no bots), Official Fun (27961, popular
  fun features, Omni-bots up to 12 players) and Official Insanity/War
  (27962, per-map weapon wars and insanity switches via
  `maps/<map>.vgfun`, Omni-bots up to 10 players); rotation of the six
  stock W:ET maps.
- Profiles `official-cup` / `official-fun` / `official-insanity` in the
  config builder's format, rendered and validated by
  `tools/build-configs.sh` (`tools/render_profile.py`); they set
  `g_customConfig ""` because ETLegacy's `defaultpublic.config`
  otherwise undoes server.cfg values at every map load (class limits,
  warmup, friendly fire).
- `install.sh` (instance layout, systemd template unit + target,
  logrotate, `/etc/default` file; never overwrites secrets, `local.cfg`,
  `instance.env`, admin levels), `run.sh` (one instance, private
  Omni-bot copy per bot instance), `check-secrets.sh` (refuses to start
  with `CHANGE_ME` placeholders or weak/reused passwords, exit 78),
  `update.sh` (stop all, `vanguard-update`, start all).
- Admin levels file (mod defaults + `bot` for level 3), README in
  English and German (requirements, install, secrets, website
  registration and "Official" flag, updates, reuse by other launchers),
  offline tests and CI workflow `official-servers-ci.yml`.
