# vanguard-update

Command-line updater for **VanguardMod servers**. It checks GitHub for a
new mod release, downloads the server archive, verifies its SHA-256,
backs up the files it replaces and installs the new version. One
command also rolls the last update back.

- Python 3.10 or newer, **standard library only** (no pip packages).
- Linux and Windows.
- Only touches the mod files it owns. Your `server.cfg`, other configs,
  logs, telemetry and Omni-bot user data are never modified.

## Install

Either install the command with [pipx](https://pipx.pypa.io/):

```bash
pipx install "git+https://github.com/vanguardmod/server-tools#subdirectory=updater"
vanguard-update --version
```

or just download the single file and run it with Python:

```bash
curl -LO https://raw.githubusercontent.com/vanguardmod/server-tools/main/updater/vanguard_update.py
python3 vanguard_update.py --version
```

(Windows: `py vanguard_update.py --version`.) Every example below works
with either form.

Standalone binaries (PyInstaller, no Python needed) may follow later,
like the ones the config-builder ships.

## Usage

Run it as the OS user that owns the server files (not as root), in the
ETLegacy server directory, the one that contains `vanguard/` and
`etmain/`:

```bash
cd /path/to/etlegacy-server
vanguard-update --check     # installed vs. latest
vanguard-update --dry-run   # show what an update would change
vanguard-update             # update (stop the server first)
```

**Stop the server before updating and restart it afterwards.** The
updater refuses to run while it sees an `etlded` process that uses this
directory (on Windows and macOS: any `etlded` process); `--force` skips
that check. A running server keeps the old game code loaded, and on
Windows a loaded DLL cannot be replaced at all.

Instead of `cd`, pass `--etl-dir /path/to/etlegacy-server` or set the
environment variable `VANGUARD_ETL_DIR`.

| Option | Meaning |
|---|---|
| *(none)* | Update to the latest stable release |
| `--check` | Only compare installed and latest version (see exit codes) |
| `--rollback` | Restore the newest backup (undo the last update) |
| `--dry-run` | Download and verify, then list the changes without making them |
| `--etl-dir DIR` | ETLegacy server directory (default: `$VANGUARD_ETL_DIR`, then the current directory) |
| `--pre` | Also consider pre-releases (`-rc`, `-beta`, ...) |
| `--tag vX.Y.Z` | Use this release instead of the latest (pin, downgrade or reinstall) |
| `--force` | Proceed although a server process seems to run |
| `--no-verify` | Install even if the release has no SHA-256 digest (not recommended) |
| `--keep-backups N` | Keep the N newest backups (default 3, `0` = keep all) |
| `-q`, `--quiet` | With `--check`: print only when an update exists |
| `-v`, `--verbose` | List every file of the plan (incl. ~3,000 Omni-bot files) |
| `--version` | Print the updater's version |

The installed version is read from the pk3 name
(`vanguard/vanguard_vX.Y.Z.pk3`; since VanguardMod v0.15.1 with
zero-padded numbers, `vanguard_v000.015.001.pk3` = v0.15.1, so that
ETLegacy's name-ordered pk3 loading always picks the newest release).
Tags with three or four numbers (`v0.7.4`, `v0.7.2.3`) are supported. A tag with a suffix such as
`-rc1` counts as a pre-release even if GitHub does not flag it.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Up to date (`--check`), or the update / rollback succeeded or had nothing to do |
| `10` | `--check` only: an update is available (also when the mod is not installed) |
| `1` | Other error (bad directory, filesystem error, another run holds the lock) |
| `2` | Invalid command line |
| `3` | GitHub API or download failed (network, rate limit, release not found) |
| `4` | Verification failed: SHA-256 mismatch, digest missing, unsafe or oversized archive. Nothing was changed |
| `5` | A server process seems to be running (use `--force` to override) |
| `6` | `--rollback`: there is no backup to restore |

## Automatic checks

### Linux (cron)

Check every night and update only when needed:

```cron
# m h dom mon dow  command
30 5 * * *  cd /srv/etlegacy && vanguard-update --check -q || { [ $? -eq 10 ] && ./stop-server.sh && vanguard-update && ./start-server.sh; }
```

`stop-server.sh` / `start-server.sh` stand for however you run the
server (systemd unit, screen session, ...). If you only want a
notification, drop the update part:

```cron
0 * * * *  vanguard-update --etl-dir /srv/etlegacy --check -q
```

cron mails the output to you, and `-q` keeps it silent while you are up
to date. The anonymous GitHub API allows 60 requests per hour per IP;
set `GITHUB_TOKEN` (a token without any scopes is enough) if several
servers share one IP.

### Windows (Task Scheduler)

Create a basic task that runs, for example daily:

- Program: `C:\Python313\python.exe` (or the `vanguard-update.exe`
  that pipx put into `%USERPROFILE%\.local\bin`)
- Arguments: `C:\etl\vanguard_update.py --etl-dir C:\etl --check -q`

The task history shows the exit code (`0x0` = up to date, `0xA` = 10 =
update available). Run the actual update while the server is stopped.

## What it changes

Inside `vanguard/` the updater only manages these files:

- the versioned mod pk3 `vanguard_vX.Y.Z.pk3` or
  `vanguard_v000.015.001.pk3` (v0.15.1+; other pk3s, such as an
  own `vanguard_maps.pk3`, are not touched),
- the game modules `qagame*` and `tvgame*` for all platforms, and the
  loose `cgame*` / `ui*` modules of pre-0.8.0 releases,
- `description.txt`,
- the Omni-bot files under `omni-bot/` as shipped in the release.
  `omni-bot/et/user/` and `omni-bot/et/logs/` are only created when
  missing, never overwritten.

Everything else (`server.cfg`, other `.cfg` files, logs, telemetry,
own waypoints) is never written, moved or deleted, even if a release
archive contained such a file.

Stale files are removed (into the backup): older `vanguard_v*.pk3`
files and modules that the new release no longer ships. With v0.8.0
this removes the loose `cgame` / `ui` modules, which now live in the
pk3 only. If you deleted the modules of platforms you do not run, an
update brings them back; that is harmless.

How an update runs:

1. Ask the GitHub API for the release and its `vanguard-<ver>-server.zip`.
2. Download it into a temporary folder inside the server directory.
3. Compare its SHA-256 with the `digest` GitHub lists for the asset. No
   digest → stop (unless `--no-verify`).
4. Check and extract the archive: no absolute paths, no `..`, no
   symlinks, size and entry limits.
5. Move each file that will be replaced or removed into
   `vanguard-backup-<oldversion>-<timestamp>/` (next to `vanguard/`),
   then move the new file into place. Both live on the same filesystem,
   so every step is an atomic rename. If a step fails, the files
   already swapped are put back automatically.
6. Delete backups beyond `--keep-backups`.

Nothing in `vanguard/` changes before steps 1-4 have succeeded.

## Rollback

```bash
vanguard-update --rollback
```

restores the newest backup: it deletes the files the update added
(e.g. the new pk3), moves the old files back and marks the backup as
restored. Running it again goes back one more update, as long as older
backups exist. Restart the server afterwards.

Each backup folder contains `backup.json` (versions, file lists) and a
`files/` folder with the previous files, so a manual restore is also
possible.

## Development

```bash
cd updater
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
python -m pytest
```

The tests build fake release archives in memory and replace all HTTP
calls, so they never use the network. CI
([`updater-ci.yml`](../.github/workflows/updater-ci.yml)) runs them on
Linux and Windows with Python 3.10 and 3.13.

## License

GPL-3.0-or-later, like the rest of this repository.
