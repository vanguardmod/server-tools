# config-builder

Desktop GUI tool for generating and validating VanguardMod `server.cfg`
files. Save server admins the pain of hand-editing cvars in a text editor.

**Status:** latest release **v0.12.0** (`config-builder-v0.12.0`: the
cvar database follows mod v0.16.0 - the 29 Hide 'n Seek cvars
`vg_fun_hns*`, the server banner cvars `vg_banners*`, the admin
permissions `banner` and `leveledit` in the levels editor, and
`vg_fun_tripmines_classes` marked deprecated). v0.11.0: the
cvar database follows mod v0.15.0 - the trip mine cvars
`vg_fun_tripmines*`, the mod's own progress database `vg_progressdb`,
`g_luaModuleList`, and XP save, prestige, skill rating and Lua scripts
are no longer greyed out as "not in release builds"). v0.10.2: a
live preview draws server name, MOTD and admin greetings in the real ET
colours while you type; admin rights `war` and `insanity` for mod
v0.14.0). v0.10.1: the
presets write `g_customConfig ""`, so ETLegacy's
`configs/defaultpublic.config` no longer resets class limits, warmup and
team balance at every map start; the cup preset adds `sv_wh_active 1`
and `g_pronedelay 1`; the validator warns when `defaultpublic` would
override a cfg's values). v0.10.0 was the
first release built in **Go**: a native program that opens in under a
second and switches pages instantly — measured about 2.4x faster to the
first window and 4x faster to the Fun Mode page than the Python
version; an always-visible cvar search above the category list
(Ctrl+F); save and load your own profile files; a Copy button under
the preview; the same CLI, byte for byte. Earlier releases: v0.9.x
added the first cvar search and every fun-mode setting of VanguardMod
v0.13.0, v0.8.0 admin system phase 2, v0.7.0 the admin system and the
levels file editor, v0.6.x all ETLegacy 2.83.2 server cvars and the
bilingual English/German UI). GUI plus a scriptable CLI (`generate`,
`validate`, `list-profiles`, `list-cvars`, `diff`, `admin-levels`); cvar
database and profiles live in YAML — see [CHANGELOG](CHANGELOG.md).
Bilingual: English and German (**Deutsch: siehe
[README.de.md](README.de.md)**).

## Download

Prebuilt binaries — one self-contained file, nothing to install — are
attached to every GitHub Release of this repository: pick the newest
`config-builder-v*` release on the
[Releases page](https://github.com/vanguardmod/server-tools/releases).
Asset names follow `vanguard-config-builder-<platform>-<version>[.exe]`:

| Platform | Asset (`<version>` e.g. `v0.12.0`) | GUI | Notes |
|---|---|---|---|
| Linux x64 | `vanguard-config-builder-linux-x64-<version>` | yes | always included; glibc 2.35+ (Ubuntu 22.04+, Debian 12+), desktop libraries see below |
| Linux ARM64 (aarch64) | `vanguard-config-builder-linux-arm64-<version>` | yes | Raspberry Pi 3/4/5 with 64-bit OS, ARM servers; glibc 2.35+ |
| Linux x86 (32-bit, i386/i686) | `vanguard-config-builder-linux-x86-<version>` | **CLI only** | static, runs on any 32-bit x86 Linux |
| Linux ARMv7 (32-bit ARM, armhf) | `vanguard-config-builder-linux-armv7-<version>` | **CLI only** | Raspberry Pi with 32-bit OS; static |
| Windows x64 | `vanguard-config-builder-windows-x64-<version>.exe` | yes | always included |
| Windows x86 (32-bit) | `vanguard-config-builder-windows-x86-<version>.exe` | yes | 32-bit Windows 10/11 |
| Windows ARM64 | `vanguard-config-builder-windows-arm64-<version>.exe` | **CLI only** | Windows 11 on ARM (Snapdragon etc.); console program |
| macOS Apple Silicon | `vanguard-config-builder-macos-arm64-<version>` | yes | M1 and newer, macOS 11+ |
| macOS Intel | `vanguard-config-builder-macos-x64-<version>` | yes | Intel Macs, macOS 11+ |

Linux x64 and Windows x64 are in every release. The other binaries are
built in the same release run but attached as soon as their build
finishes; if one is missing from a release (e.g. a macOS runner was
cancelled), it can be added later without a new release — the release
notes always list exactly the files that are attached.

**CLI only** (since v0.10.0): the graphical editor needs OpenGL and a C
toolchain for the target, which these three platforms do not have in
the release build. Their binaries contain every subcommand (`generate`,
`validate`, ...) — what a server needs. Started without a subcommand
they print "This build of the config builder has no GUI" and exit
with `3`. Up to v0.9.1 these platforms had a GUI build (PyInstaller).

**Linux GUI requirements:** glibc 2.35 or newer and the usual desktop
libraries — OpenGL, X11 and the Wayland client library. On
Debian/Ubuntu these are `libgl1 libx11-6 libwayland-client0
libxcursor1 libxrandr2 libxinerama1 libxi6`, present on any desktop
install. On a server without a desktop just use the subcommands: they
need none of these libraries.

**Any other system** (FreeBSD, musl/Alpine, older glibc, other CPUs):
build it from source with Go — see [Run from source](#run-from-source).

Run the binary without arguments for the GUI, or with a subcommand for
the CLI. On Linux and macOS make it executable first:

```bash
chmod +x vanguard-config-builder-linux-x64-v0.12.0
./vanguard-config-builder-linux-x64-v0.12.0 generate --profile cup -o server.cfg
./vanguard-config-builder-linux-x64-v0.12.0 validate server.cfg
```

The macOS binaries are not notarized by Apple. After downloading,
clear the quarantine flag once (or allow the binary under System
Settings → Privacy & Security):

```bash
xattr -d com.apple.quarantine vanguard-config-builder-macos-arm64-v0.12.0
```

The Windows x64 and x86 binaries are built as GUI programs: CLI
subcommands work, but an interactive `cmd`/PowerShell window does not
show their output. Redirect it to see it (`... validate server.cfg >
result.txt`). The CLI-only Windows ARM64 binary is a normal console
program. (The Windows x64 "folder version" zip of v0.6.1–v0.9.1 is
gone: the Go `.exe` has nothing to unpack and starts at once.)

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
| `3` | IO / configuration error (file or profile not found, …); also a CLI-only build started without a subcommand |

Severity levels exist since v0.4.0. Details: [CLI Usage](docs/CLI_USAGE.md#severity-levels).

## Features (current)

- **English and German UI** — every menu, dialog, validator message,
  profile name and all ~490 cvar descriptions/labels. See
  [Language](#language--sprache) below.
- Editor with one page per section (a section list on the left),
  covering every server-side cvar of ETLegacy 2.83.2 plus VanguardMod's
  own — about 490 cvars. Every field shows a short explanation under
  the input; hovering over the name or the description, or clicking the
  (i) button next to the input, shows the full text, default and
  range/flags. The form scrolls with the mouse wheel. Sections:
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
    `report (T)` (0.8) and `bot (I)` (Omni-bot control, mod v0.14.0;
    0.10). Starts with the mod's six default levels (since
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
- Cvars that VanguardMod release builds compile out or ignore
  (debug-only bot swap; the engine database `db_mode` / `db_uri`, which
  the mod never uses because it keeps XP save, prestige and rating in
  its own `vg_progressdb` file; Omni-Bot on linux-armv7) are greyed with an orange note ("Not available in
  VanguardMod release builds" / "No effect ..."), never written at their
  default, and the validator warns when one is set (0.8). The marks come
  from the manual's `reference.json`; `tools/sync_release_status.py`
  refreshes the snapshot the tests compare against. Since mod v0.15.0
  the release builds carry SQLite and Lua, so Lua, skill rating,
  prestige and XP save are no longer marked; `vg_progressdb` is checked
  against the mod's file-name rule (plain name ending in `.db`)
- Three built-in profile templates: Cup/Tournament, Public Server,
  Practice/Scrim
- Live preview pane that re-renders the `server.cfg` as you type
  (read-only), with **Refresh**, **Copy** (to the clipboard) and
  **Export...** below it
- Real-time validation (range checks, enum membership, basic
  cross-cvar sanity rules) with two severity levels: **errors** (red —
  the config is broken) and **warnings** (orange — works, but probably
  unintended); the panel title counts both. On the CLI only errors make
  `validate` / `generate` exit `2`; `--warnings-as-errors` makes
  warnings fail too
- Import existing `server.cfg` files and edit them (cvar names are
  matched case-insensitively, `//` inside quoted values is kept)
- Export with optional metadata header (date, profile, tool version)
- Tooltips on every cvar field (hover the name or description, or click
  the (i) button next to the input): full description, default, range / options, prerequisites, `since_version`
- Cross-cvar checks declared in `data/cvars.yaml` (`requires` per cvar,
  `rules:` list) with a live "needs X=V" hint in the GUI; while the
  prerequisite is unmet the cvar name is greyed (0.9.1), the row stays
  visible and editable
- **Search** (0.10.0): a search field above the category list, always
  visible. **Ctrl+F** (Cmd+F on macOS) or File → Find cvar... puts the
  cursor in it. It searches every category at once — cvar name,
  English and German description, option / flag labels and the
  category name; all typed words must match, name hits rank first. The
  hits replace the category list: the matching text is highlighted and
  each hit names its category. Clicking a hit (or Enter for the first
  one) opens the category, scrolls to the cvar, flashes its name and
  puts the cursor in its input; **Esc** or the X button clears the
  search and brings the category list back. (0.9.1 had the first
  version as a separate search window.)
- **Own profile files** (0.10.0): Profile → Save profile... writes the
  current values — only those that differ from the defaults — as a
  profile YAML ([Profile Format](docs/PROFILE_FORMAT.md)); Profile →
  Load profile file... applies such a file again (also one with
  `extends: cup` etc.)
- Keyboard: Ctrl+F search, Esc clear the search, Ctrl+Q quit (Cmd on
  macOS)
- VanguardMod version badges and deprecation markers per cvar
- `admin-levels generate|validate` on the CLI: write the default levels
  file or check / normalise an existing one — see
  [CLI Usage](docs/CLI_USAGE.md#admin-levels--the-admin-levels-file-07)
- VanguardMod logo as window icon, and a Help → About window with the
  logo, version, clickable project links (website, mod, server tools,
  manual) and credits

## Features (planned — TODO markers in code)

(Already done: YAML cvar database and profiles with inheritance,
headless CLI for CI/Ansible, cfg diff — see the features above and the
[CLI Usage](docs/CLI_USAGE.md).)

- Multi-server tab mode
- Side-by-side diff view in the GUI

## Run from source

The release binaries need nothing else. To build one yourself — for a
platform without a release binary, or to work on the code — you need
**Go 1.24 or newer** (CI builds with Go 1.27). The Go module root is
`config-builder/`; the cvar database, profiles, translations and logo
are embedded into the binary at build time.

```bash
cd config-builder
go build ./cmd/vanguard-config-builder            # GUI + CLI
./vanguard-config-builder                          # GUI
./vanguard-config-builder --help                   # CLI subcommands

# CLI only: no cgo, no C compiler, cross-compiles anywhere
CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder
GOOS=linux GOARCH=arm GOARM=7 CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder
```

The GUI build uses [Fyne](https://fyne.io) and needs cgo, i.e. a C
compiler, and on Linux the OpenGL, X11 and Wayland development headers.
On Debian/Ubuntu:

```bash
sudo apt install gcc pkg-config libgl1-mesa-dev xorg-dev libwayland-dev libxkbcommon-dev wayland-protocols
```

(the same list as the `gui-build` job in
`.github/workflows/config-builder-ci.yml`). Windows needs a MinGW gcc,
macOS the Xcode command line tools. Without cgo (`CGO_ENABLED=0`) the
build silently becomes CLI only, like `-tags nogui`.

The GUI opens with the default values pre-filled.

**Legacy Python version (until it is removed).** The previous
Python/tkinter implementation is still in `src/vanguard_config_builder/`
— it produces the reference output the Go port is checked against (see
[Development](#development)) and will be deleted once the Go release
is verified. It needs Python 3.10+ with Tkinter:

```bash
cd config-builder
python -m venv .venv && . .venv/bin/activate
pip install -e .
vanguard-config-builder            # Python GUI (tkinter)
```

It has no search field, no profile files and no Copy button; new
features land only in Go.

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

Looking for one setting among ~490? Press **Ctrl+F**, type part of its
name or description (e.g. `tyranny`) and press Enter: the editor opens
the right category and puts the cursor in that field.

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
  new cvars and categories to `data/cvars.yaml` (then rebuild: the
  data is embedded in the binary).
- [Profile Format](docs/PROFILE_FORMAT.md) — how profile inheritance
  works and how to write your own `data/profiles/<name>.yaml`.
- [CLI Usage](docs/CLI_USAGE.md) — every subcommand, every flag, with
  real-world Ansible / CI examples.
- [Translations](docs/TRANSLATIONS.md) — how the English/German catalogue
  works and what to do when you add a string or a cvar.

## Development

### Build, lint and test (Go)

The same checks as CI (`go-core` and `gui-build` jobs):

```bash
cd config-builder
test -z "$(gofmt -l .)"                                   # formatting
go vet ./...
go run honnef.co/go/tools/cmd/staticcheck@2026.2.2 ./...   # pinned like CI
CGO_ENABLED=0 go test ./...       # core, CLI and parity tests (no GUI)
go test ./internal/gui/...        # GUI logic, headless (needs cgo + headers)
```

The CLI is checked against goldens recorded from the Python version,
byte for byte: `internal/parity` compares the Go output with
`internal/parity/testdata/golden/`, which `tools/make_golden.py`
generates from the Python package (Python 3.13.5, because argparse's
help text differs between versions). After a change to the data files
or to shared behaviour, refresh them with `python tools/make_golden.py`;
the CI job `golden` fails when they are out of date.

### Python checks (legacy, until removed)

```bash
cd config-builder
pip install -r requirements-dev.txt
python -m pytest tests/ -v
ruff check .
```

The Python tests still run in CI. Two of them guard data shared with Go
and stay relevant: `tests/test_i18n.py` (every English text, including
the `i18n.T`/`i18n.N` literals of the Go code, has a German entry) and
the catalogue tests over `data/cvars.yaml`.

### Project layout

```
config-builder/
├── go.mod, version.go          module root; version.go embeds VERSION
├── cmd/vanguard-config-builder/
│   ├── main.go                 entry point: CLI, or GUI without subcommand
│   └── gui_enabled.go          links the GUI when cgo is on and no "nogui" tag
├── internal/
│   ├── cli/                    subcommands, flags, exit codes
│   ├── argparse/               the parts of Python's argparse the CLI needs
│   │                           (help and errors match the Python version)
│   ├── catalog/                load + check data/cvars.yaml
│   ├── profiles/               profile YAMLs, inheritance, profile files
│   ├── cfg/                    values <-> server.cfg text
│   ├── validate/, rules/       per-cvar checks, requires / cross-cvar rules
│   ├── issues/                 error / warning severities
│   ├── adminlevels/            admin levels file: parse / check / write
│   ├── search/, tooltip/       cvar search and tooltip text
│   ├── i18n/                   English/German lookup (i18n.T), language
│   │                           selection, settings.json
│   ├── value/, pyfmt/, pyjson/, pyyaml/
│   │                           value model and Python-identical formatting
│   ├── parity/                 Go vs. Python golden tests
│   └── gui/                    Fyne GUI (pages, search, preview, admin
│                               levels editor, About)
├── src/vanguard_config_builder/
│   ├── data/                   cvars.yaml, profiles/*.yaml, locale/de.yaml
│   │                           (embedded by data/embed.go)
│   ├── assets/                 emblem PNGs + favicon.ico (assets/embed.go)
│   └── ...                     legacy Python implementation
├── tests/                      Python tests (incl. i18n check over Go)
└── tools/                      make_golden.py, sync_release_status.py, ...
```

The data and the images stay under `src/vanguard_config_builder/` while
both implementations exist (`go:embed` cannot reach outside a package
directory, so small `embed.go` files sit next to them). The images in
`assets/` are copies of the website's generated brand set
(`public/images/brand/` in the website repo, made from the master logo
`docs/images/logo.png` in the docs repo); re-copy them from there when
the logo changes. On Windows `favicon.ico` also becomes the `.exe` icon
(`.github/scripts/config-builder-winres.sh`).

### Versioning and releases

This tool follows the monorepo tag-prefix convention:

- Version is stored in `VERSION` (single line, e.g. `v0.1.0`)
- Tags are pushed as `config-builder-v<MAJOR>.<MINOR>.<PATCH>`
- Pushing such a tag triggers `.github/workflows/config-builder-release.yml`,
  which builds the binaries (Go since v0.10.0; older tags keep the
  PyInstaller recipe when a missing binary is backfilled) and creates a
  GitHub Release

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
