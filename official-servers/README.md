# official-servers

Ready-made configuration for the **official VanguardMod game servers**,
the servers the project runs itself and lists as "Official" on
[vanguardmod.com](https://vanguardmod.com/en/servers). Plain Linux with
systemd. Nothing in here downloads, opens a port or starts a server on
its own: you run each step yourself.

[Deutsche Version](README.de.md)

| Instance | Port (UDP) | Mode | Players | Bots | Leaderboard |
|---|---|---|---|---|---|
| **Official Cup** (`cup`) | 27960 | 6v6 stopwatch, cup rules, `vg_fun 0` | 12 + 2 private slots | none | cup |
| **Official Fun** (`fun`) | 27961 | public fun mode: double jump, throwing knives, dog tags, kill sprees, killer info, goomba, shove, body drag, play dead, grenade kick, admin fun commands | 24 + 2 private | Omni-bot fills up to 12 players, difficulty 4 | fun |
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
| railgun | off (all weapons) | infinite ammo, no charge cost, instant spawn |
| fueldump | off (all weapons) | instagib, crazy gravity, instant spawn |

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
│   └── maps/*.vgfun      insanity: per-map war + switches (package-owned)
├── common/vg_adminlevels.cfg   admin levels 0-5 (admin-owned)
├── common/local.cfg            empty file for your own overrides (admin-owned)
├── scripts/install.sh          lays the instances out, renders systemd/logrotate
├── scripts/run.sh              starts one instance (systemd ExecStart)
├── scripts/check-secrets.sh    refuses to start while placeholders/weak passwords remain
├── scripts/update.sh           stop all, vanguard-update, start all
├── systemd/                    vanguard-official@.service, .target, /etc/default file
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

Level 5 = Server Owner (`* immune`). The levels are in
`vg_adminlevels.cfg` (defaults of the mod, plus `bot` for level 3 so
admins can manage the Omni-bots). Admins are stored by GUID hash in
`vg_admin.db`, which the mod writes.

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

## Reusing the files (other launchers, e.g. Pterodactyl)

Everything a launcher needs for instance `<x>` (`cup`, `fun`,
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
