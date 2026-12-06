# config-builder

Desktop GUI tool for generating and validating VanguardMod `server.cfg`
files. Save server admins the pain of hand-editing cvars in a text editor.

**Status:** latest release **v0.9.1** (`config-builder-v0.9.1`: "Find
cvar" search, File menu / Ctrl+F, across all categories by name and
English or German description; names of cvars whose prerequisite is
unmet are greyed. v0.9.0: every
fun-mode setting of VanguardMod v0.13.0 — explosives & projectiles,
sprees and insanity, admin fun command rights and `vg_fun_tyranny`,
play dead / poison / dog tags / hurt speed, items & classes — with
`since_version` v0.13.0; v0.9.0: `since_version` v0.11.0; v0.8.0: admin
system phase 2 — rights `finger`/`seen`/`adminchat`/`report`, the new
default levels and `vg_admin_historyexpire`; fun-mode `vg_fun_gravity`
and `vg_fun_mapsettings`; cvars that VanguardMod release builds lack or
ignore are marked; v0.7.0 brought the admin system and the levels file
editor, v0.6.x all ETLegacy 2.83.2 server cvars, the bilingual
English/German UI and a much faster start-up). GUI plus a
scriptable CLI (`generate`, `validate`,
`list-profiles`, `list-cvars`, `diff`, `admin-levels`); cvar database and profiles live
in YAML — see [CHANGELOG](CHANGELOG.md). Bilingual: English and German
(**Deutsch: siehe [README.de.md](README.de.md)**).

## Download

Prebuilt single-file binaries (no Python needed) are attached to every
GitHub Release of this repository — pick the newest
`config-builder-v*` release on the
[Releases page](https://github.com/vanguardmod/server-tools/releases).
Asset names follow `vanguard-config-builder-<platform>-<version>[.exe]`:

| Platform | Asset (`<version>` e.g. `v0.9.1`) | Notes |
|---|---|---|
| Linux x64 | `vanguard-config-builder-linux-x64-<version>` | always included; glibc 2.35+ (Ubuntu 22.04+, Debian 12+) |
| Linux ARM64 (aarch64) | `vanguard-config-builder-linux-arm64-<version>` | Raspberry Pi 3/4/5 with 64-bit OS, ARM servers; glibc 2.35+ |
| Linux x86 (32-bit, i386/i686) | `vanguard-config-builder-linux-x86-<version>` | glibc 2.36+ (Debian 12+) |
| Linux ARMv7 (32-bit ARM, armhf) | `vanguard-config-builder-linux-armv7-<version>` | Raspberry Pi with 32-bit OS; glibc 2.36+ |
| Windows x64 | `vanguard-config-builder-windows-x64-<version>.exe` | always included |
| Windows x64, folder version | `vanguard-config-builder-windows-x64-<version>.zip` | since v0.6.1; **starts faster** — see below |
| Windows x86 (32-bit) | `vanguard-config-builder-windows-x86-<version>.exe` | 32-bit Windows 10/11 |
| Windows ARM64 | `vanguard-config-builder-windows-arm64-<version>.exe` | Windows 11 on ARM (Snapdragon etc.) |
| macOS Apple Silicon | `vanguard-config-builder-macos-arm64-<version>` | M1 and newer |
| macOS Intel | `vanguard-config-builder-macos-x64-<version>` | Intel Macs |

Linux x64 and Windows x64 are in every release. The other binaries are
built in the same release run but attached as soon as their build
finishes; if one is missing from a release (e.g. a macOS runner was
cancelled), it can be added later without a new release — the release
notes always list exactly the files that are attached. Older releases
(up to v0.4.0) shipped only Linux x64, Windows x64 and macOS arm64
unless backfilled.

**Any other system** (FreeBSD, musl/Alpine, older glibc, other CPUs):
run from source with Python 3.10 or newer — see
[Run from source](#run-from-source). The tool itself is pure Python;
it runs wherever Python, Tkinter, PyYAML and pydantic can be installed.

Run the binary without arguments for the GUI, or with a subcommand for
the CLI. On Linux and macOS make it executable first:

```bash
chmod +x vanguard-config-builder-linux-x64-v0.9.1
./vanguard-config-builder-linux-x64-v0.9.1 generate --profile cup -o server.cfg
./vanguard-config-builder-linux-x64-v0.9.1 validate server.cfg
```

The macOS binaries are not notarized by Apple. After downloading,
clear the quarantine flag once (or allow the binary under System
Settings → Privacy & Security):

```bash
xattr -d com.apple.quarantine vanguard-config-builder-macos-arm64-v0.9.1
```

**Windows: slow start?** The single `.exe` unpacks its bundled
Python, Tcl/Tk and data files into a temporary folder on every start,
and the virus scanner checks each of those files — that can take a few
seconds. The folder version (`…-windows-x64-<version>.zip`, from v0.6.1)
skips this: unzip it anywhere and start
`vanguard-config-builder\vanguard-config-builder.exe`; keep the
`_internal` folder next to it. Same program, same features. (v0.6.1 also
trimmed the single `.exe` from ~1000 to ~270 unpacked files.)

The Windows binaries are built as GUI programs: CLI subcommands work,
but an interactive `cmd`/PowerShell window does not show their output.
Redirect it to see it (`... validate server.cfg > result.txt`), or run
from source for interactive CLI use.

### Validation severities and exit codes

`validate` (and `generate`, which validates before writing) reports each
problem as an **error** — the config is broken: wrong type, out of
range, invalid option, out-of-order thresholds — or a **warning** — it
works but is probably unintended: unknown cvar, a setting ignored
because its prerequisite is off, a deprecated cvar, an unusual
combination.

| Exit | Meaning |
|---|---|
| `0` | No errors (warnings are printed) |
| `2` | Errors found — or any issue with `--warnings-as-errors` |
| `3` | IO / configuration error (file or profile not found, …) |

Severity levels exist since v0.4.0. Details: [CLI Usage](docs/CLI_USAGE.md#severity-levels).

## Features (current)

- **English and German UI** — every menu, dialog, validator message,
  profile name and all ~300 cvar descriptions/labels. See
  [Language](#language--sprache) below.
- Editor with one page per section (a section list on the left),
  covering every server-side cvar of ETLegacy 2.83.2 plus VanguardMod's
  own — about 300 cvars. Every field shows a short explanation under
  the input; hovering shows the full text, default and range/flags. The
  form scrolls with the mouse wheel. Sections:
  - Server Identity — name, MOTD lines, passwords, master servers
  - Network & Netcode — sv_fps, slots, rates, pings, timeouts, antilag,
    fixed physics, sockets, VanguardMod netcode profile
  - Security & Moderation — referee/shoutcaster/private passwords, IP
    bans, GUID check, flood and DRDoS protection, complaints, idle kicks
  - Server Admin — the VanguardMod admin system (mod v0.10.0): master
    switch, levels/database/log file names, warning expiry and limit
    (0.7); name-history retention `vg_admin_historyexpire` (`90d`,
    `perm` or `off`; admin phase 2, 0.8). Below it, **Admin levels file** edits `vg_adminlevels.cfg`:
    a list of levels, name, greeting (`[n]` = player name, `[l]` = level
    name, with a preview) and one checkbox per permission (`kick (k)`,
    `ban (b)`, ... `immune (!)`; hover for what it grants), including the
    admin phase 2 rights `finger (F)`, `seen (E)`, `adminchat (A)` and
    `report (T)` (0.8). Starts with the mod's six default levels (since
    0.8 the phase 2 template: Guest also `report`, Regular `seen`,
    Moderator `finger` and `adminchat`); checks duplicate numbers, unknown
    permissions and lengths live; imports/exports the file and by
    default writes it next to `server.cfg` on export (under the name in
    `vg_adminlevels`; asks before replacing a different file). The admin
    database `vg_admin.db` is the server's and is never written
  - Warmup & Match — warmup, timelimit, match_* rules, stopwatch,
    intermission, Last Man Standing
  - Gameplay — respawn waves, charge times, lives, revives, shove,
    speed/gravity/knockback, friendly fire
  - Teams & Limits — class and heavy-weapon limits (number or `N%`),
    team size, balancing, fireteams
  - Voting — every `vote_allow_*`, vote limit/percentage, vote flags
  - Maps & Campaign — game type, campaign file, map configs, map voting
  - XP, Skills & Ratings — skill levels, skill rating, prestige, XP save,
    GeoIP flags, database
  - Logging, Demos & IRC — game/console log, server demos, ETLTV, IRC
  - Downloads — sv_pure, in-game and HTTP downloads
  - Bots (Omni-bot)
  - Engine, Lua & Debug — memory, watchdog, Lua modules, debug switches
  - Hitbox / Combat, Anti-Cheat & Dev, Fun Mode (vg_fun), WolfGuard —
    VanguardMod's own cvars. Fun Mode covers falldamage, double-jump,
    fast reload, throwing knives and the fun-mode feature pack (shove,
    goomba stomp, weapon wars, headshot-only, instagib, infinite sprint,
    low gravity, regeneration, knockback, body dragging), free player
    gravity `vg_fun_gravity` (0 = off or 100–1600) and the map settings
    switch `vg_fun_mapsettings` (0.8); every
    `vg_fun_*` cvar is cup-locked, so the validator warns when one is
    changed while `vg_fun` is 0
- Flag cvars (`g_misc`, `g_protect`, `sv_protect`, `omnibot_flags`, ...)
  as one checkbox per flag
- Clean output: the preview and the exported file only contain cvars
  that differ from their default; tick "Write all cvars (incl.
  defaults)" for a full dump
- Read-only / command-line-only / cheat-protected cvars are known: a cfg
  that sets one gets a warning that explains why the line does nothing
- Cvars that VanguardMod release builds compile out or stub (Lua, skill
  rating, prestige, XP save, the database, debug-only bot swap; Omni-Bot
  on linux-armv7) are greyed with an orange note ("Not available in
  VanguardMod release builds" / "No effect ..."), never written at their
  default, and the validator warns when one is set (0.8). The marks come
  from the manual's `reference.json`; `tools/sync_release_status.py`
  refreshes the snapshot the tests compare against
- Three built-in profile templates: Cup/Tournament, Public Server,
  Practice/Scrim
- Live preview pane that re-renders the `server.cfg` as you type
- Real-time validation (range checks, enum membership, basic
  cross-cvar sanity rules) with two severity levels: **errors** (red —
  the config is broken) and **warnings** (orange — works, but probably
  unintended); the panel title counts both. On the CLI only errors make
  `validate` / `generate` exit `2`; `--warnings-as-errors` makes
  warnings fail too
- Import existing `server.cfg` files and edit them (cvar names are
  matched case-insensitively, `//` inside quoted values is kept)
- Export with optional metadata header (date, profile, tool version)
- Tooltips on every cvar field (hover or keyboard focus): full
  description, default, range / options, prerequisites, `since_version`
- Cross-cvar checks declared in `data/cvars.yaml` (`requires` per cvar,
  `rules:` list) with a live "needs X=V" hint in the GUI; while the
  prerequisite is unmet the cvar name is greyed (0.9.1), the row stays
  visible and editable
- **Find cvar** (File → Find cvar..., Ctrl+F, 0.9.1): searches every
  category at once by cvar name, English and German description and
  option / flag labels; Enter or a double-click opens the category,
  scrolls to the row and flashes the name
- VanguardMod version badges and deprecation markers per cvar
- `admin-levels generate|validate` on the CLI: write the default levels
  file or check / normalise an existing one — see
  [CLI Usage](docs/CLI_USAGE.md#admin-levels--the-admin-levels-file-07)
- Live reload of `cvars.yaml` and the profile YAMLs (File → Reload
  cvars & profiles, Ctrl+R) without restarting the GUI
- VanguardMod logo as window icon, and a Help → About window with the
  logo, version, clickable project links (website, mod, server tools,
  manual) and credits

## Features (planned — TODO markers in code)

(Already done: YAML cvar database and profiles with inheritance,
headless CLI for CI/Ansible, cfg diff — see the features above and the
[CLI Usage](docs/CLI_USAGE.md).)

- Modern look (customtkinter or PySide6)
- Multi-server tab mode
- Side-by-side diff view in the GUI

## Requirements

- Python 3.10 or newer
- Tkinter (ships with Python on Windows/macOS; on Linux you may need
  `sudo apt install python3-tk` or your distro's equivalent)

Only needed when running from source (the release binaries bundle
everything). Runtime dependencies — PyYAML and pydantic — are declared
in `pyproject.toml` and installed by pip.

## Run from source

```bash
cd config-builder
python -m venv .venv && . .venv/bin/activate
pip install -e .
vanguard-config-builder            # GUI
vanguard-config-builder --help     # CLI subcommands
```

`python -m vanguard_config_builder` launches the GUI too. The GUI opens
with the default values pre-filled.

## Quick walkthrough

1. Click **Cup / Tournament** in the Quick Profile bar — every field
   updates and the preview on the right re-renders
2. Pick **Server Identity** in the section list and replace the
   placeholder `sv_hostname` ("VanguardMod Server") and set
   `rconpassword`; leave `g_password` empty for a public server
3. Watch the validation panel below the preview — it lists problems
   the moment you set an out-of-range value: errors in red, warnings
   in orange, with the counts in the panel title
4. Click **Export...** to save to disk

To round-trip an existing config: **File → Import server.cfg...**,
edit, then **File → Export server.cfg...**.

## Language / Sprache

The GUI and the CLI speak English and German. The language is picked in
this order (first match wins):

1. CLI flag `--lang en|de` (before or after the subcommand, e.g.
   `vanguard-config-builder --lang de validate server.cfg`)
2. environment variable `VGM_LANG=en|de`
3. the choice made in the GUI menu **Language / Sprache** — it switches
   at once (values and the open section are kept) and is saved to
   `settings.json` in your config directory (`%APPDATA%\vanguard-config-builder`
   on Windows, `~/Library/Application Support/vanguard-config-builder` on
   macOS, `$XDG_CONFIG_HOME` or `~/.config/vanguard-config-builder` elsewhere)
4. the OS language: any German locale (`de*`) → German, else English

What stays English on purpose: cvar names; the generated `server.cfg`
including its comments (cfg files are shared between communities and
tools); the CLI's `[error]`/`[warning]` tags and `list-cvars --format json`
(stable for scripts/grep); argparse's built-in "usage:" phrases.

**Every user-visible string needs EN + DE.** Translations live in
`src/vanguard_config_builder/data/locale/de.yaml` (English text →
German text). `tests/test_i18n.py` fails when a new UI string, cvar
description, enum/bitmask label, rule message, profile text or Go
`i18n.T("...")` literal has no
German entry, so add the German line in the same change. Details:
[Translations](docs/TRANSLATIONS.md).

## Documentation

For server admins extending the tool or scripting it from CI / Ansible:

- [Cvar Database Schema](docs/CVAR_DATABASE_SCHEMA.md) — how to add
  new cvars and categories to `data/cvars.yaml` without touching Python.
- [Profile Format](docs/PROFILE_FORMAT.md) — how profile inheritance
  works and how to write your own `data/profiles/<name>.yaml`.
- [CLI Usage](docs/CLI_USAGE.md) — every subcommand, every flag, with
  real-world Ansible / CI examples.
- [Translations](docs/TRANSLATIONS.md) — how the English/German catalogue
  works and what to do when you add a string or a cvar.

## Development

### Running the smoke tests

```bash
cd config-builder
pip install -r requirements-dev.txt
python -m pytest tests/ -v
ruff check .
```

The tests stub tkinter so they run in headless CI environments.

### Project layout

```
src/vanguard_config_builder/
├── cli.py            CLI entry point (no subcommand -> GUI)
├── i18n.py           English/German lookup (_()), language selection,
│                     settings.json
├── core/             pure logic, no tkinter
│   ├── cvar_database.py   load + schema-check data/cvars.yaml
│   ├── profiles.py        profile YAML loading / inheritance
│   ├── cfg_generator.py   values -> server.cfg text
│   ├── cfg_parser.py      server.cfg text -> values
│   ├── validator.py       per-cvar checks, delegates to rules.py
│   ├── rules.py           requires / deprecated / cross-cvar rules
│   ├── admin_levels.py    admin levels file: parse / check / write
│   └── issues.py          Issue type + error/warning severities
├── gui/              tkinter front-end
│   ├── about.py           Help → About dialog (links, credits)
│   ├── admin_levels_page.py  "Admin levels file" editor page
│   └── branding.py        window icon / logo loading (Tk PNG, no Pillow)
├── assets/           brand images: emblem PNGs + favicon.ico
└── data/             cvars.yaml + profiles/*.yaml + locale/de.yaml
```

The images in `assets/` are copies of the website's generated brand set
(`public/images/brand/` in the website repo, made from the master logo
`docs/images/logo.png` in the docs repo). Re-copy them from there when
the logo changes. They ship as package data (`pyproject.toml`) and via
the PyInstaller build recipe (`packaging/vanguard-config-builder.spec`); if they are missing the GUI
still starts, just with the stock Tk icon and no logo.

### Go port (in progress)

A Go implementation of core + CLI lives next to the Python package
(`go.mod` in `config-builder/`, `cmd/vanguard-config-builder/`,
`internal/...`; the data files are embedded from
`src/vanguard_config_builder/data/`). Its output must match the Python
version byte for byte:

```bash
cd config-builder
CGO_ENABLED=0 go test ./...          # unit + parity tests
go run ./cmd/vanguard-config-builder --help
python tools/make_golden.py          # after a Python change: refresh goldens
```

`internal/parity/testdata/golden/` is generated from the Python package
(Python 3.13, because argparse's help layout differs between versions);
CI fails if it is out of date.

### Versioning and releases

This tool follows the monorepo tag-prefix convention:

- Version is stored in `VERSION` (single line, e.g. `v0.1.0`)
- Tags are pushed as `config-builder-v<MAJOR>.<MINOR>.<PATCH>`
- Pushing such a tag triggers `.github/workflows/config-builder-release.yml`,
  which builds artifacts and creates a GitHub Release

Release procedure:

```bash
# 1. Bump VERSION
echo "v0.5.0" > config-builder/VERSION

# 2. Update CHANGELOG.md (Keep a Changelog format)

# 3. Commit and push to main; wait for CI green
git add config-builder/VERSION config-builder/CHANGELOG.md
git commit -m "chore(config-builder): release 0.5.0"
git push origin main

# 4. Tag and push
git tag -a config-builder-v0.5.0 -m "config-builder v0.5.0"
git push origin config-builder-v0.5.0
```

## License

GPL-3.0-or-later — see [../LICENSE](../LICENSE).
