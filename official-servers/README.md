# official-servers

Ready-made configuration for the **official VanguardMod game servers**,
the servers the project runs itself and lists as "Official" on
[vanguardmod.com](https://vanguardmod.com/en/servers). Plain Linux with
systemd, or a Pterodactyl panel
([Pterodactyl (panel)](#pterodactyl-panel)). Nothing in here downloads,
opens a port or starts a server on its own: you run each step yourself.

[Deutsche Version](README.de.md)

| Instance | Port (UDP) | Mode | Players | Bots | Leaderboard |
|---|---|---|---|---|---|
| **Official Cup** (`cup`) | 27960 | 6v6 stopwatch, cup rules, `vg_fun 0` | 12 + 2 private slots | none | cup |
| **Official Fun** (`fun`) | 27961 | public fun mode: double jump, throwing knives, dog tags, kill sprees, killer info, goomba, shove, body drag, play dead, grenade kick, trip mines for engineers, admin fun commands | 24 + 2 private | Omni-bot fills up to 12 players, difficulty 4 | fun |
| **Official Insanity/War** (`insanity`) | 27962 | fun base + a different weapon war and insanity switches on every map (`maps/<map>.vgfun`) | 20 + 2 private | Omni-bot fills up to 10 players, difficulty 5 | fun |

Map rotation of all three: the six stock W:ET maps from `pak0.pk3`
(oasis, battery, goldrush, radar, railgun, fueldump). Every client has
them, nobody downloads anything, there is no licence question.

Insanity, map by map (only weapon-war modes that are on mod `main`):

| Map | Weapon war | Switches |
|---|---|---|
| oasis | panzer | no charge cost, instant spawn |
| battery | sniper | headshot only + instagib (one-shot headshots), instant spawn |
| goldrush | rifle | infinite ammo, crazy gravity (normal waves: the gold is escorted) |
| radar | knife | half gravity, infinite sprint, instant spawn |
| railgun | off (all weapons) | infinite ammo, no charge cost, instant spawn, trip mines (mod v0.15.0+) |
| fueldump | off (all weapons) | instagib, crazy gravity, instant spawn, trip mines (mod v0.15.0+) |

## Contents

```
official-servers/
├── profiles/official-{cup,fun,insanity}.yaml   server cvars (config-builder profile format)
├── instances/<cup|fun|insanity>/
│   ├── server.cfg        entry point: exec profile, secrets, local, mapcycle (package-owned)
│   ├── profile.cfg       GENERATED from profiles/ by tools/build-configs.sh (package-owned)
│   ├── mapcycle.cfg      map rotation, ends with "vstr d1" (package-owned)
│   ├── secrets.cfg       passwords, CHANGE_ME placeholders (admin-owned)
│   ├── instance.env      port + bots on/off for run.sh (admin-owned)
│   ├── omni-bot.cfg      fun, insanity: bot count/difficulty (package-owned)
│   ├── vg_banners.cfg    server banners EN+DE, mod v0.16.0 (admin-owned)
│   └── maps/*.vgfun      insanity: per-map war + switches (package-owned)
├── common/vg_adminlevels.cfg   admin levels 0-5 (admin-owned)
├── common/local.cfg            empty file for your own overrides (admin-owned)
├── scripts/install.sh          lays the instances out, renders systemd/logrotate
├── scripts/run.sh              starts one instance (systemd ExecStart)
├── scripts/check-secrets.sh    refuses to start while placeholders/weak passwords remain
├── scripts/update.sh           stop all, vanguard-update, start all
├── systemd/                    vanguard-official@.service, .target, /etc/default file,
│                               vanguard-stats@.service (match stats shipper, optional)
├── logrotate/vanguard-official
├── tools/build-configs.sh      re-render profile.cfg (needs the config builder)
├── tools/render_profile.py     helper: renders a profile file with the config builder CLI
└── tests/run_tests.sh          offline tests (CI: official-servers-ci.yml)
```

**Package-owned** files are overwritten by every `install.sh` run (that
is how config updates arrive). **Admin-owned** files are copied once and
never touched again, so your passwords, port changes, admin levels and
`local.cfg` survive updates.

Why the server cvars live in `profiles/` and not as a hand-written cfg:
they are rendered with the [config builder](../config-builder/), which
validates every value against its cvar catalogue
(`--warnings-as-errors`), and they extend the builder's own presets
(`official-cup` extends `cup`, `official-fun` extends `public`,
`official-insanity` extends `official-fun`). They are not bundled into
the config builder itself, so its GUI keeps its three quick-profile
buttons; admins can still open `official-cup.yaml` / `official-fun.yaml`
with "Load profile file..." in the Go GUI.

One ETLegacy behaviour the profiles switch off on purpose:
`g_customConfig` (default `defaultpublic`) re-applies
`configs/defaultpublic.config` at every map load and silently undoes
server.cfg values (the local test caught the Cup preset losing its class
limits and warmup, and the fun server getting friendly fire back). The
official profiles set `g_customConfig ""` and state the wanted values
themselves.

Player progress (needs mod v0.15.0 or newer): **Fun** and
**Insanity/War** save XP per player GUID and keep it forever
(`g_xpSaver 15`, `g_xpSaverMaxAge 0`: restore on reconnect, kept over
map restarts and new maps, a duplicate GUID drops the old client);
prestige and skill rating are on (`g_prestige 1`, `g_skillRating 2`,
the mod defaults). **Cup** has no XP save (`g_xpSaver 0`): every match
starts at 0 XP; prestige and rating stay at the defaults, the engine
does not update them in stopwatch anyway. All of it lives in the mod's
own SQLite file `vanguard/vg_progress.db` inside the instance's
fs_homepath (`vg_progressdb`; not the engine's `etl.db`, `db_mode` /
`db_uri` do not matter). It is runtime data, never touched by an
update: back that one file up to keep the ranks, delete it (server
stopped) to wipe them. On an older mod the cvars do nothing.

## Requirements

- Linux x86_64 with systemd (Debian 12/13, Ubuntu 22.04+ tested family),
  root access for the install, `bash`, `coreutils`. `python3` (3.10+)
  only for the updater; the servers themselves need no Python.
- **Per instance** (measured locally with 12/10 Omni-bots and no humans:
  115-146 MB RSS, 3-4 % of one core): plan **0.5-1 vCPU and 512 MB RAM**
  each; full servers with sv_fps 40 (cup) need the most CPU per player.
  All three together fit on **2 vCPU / 2 GB RAM**. Disk: ~400 MB for
  ETLegacy + W:ET assets + mod, plus ~100 MB per bot instance (own
  Omni-bot copy) and the logs.
- **Ports:** one UDP port per instance, defaults 27960 (cup), 27961
  (fun), 27962 (insanity). Nothing else needs to be reachable (no rcon
  port: rcon uses the game port).
- ETLegacy 2.83.x server, the original W:ET `pak0.pk3`, `pak1.pk3`,
  `pak2.pk3`, the VanguardMod server release.

## Install

All commands as root unless noted. Paths are the defaults; other paths
work with the `--etl-dir` / `--root` options of `install.sh`.

1. **Get this package** (the whole server-tools repository, because
   `update.sh` uses the updater next to it):

   ```bash
   git clone https://github.com/vanguardmod/server-tools /opt/server-tools
   ```

2. **Install ETLegacy and the mod** into `/opt/etlegacy` (one install
   serves all three instances):

   - ETLegacy 2.83.x Linux x86_64 server from
     [etlegacy.com/download](https://www.etlegacy.com/download), unpacked
     so that `/opt/etlegacy/etlded.x86_64` exists;
   - `pak0.pk3`, `pak1.pk3`, `pak2.pk3` of the original game into
     `/opt/etlegacy/etmain/`;
   - the mod: `python3 /opt/server-tools/updater/vanguard_update.py --etl-dir /opt/etlegacy`
     (installs the latest release with SHA-256 check; the folder
     `/opt/etlegacy/vanguard/` appears, including `vanguard/omni-bot/`).

3. **Lay out the instances** (creates the user `vanguard`, the instance
   folders under `/srv/vanguard-official/`, the systemd units and the
   logrotate file; starts nothing):

   ```bash
   /opt/server-tools/official-servers/scripts/install.sh
   chown -R vanguard:vanguard /opt/etlegacy    # the updater runs as this user
   ```

## Set the secrets

Every instance has `/srv/vanguard-official/<instance>/vanguard/secrets.cfg`
with four placeholders: `rconpassword`, `refereePassword`,
`shoutcastPassword`, `sv_privatePassword`. Replace each `CHANGE_ME_...`
with a long random value, a different rcon password per server, e.g.:

```bash
openssl rand -base64 18 | tr -d '/+='    # one password
nano /srv/vanguard-official/cup/vanguard/secrets.cfg
/opt/server-tools/official-servers/scripts/check-secrets.sh /srv/vanguard-official/cup
```

`check-secrets.sh` runs before every start (`run.sh`) and **refuses to
start** while a placeholder is left or a password is too short (rcon
< 12, others < 8 characters), contains `"`, `\` or `;`, or the rcon
password is reused. The unit then stops with exit code 78 and does not
retry; `journalctl -u vanguard-official@cup` shows why.

Website API key: the game servers need **none** today (the site reads
the server status itself, the global ban list is public). A `vgm_...`
key from `/server-admin` is only for the WolfGuard agent, which is not
released yet. When it is, put the key into
`/srv/vanguard-official/<instance>/wolfguard-api.key` (mode 0600); the
check also refuses that file while it holds a placeholder.

## Go live

```bash
systemctl enable --now vanguard-official.target \
  vanguard-official@cup vanguard-official@fun vanguard-official@insanity
journalctl -u vanguard-official@fun -f       # console output
```

Open UDP 27960-27962 in the firewall (e.g.
`ufw allow 27960:27962/udp`). `/etc/default/vanguard-official` sets
`VG_DEDICATED=2`, so the servers announce themselves to the master
servers and appear in the in-game browser.

**First admin** (the owner): join the server, then from rcon or the
server console:

```
/rcon <password> vg_admin_setlevel <your slot or name> 5
```

Level 5 = Server Owner (`* immune leveledit`). The levels are in
`vg_adminlevels.cfg` (defaults of the mod, plus `bot` for level 3 so
admins can manage the Omni-bots). Since mod v0.16.0 only level 5 has
`leveledit` (edit the levels in game with `!level` or the admin menu's
LEVELS page; `*` does not include it). Admins are stored by GUID hash in
`vg_admin.db`, which the mod writes.

**Server banners (mod v0.16.0):** every instance installs its own
`vanguard/vg_banners.cfg` (rotating messages in English and German:
vanguardmod.com, the community Discord as `vanguardmod.com/discord`
(always forwards to the current invite, so it never needs an edit), `!help`, `/vg_funinfo` on the
fun servers). Admins with the `banner` permission (levels 4 and 5) edit
them in game with `!banner` or the admin menu's BANNERS page; the mod
rewrites the file, so `install.sh` copies it only when it is missing.
Older mods ignore the file. Without the file the mod shows no banners.
The Pterodactyl egg does not fetch it yet (follow-up in
vanguardmod/pterodactyl): upload `instances/<x>/vg_banners.cfg` with the
panel's File Manager or add the banners in game.

## Register on the website and mark official

1. Log in on vanguardmod.com, open **Account → Server operator →
   "Become a server operator"**, then **/server-admin → My Servers →
   New**: name, IP, port of each instance (three entries).
2. A **site admin** opens **/admin → Servers**, checks the entry and
   clicks **Verify** (only verified and listed servers appear in the
   public list).
3. Same list, the **star button "Mark official"** (German "Als offiziell
   markieren"), confirm. The server gets the "Official" badge and is
   sorted first on `/servers`; `?filter=official` lists only official
   servers. Only site admins can set or remove it ("Remove official");
   server owners cannot mark their own servers.

Cup or fun leaderboard needs no setting on the website: the mod tags
every match with `mode=cup` / `mode=fun` from `vg_fun`.

## Update

- **Mod** (all instances share `/opt/etlegacy`):

  ```bash
  /opt/server-tools/official-servers/scripts/update.sh --check   # 0 = current, 10 = update
  /opt/server-tools/official-servers/scripts/update.sh           # stop all, update, start all
  /opt/server-tools/official-servers/scripts/update.sh --rollback
  ```

  It stops `vanguard-official.target`, runs `vanguard-update` (from PATH,
  else `../updater/vanguard_update.py`) as the `vanguard` user, and
  starts the servers again even when the update failed. Cron example in
  the script header.
- **Configs** (this package): `git -C /opt/server-tools pull`, then
  `official-servers/scripts/install.sh` again and
  `systemctl restart vanguard-official.target`. Package-owned files are
  replaced, admin-owned files stay.
- **Change a server setting:** edit `profiles/official-<x>.yaml`, run
  `tools/build-configs.sh` (needs `pip install -e config-builder`),
  commit both. For a quick per-host tweak use `local.cfg` instead.

## Pterodactyl (panel)

The three official servers can also run on a
[Pterodactyl](https://pterodactyl.io) panel instead of systemd. The
[VanguardMod egg](https://github.com/vanguardmod/pterodactyl) installs
exactly the files of this package (`SERVER_PROFILE` = `cup`, `fun` or
`insanity`), so a panel server behaves like the systemd instance of the
same name. This section lists the panel settings field by field; the
egg's own [README](https://github.com/vanguardmod/pterodactyl#readme)
explains every variable in more detail.

### Import or update the egg

1. Download `egg-vanguardmod.json` from the latest release:
   <https://github.com/vanguardmod/pterodactyl/releases/latest/download/egg-vanguardmod.json>
2. Panel: **Admin → Nests → Import Egg**, choose the file and the nest
   (e.g. "Wolfenstein"), **Save**. If the egg is already imported, import
   the new file **over it** instead of adding a second egg: open the
   existing egg under **Admin → Nests**, choose the file in the **Update
   Egg** box at the top of the egg page and confirm. Existing servers keep
   their variable values.
3. Open the egg and check **Docker Images**. It must read exactly:

   ```
   VanguardMod|ghcr.io/vanguardmod/gameserver:latest
   ```

   Egg v1.0.0 had a label with parentheses, which the panel refuses when
   you save the egg or a server; v1.0.1 and later have the line above.
4. The image `ghcr.io/vanguardmod/gameserver` is **public**: no registry
   credentials are needed on the nodes.

### Settings for all three servers

- **Passwords**: every password is your own, **at least 8 characters,
  different from every other one** (from the other fields and from the
  other two servers). For rcon use 12 or more, like `check-secrets.sh`
  demands on the systemd servers. Not allowed: `"`, `;`, `\` (the start
  script refuses them, because they would end the cfg line).
- **Empty** means: the value from the profile is used. Fields marked
  "empty" or "default" below stay exactly like that.
- **Do not change**: `VG_VERSION` = `latest`, `ETL_VERSION` = `latest`
  (newest releases on every reinstall, tested weekly by the egg CI),
  `HUNK_MEGS` = `256`, `PUBLIC_SERVER` = `1` (listed on the master
  servers), `WG_BANLIST` = `1` (global ban list, no key needed). Admin
  only and hidden from the server owner: `ETL_ARCH` = `auto`,
  `PROFILE_REPO` = `vanguardmod/server-tools`, `PROFILE_REF` = `main`.
  `WG_BRIDGE` and `WG_BRIDGE_SECRET` stay **empty** unless the WolfGuard
  bridge is used.
- **FastDL**: `FASTDL_URL` = `https://dl.vanguardmod.com` on all three
  servers (egg v1.1.0 or later; see [FastDL](#fastdl-fast-downloads)).
- **Auto-update**: `AUTO_UPDATE` = `1` (the default, egg v1.1.0 or
  later). Every restart then installs a newer VanguardMod release
  (checksum-verified; the replaced files are kept in `.vg-previous/`) and
  refreshes the profile files from `PROFILE_REPO@PROFILE_REF`; `local.cfg`
  and the passwords are never touched, and any failure only warns. A
  scheduled daily restart (panel **Schedules**: power action "restart")
  therefore keeps the official servers current without a reinstall. The
  ETLegacy engine still updates only on **Reinstall**. Details: egg
  README, section "Updating".
- **Startup Command**: the egg's default (`./vanguard-start.sh`), do not
  edit.
- **Allocation**: one **UDP** port per server; open it for UDP in the
  node's firewall (TCP is not needed). No additional allocations.
- **Resources**: swap `0`, Block IO weight default (`500`). **OOM
  Killer: enable it.** The limits are far above the measured use (about
  145 MB RSS and 4.5 % of one core with bots), so it only fires on a
  real leak, and then a killed server that the panel restarts is better
  than one frozen at its memory limit.
- **Feature limits**: databases `0`, allocations `0`, backups as you
  like (e.g. `2`; a backup is mainly `vanguard/vg_admin.db` and
  `local.cfg`).
- **Skip Egg Install Script**: off. **Start Server when Installed**: on.

### Official Cup

| Panel field | Value |
|---|---|
| Core Details: Server Name | `VanguardMod Official Cup` |
| Core Details: Description | `Official Cup, profile cup (6v6 stopwatch, no bots)` |
| Allocation | `27960` (UDP) |
| CPU Limit | `100` % |
| Memory | `512` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | enabled |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^3Official Cup ^7\| 6v6` |
| `SERVER_PROFILE` (Server Profile) | `cup` |
| `RCON_PASSWORD` (RCON Password) | **required**: your own, at least 8 characters (12+ recommended), different from every other one |
| `SERVER_PASSWORD` (Server Password) | empty (public server) |
| `REFEREE_PASSWORD` (Referee Password) | **required for cup**: your own, at least 8 characters, different from every other one |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | recommended: your own, at least 8 characters, different from every other one (empty = no shoutcasters) |
| `PRIVATE_PASSWORD` (Private Slot Password) | **required for cup**: your own, at least 8 characters, different from every other one (the 2 private slots) |
| `MAX_PLAYERS` (Max Players) | empty = profile: 14 (12 + 2 private) |
| `MAP` (Start Map) | empty = profile rotation (radar first) |
| `SERVER_MOTD` (Message of the Day) | empty = profile MOTD |
| `OMNIBOT` (Omni-bot) | `auto` (= off for cup) |
| `BOT_MAXBOTS`, `BOT_MINBOTS`, `BOT_DIFFICULTY` | empty (no bots on cup) |
| `VG_VERSION`, `ETL_VERSION` | `latest` (default) |
| `HUNK_MEGS` | `256` (default) |
| `PUBLIC_SERVER` | `1` (default) |
| `WG_BANLIST` | `1` (default) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | defaults (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | empty |

### Official Fun

| Panel field | Value |
|---|---|
| Core Details: Server Name | `VanguardMod Official Fun` |
| Core Details: Description | `Official Fun, profile fun (fun mode, Omni-bots)` |
| Allocation | `27961` (UDP) |
| CPU Limit | `150` % |
| Memory | `768` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | enabled |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^2Official Fun ^7\| bots` |
| `SERVER_PROFILE` (Server Profile) | `fun` |
| `RCON_PASSWORD` (RCON Password) | **required**: your own, at least 8 characters (12+ recommended), different from every other one |
| `SERVER_PASSWORD` (Server Password) | empty (public server) |
| `REFEREE_PASSWORD` (Referee Password) | recommended: your own, at least 8 characters, different from every other one (empty = no referee login) |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | optional: your own, at least 8 characters, different from every other one (empty = no shoutcasters) |
| `PRIVATE_PASSWORD` (Private Slot Password) | recommended: your own, at least 8 characters, different from every other one (empty = the 2 private slots stay unusable) |
| `MAX_PLAYERS` (Max Players) | empty = profile: 26 (24 + 2 private) |
| `MAP` (Start Map) | empty = profile rotation |
| `SERVER_MOTD` (Message of the Day) | empty = profile MOTD |
| `OMNIBOT` (Omni-bot) | `auto` (= on for fun) |
| `BOT_MAXBOTS` (Bots: fill up to) | empty = profile: 12 players |
| `BOT_MINBOTS` (Bots: always keep) | empty = profile: `-1` (bots leave as humans join) |
| `BOT_DIFFICULTY` (Bots: difficulty) | empty = profile: `4` |
| `VG_VERSION`, `ETL_VERSION` | `latest` (default) |
| `HUNK_MEGS` | `256` (default) |
| `PUBLIC_SERVER` | `1` (default) |
| `WG_BANLIST` | `1` (default) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | defaults (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | empty |

### Official Insanity/War

| Panel field | Value |
|---|---|
| Core Details: Server Name | `VanguardMod Official Insanity/War` |
| Core Details: Description | `Official Insanity/War, profile insanity (weapon wars, Omni-bots)` |
| Allocation | `27962` (UDP) |
| CPU Limit | `150` % |
| Memory | `768` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | enabled |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^1Official Insanity/War ^7\| bots` |
| `SERVER_PROFILE` (Server Profile) | `insanity` |
| `RCON_PASSWORD` (RCON Password) | **required**: your own, at least 8 characters (12+ recommended), different from every other one |
| `SERVER_PASSWORD` (Server Password) | empty (public server) |
| `REFEREE_PASSWORD` (Referee Password) | recommended: your own, at least 8 characters, different from every other one (empty = no referee login) |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | optional: your own, at least 8 characters, different from every other one (empty = no shoutcasters) |
| `PRIVATE_PASSWORD` (Private Slot Password) | recommended: your own, at least 8 characters, different from every other one (empty = the 2 private slots stay unusable) |
| `MAX_PLAYERS` (Max Players) | empty = profile: 22 (20 + 2 private) |
| `MAP` (Start Map) | empty = profile rotation (the per-map wars need it) |
| `SERVER_MOTD` (Message of the Day) | empty = profile MOTD |
| `OMNIBOT` (Omni-bot) | `auto` (= on for insanity) |
| `BOT_MAXBOTS` (Bots: fill up to) | empty = profile: 10 players |
| `BOT_MINBOTS` (Bots: always keep) | empty = profile: `-1` (bots leave as humans join) |
| `BOT_DIFFICULTY` (Bots: difficulty) | empty = profile: `5` |
| `VG_VERSION`, `ETL_VERSION` | `latest` (default) |
| `HUNK_MEGS` | `256` (default) |
| `PUBLIC_SERVER` | `1` (default) |
| `WG_BANLIST` | `1` (default) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | defaults (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | empty |

`SERVER_NAME` is always written by the egg, so it replaces the profile's
`sv_hostname`; the values above are the profile names, so the panel
servers show up exactly like the systemd ones. These three servers may
say "Official" because they are the project's own; other hosts must not
use the word (see the egg README).

### After the first start

1. The install runs first (engine, the 260 MB retail paks, mod,
   profile). Then the console must show **`Opening IP
   socket`**; the panel switches the server to "running" on that line.
   If it stays "starting", the error is in the lines above it (usually a
   port in use or a missing password).
2. Connect with ET (`/connect <host>:<port>`) and make yourself the
   owner, from the in-game console:

   ```
   /rcon <rcon password> vg_admin_setlevel <your slot or name> 5
   ```

   (or type `vg_admin_setlevel <slot> 5` in the panel console). Level 5 =
   Server Owner.

3. Your own changes go into **`vanguard/local.cfg`** (panel **File
   Manager**). It runs after the profile and the panel values, so it wins
   over both, and no reinstall touches it. Do not edit `server.cfg`,
   `profile.cfg`, `mapcycle.cfg`, `omni-bot.cfg` or `maps/*.vgfun`: a
   reinstall replaces them.
4. **Updates: Settings → Reinstall Server.** With `latest` this installs
   the newest ETLegacy and VanguardMod and the current profile files of
   this package.
   - **Replaced:** `etlded`, `legacy/`, `etmain/*.cfg`, the mod
     (`vanguard/qagame*`, `tvgame*`, `vanguard_v*.pk3`, the old pk3 is
     removed), `omni-bot/`, the profile files (`server.cfg`,
     `profile.cfg`, `mapcycle.cfg`, `omni-bot.cfg`, `maps/*.vgfun`) and
     `vanguard/etconfig_server.cfg` (the engine's saved cvars; the
     WolfGuard `wg_*` values stay). `vanguard/secrets.cfg` is rewritten
     from the panel values at every start anyway.
   - **Kept:** `vanguard/local.cfg`, `vg_adminlevels.cfg`, `vg_banners.cfg`, `vg_admin.db`
     (admins), `wolfguard/` (ban cache), `games.log`, and
     `etmain/pak0-2.pk3` when the checksum matches.

   The image itself is rebuilt weekly with Debian security updates;
   Wings pulls it at the next server start.
5. **Website:** register the three servers under **/server-admin → My
   Servers → New** (name, the node's public IP, port) and have a site
   admin verify them and click **"Mark official"**, exactly as in
   [Register on the website and mark official](#register-on-the-website-and-mark-official).

## FastDL (fast downloads)

Players who miss a pk3 (a new VanguardMod version, a custom map) would
otherwise download it from the game server over UDP at a few hundred
KB/s. With FastDL the server redirects them to a web space and they
download over HTTPS at full speed. The official servers use
**`https://dl.vanguardmod.com`** (the same URL on all three).

Web space layout (ETLegacy requests `<URL>/<folder>/<file>`, exactly as
the file is named on the game server; names are case-sensitive):

```
https://dl.vanguardmod.com/vanguard/vanguard_v<version>.pk3   the mod (uploaded by the vanguard release workflow;
                                                              since v0.15.1 zero-padded: vanguard_v000.015.001.pk3)
https://dl.vanguardmod.com/etmain/<map>.pk3                   custom maps (uploaded by the owner)
https://dl.vanguardmod.com/etmain/maps.txt                    sha256 manifest of the custom maps
```

The mod pk3 of every published VanguardMod release is uploaded
automatically (the newest releases are kept, so servers that have not
been reinstalled yet still work). `maps.txt` is regenerated automatically
by a scheduled workflow in vanguardmod/vanguard (hourly, or at once via
**Actions → fastdl-maps → Run workflow**); for other web spaces see
`tools/fastdl-manifest.sh` in vanguardmod/pterodactyl.

Why the game server needs the map too: ETLegacy tells the client the size
and checksum of the server's own copy, so the file on the web space and
on the game server must be identical.

### Panel servers

Egg v1.1.0 or later: set **`FASTDL_URL`** (FastDL URL) to
`https://dl.vanguardmod.com` on each of the three servers. At every start
the egg then writes the four cvars below and copies every map listed in
`maps.txt` that is missing or changed into `etmain/` (sha256-checked).
FastDL problems only print `WARNING: FastDL: …`; the server always
starts. A new custom map reaches the servers on their next **restart**;
add it to the rotation in `vanguard/local.cfg` if it should be played.

### systemd servers

Add to each instance's `vanguard/local.cfg`:

```
// FastDL: send clients to the web space for missing pk3s
set sv_allowDownload "1"
set sv_wwwDownload "1"
set sv_wwwBaseURL "https://dl.vanguardmod.com"
set sv_wwwDlDisconnected "1"
```

Why these values: `sv_allowDownload 1` is required, or ETLegacy refuses
every download before it looks at the rest; `sv_wwwBaseURL` has no
trailing `/` (ETLegacy adds it); `sv_wwwDlDisconnected 1` makes the
player leave the server while it downloads and reconnect by itself
afterwards. With `0` the player stays connected, and the server queues
every chat line, kill message and player update (the bots!) for him;
after a long download (the mod pk3 is over 20 MB) more than the
engine's 256 buffered commands piled up and the player was dropped with
"CL_GetServerCommand: a reliable command was cycled out". The price of
`1`: the slot is free meanwhile, and a failed HTTP download ends with an
error instead of the slow UDP download from the server. Leave
`sv_wwwFallbackURL` empty: it would quit a client's game whose HTTP
download failed and open a web page.

The systemd servers have no automatic map sync. The custom maps must be
in `/opt/etlegacy/etmain/` (shared by all three instances): copy them
there yourself, or fetch exactly what `maps.txt` lists, verified by
checksum (files with a bad checksum, unsafe names, stock paks and mod
pk3s are skipped):

```bash
# as the user that owns /opt/etlegacy (the systemd User=), then restart the instances
URL=https://dl.vanguardmod.com
cd /opt/etlegacy/etmain || exit 1
curl -fsSL "$URL/etmain/maps.txt" -o maps.txt.new &&
grep -E '^[0-9a-f]{64}  [A-Za-z0-9_+-][A-Za-z0-9_.+-]*\.pk3$' maps.txt.new |
  grep -vE '  (pak[0-9]|mp_bin|vanguard|zzz_vanguard)' |
  while read -r sum name; do
    echo "$sum  $name" | sha256sum -c --status 2>/dev/null && continue
    curl -fsSL "$URL/etmain/$name" -o "$name.part" &&
      echo "$sum  $name.part" | sha256sum -c --status &&
      mv "$name.part" "$name" && echo "updated $name"
    rm -f "$name.part"
  done
rm -f maps.txt.new
```

## Match stats (stats-shipper)

The [stats-shipper](../stats-shipper/) sends every finished match from
`games.log` to vanguardmod.com (fun leaderboard, player profiles, the
official server cards on the home page). It only reads the log; the game
server never waits for it.

1. On the website, open the server in the server admin area → **API
   keys** → **Create key** with the ability **`matches.submit`**. The
   server must be verified (see "Register on the website" above).
2. Install the binary (static, no dependencies) from the
   [releases](https://github.com/vanguardmod/server-tools/releases)
   (`stats-shipper-v*`), checking it against `SHA256SUMS`:

   ```bash
   V=v0.1.0; A=x86_64   # or aarch64
   cd /tmp && curl -fsSLO "https://github.com/vanguardmod/server-tools/releases/download/stats-shipper-$V/vanguard-stats-shipper-linux-$A" \
     -fsSLO "https://github.com/vanguardmod/server-tools/releases/download/stats-shipper-$V/SHA256SUMS" &&
     sha256sum -c --ignore-missing SHA256SUMS &&
     sudo install -m 0755 "vanguard-stats-shipper-linux-$A" /usr/local/bin/vanguard-stats-shipper
   ```

3. Store the key root-only, one file per instance, and enable the unit:

   ```bash
   sudo install -d -m 0755 /etc/vanguard-official
   sudo sh -c 'umask 077; cat > /etc/vanguard-official/fun.stats-key'   # paste the vgm_… key, then Ctrl-D
   sudo systemctl daemon-reload
   sudo systemctl enable --now vanguard-stats@fun
   journalctl -u vanguard-stats@fun -f
   ```

`vanguard-stats@<instance>.service` (installed by `install.sh`) is bound to
`vanguard-official@<instance>.service`: it starts after the server, stops
when the server stops, and restarts with it. Without the key file it does
not start at all. The key reaches the process as a systemd credential
(`LoadCredential`), so it is never on a command line or in the
environment. The shipper keeps its resume offset and a spool of unsent
matches in `<root>/<instance>/.stats-shipper/`; a website outage loses
nothing. `VG_STATS_URL` in `/etc/default/vanguard-official` changes the
website (default `https://vanguardmod.com`).

What is sent: map, mode, gametype, times, scores, winner and per player
the GUID **hash** (SHA-256 of cl_guid, as the mod logs it), name, team,
kills, deaths, XP, play time, shots/hits/headshots/damage and dog tags.
Never the raw cl_guid, never an IP. Details:
[stats-shipper README](../stats-shipper/README.md#what-is-sent).

## Reusing the files (other launchers)

For Pterodactyl use the egg (section above); it does all of this.
Everything any other launcher needs for instance `<x>` (`cup`, `fun`,
`insanity`) is plain files on the `main` branch, fetchable by URL:
`https://raw.githubusercontent.com/vanguardmod/server-tools/main/official-servers/<path>`.

| File in the server's fs_homepath | Source path |
|---|---|
| `vanguard/server.cfg` | `instances/<x>/server.cfg` |
| `vanguard/profile.cfg` | `instances/<x>/profile.cfg` |
| `vanguard/mapcycle.cfg` | `instances/<x>/mapcycle.cfg` |
| `vanguard/secrets.cfg` | `instances/<x>/secrets.cfg` (fill the four values) |
| `vanguard/local.cfg` | `common/local.cfg` |
| `vanguard/vg_adminlevels.cfg` | `common/vg_adminlevels.cfg` |
| `vanguard/vg_banners.cfg` | `instances/<x>/vg_banners.cfg` (mod v0.16.0; only when missing) |
| `vanguard/maps/<map>.vgfun` | `instances/insanity/maps/*.vgfun` (insanity only) |
| `<omnibot_path>/et/user/omni-bot.cfg` | `instances/<x>/omni-bot.cfg` (fun, insanity) |

Or build the whole set locally: `scripts/install.sh --no-system --root
<dir> --instances <x>` writes exactly this layout into `<dir>/<x>/`
without touching the system. Start the engine with
`+set fs_game vanguard +set fs_homepath <dir>/<x> +set net_port <port>
+set omnibot_path <absolute path> +exec server.cfg`, and run
`scripts/check-secrets.sh <dir>/<x>` before every start. Values a
launcher wants to set from its own variables (hostname, slots, bots)
belong in `local.cfg` (runs after `profile.cfg`) or `omni-bot.cfg`;
passwords in `secrets.cfg`.

## Tests

`tests/run_tests.sh` (CI: `.github/workflows/official-servers-ci.yml`)
checks syntax/shellcheck, that `profile.cfg` matches the profiles, that
the shipped package refuses to start, the password rules, the sidecar
keys and the install layout. Starting the real servers needs the W:ET
assets and is done by hand: install with `--no-system` into a temp
folder, fill test secrets, then
`VG_DEDICATED=1 VG_ETL_DIR=... VG_OFFICIAL_ROOT=... scripts/run.sh fun`
(`VG_DEDICATED=1` keeps a test server off the master list).

## License

GPL-3.0-or-later, like the rest of this repository.
