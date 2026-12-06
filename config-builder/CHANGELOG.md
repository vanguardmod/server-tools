# Changelog

All notable changes to **config-builder** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tags follow the monorepo prefix convention: `config-builder-vMAJOR.MINOR.PATCH`.

## [Unreleased]

## [0.12.0] — 2026-12-06

Cvar database for mod v0.16.0 (released 2026-12-06).

<!-- The two "Added" entries below were merged into the [0.11.0] section by mistake
     (merge-conflict resolution after that tag); config-builder v0.11.0 did not ship them. -->

### Added

- **Hide 'n Seek (mod v0.16.0).** The catalogue knows the 29
  `vg_fun_hns*` cvars of the new fun mode (one team hides, the other
  seeks; seekers frozen and blind in the hide phase, infection, taunts,
  XP, Omni-bot handling): master switch, phase times, round limit,
  pick / team mode, infection, speeds, the two loadout words (weapon-war
  words or `class`), taunt bitmask, sound and timing, XP rewards and the
  bots mode. Defaults and ranges equal the mod's table
  (`src/game/bg_vg_hns.c`); every sub-cvar requires `vg_fun 1` and
  `vg_fun_hns 1`. EN + DE texts, goldens regenerated.
- **Server banners and level editor (mod v0.16.0).** The catalogue
  knows `vg_banners`, `vg_banners_interval` (10-3600 s),
  `vg_banners_order` (file order / random) and `vg_banners_file` (same
  file-name rule as the admin files), with German texts. The admin
  levels editor (Python and Go) knows the two new permissions `banner`
  (letter `d`, part of `*`) and `leveledit` (letter `C`, **not** part
  of `*`, like `immune`); the default level 5 is now
  `* immune leveledit`, a level with everything is written as
  `* leveledit immune`, and the file header says what `*` leaves out.
  Goldens regenerated.

### Changed

- **`vg_fun_tripmines_classes` is deprecated** (mod: the trip mine is
  engineer-only since the release after v0.15.0, owner decision
  2026-12-06; the mod ignores the mask and logs one warning per map
  when it is not `4`). The catalogue keeps the cvar with
  `deprecated: true`, so a config that still sets it gets the
  deprecation warning instead of "unknown cvar"; description EN + DE
  updated. `vg_fun_tripmines` mentions "engineer-only, shares the
  landmine key". Goldens regenerated; the pin test now lists the one
  deprecated cvar and checks that no bundled preset uses it.

## [0.11.0] — 2026-12-06

Cvar database for mod v0.15.0 (released 2026-12-06).

### Added

- **`vg_progressdb`** (mod v0.15.0): VanguardMod's own SQLite file for
  XP save, prestige and skill rating, default `vg_progress.db`. New
  catalogue format `db_file_or_empty` checks the mod's rule
  (`G_DB_ValidFileName`: 4–63 characters `A-Z a-z 0-9 _ . -`, no `/`,
  no leading `.`, no `..`, ends in `.db`; empty is legal and switches
  the three features off), in Python and Go with the same EN/DE message.
- **`g_luaModuleList`** is offered (system category): a text file below
  `fs_game` listing the Lua scripts; when set, `lua_modules` is ignored.
  It was listed as "internal, written by the game", which was wrong:
  the game only reads it (mod `src/game/g_lua.c`).
- **Trip mines (mod v0.15.0).** The catalogue knows the eleven
  `vg_fun_tripmines*` cvars of the new fun feature (engineers mount a
  mine on a wall, a wire spans the corridor, enemies set it off): the
  master switch, classes (bitmask, default engineer), arm time, wire
  length, damage, radius, trigger delay, per-player and per-team
  limits, wire visibility and charge cost, with the mod's defaults and
  ranges and German texts. The read-only asset count
  `vg_fun_tripmines_assets` is listed as not configurable.
### Changed

- **Release marks follow mod v0.15.0**, whose release builds carry
  SQLite and Lua: `g_xpSaver`, `g_xpSaverMaxAge`, `g_prestige`,
  `g_skillRating`, `lua_modules` and `lua_allowedModules` are no longer
  greyed, never-written-at-default or warned about (snapshot
  `tests/data/release_status.json` re-synced from the manual's
  `reference.json` of the mod branch). `db_mode` / `db_uri` stay
  "no effect" with a new reason: the mod keeps its data in its own
  file and never uses the engine's `etl.db`; their descriptions say so.
- Descriptions (EN + DE): `g_xpSaverMaxAge` now says "older saves are
  deleted at map start; 0 = forever" (VanguardMod deviation, upstream 0
  expires at once); `g_xpSaver` names `vg_progressdb` and that a change
  applies from the next map, its bit 4 label says XP is otherwise wiped
  every new map / campaign, bit 8 reads "Duplicate GUID drops the old
  client"; `lua_modules` warns that scripts get full io/os access.

## [0.10.2] — 2026-12-06

### Added

- **Live preview of ET colour codes.** Fields whose value the game
  shows with `^` colour codes — `sv_hostname`, `g_motd`,
  `server_motd0`–`server_motd5`, `sv_fullmsg`, `sv_tempbanmessage`,
  `sv_etltv_clientname` — get a dark strip under the input that draws
  the text in the game's colours while you type ("In game:" /
  "Im Spiel:"). The admin level greeting preview works the same way,
  with `[n]` filled with a sample name and `[l]` with the level name.
  Parsing follows the ETLegacy engine exactly: the 32-colour
  `g_color_table` including the extended codes `^:`–`^O`, lower case
  folding onto upper case (`^a` = `^A`), `^^` drawing a `^`, `^*`
  back to white, `^` before a space or at the end drawn as is (Go
  package `internal/etcolor`, Python `core/etcolor.py`, both GUIs).
  New catalogue field `color_codes` (string cvars) marks these cvars.
- **Admin rights `war` (`X`) and `insanity` (`N`)** (mod v0.14.0,
  vanguard#92) in the level editor and the `admin-levels` checks, with
  English and German descriptions. Like the other fun rights only `*`
  grants them by default; a pre-v0.14.0 server ignores them.

## [0.10.1] — 2026-12-06

### Fixed

- **Presets no longer undone at map start.** ETLegacy loads
  `configs/<g_customConfig>.config` (engine default `defaultpublic`) at
  every map start, and its values replace server.cfg's — the official
  servers ran the cup preset with public class limits (-1),
  `g_doWarmup 0`, `g_teamForceBalance 1` and 20 server fps after the
  first map change. All presets now write `g_customConfig ""` (via
  `_base`) and state the values they used to get from that file:
  cup `team_maxplayers 6`, `g_pronedelay 1` (ETPro/cup prone lock);
  public `g_teamForceBalance 1`, `match_timeoutcount 0`,
  `g_pronedelay 1` (plays exactly as before). `g_friendlyFire` is not
  in `defaultpublic.config`, so a public server getting friendly fire
  back has another source (e.g. a map or vote config).
  Side effect on public: the four client network rules of
  `defaultpublic.config` (`rate EQ 25000`, `cl_maxpackets EQ 125`,
  `snaps EQ 20`, `com_maxfps IN 40 125`) are no longer loaded; cup and
  practice are unaffected (the cup rule set has its own `rate`,
  `cl_maxpackets`, `snaps` and `com_maxfps` rules).
- **Mouse wheel over an input field scrolls the page again** (owner
  report "when my mouse is over an input field I can't scroll
  anymore"). A Fyne entry renders its text in its own scroll container,
  and the driver hands the wheel to the deepest scrollable object under
  the pointer, so text, number and admin-level fields swallowed it.
  Every single-line field now has a transparent layer on top that only
  takes the wheel and passes it to the page (clicks, selection, cursor
  and tooltips still reach the field); test
  `TestWheelOverEntryScrollsPage`, also checked under Xvfb. The Python
  GUI had a related bug: the wheel over a number spinbox or a drop-down
  silently changed its value (`sv_fps` 20 -> 19, netcode profile
  public -> custom) while scrolling. There the wheel now only scrolls
  the page.
- **Cup and practice presets enable `sv_wh_active 1`**: WolfGuard's
  integrity check (`sv_pure 1`, `sv_cheats 0`, `g_antiwarp 1`,
  `sv_wh_active 1`) reported cup servers as "integrity weak" without
  the engine anti-wallhack.

### Added

- **Mod v0.14.0 weapon wars and fun cameras** (#43; entry added after
  the release): `vg_fun_weaponwar` gains the eleven v0.14.0 modes
  (`grenade`, `riflenade`, `flamethrower`, `poison`, `smoke`,
  `binoculars`, `pliers`, `mortar`, `smg`, `mg`, `pistol`) with English
  and German labels; `vg_fun_weaponwar_ammo_regen` takes -1..300
  (0 = mode default, -1 = never); new cvars `vg_fun_weaponwar_charge`,
  `vg_fun_weaponwar_pliers_damage`, `vg_fun_weaponwar_pliers_rate`,
  `vg_fun_weaponwar_smoke_damage`, `vg_fun_missilecam`,
  `vg_fun_killercam` and `vg_fun_killercam_time` (defaults and ranges
  as registered and clamped by the mod). Catalogue: 493 cvars.
- **Validator warning for `g_customConfig`** (Go and Python, English +
  German): when the effective `g_customConfig` is `defaultpublic` — also
  when the cfg has no such line, since that is the engine default — and
  the cfg sets cvars that file overrides to other values, one warning
  lists them and suggests `set g_customConfig ""`. Values equal to the
  catalogue default are not listed (the GUI validates every field).
  Other config names are not checked (their contents are unknown).
- **Rule `cup-without-wh-active`** (warning): `vanguard_netcode_profile
  cup` together with `sv_wh_active 0`.

### Changed

- `g_customConfig`: description (English + German) explains the
  per-map-start override; `archive: true` like the mod's
  `CVAR_ARCHIVE`, so it is written with `seta`.

## [0.10.0] — 2026-12-06

The first Go release: a native single binary (GUI + CLI) replaces the
Python/PyInstaller build. The Python code stays in the repository until
this release is verified.

### Changed

- **Documentation for the Go release.** README / README.de: status,
  download table with the GUI / CLI-only column (Linux x86, Linux ARMv7
  and Windows ARM64 are CLI only), the Linux GUI libraries, the search
  field and keyboard shortcuts, profile files, building from source with
  Go (GUI headers, `-tags nogui`), Go build/lint/test and project
  layout; the Windows "slow start" / folder-zip advice and the
  PyInstaller notes are gone, the Python instructions are marked legacy.
  `docs/CLI_USAGE.md`: binaries are Go, CLI unchanged, CLI-only builds
  exit 3 without a subcommand. `docs/TRANSLATIONS.md`: `i18n.T`/`i18n.N`
  in Go and how `tests/test_i18n.py` scans them.
  `docs/CVAR_DATABASE_SCHEMA.md` / `docs/PROFILE_FORMAT.md`: the data is
  embedded (rebuild instead of Reload), Save/Load profile file, the Go
  loader's scalar-only profile values.

- **GUI rewritten in Go with Fyne** (`internal/gui`), replacing the
  Python/tkinter GUI: a native binary that starts in well under a second
  and switches categories instantly (every page is built once in the
  background right after start, a switch only flips visibility).
  Same features as before — category list with the indented "Admin
  levels file" entry, typed inputs with since/deprecated/release/
  "needs X=V" hints and the description under every field, quick
  profiles, cfg import/export, "write all cvars", live preview with
  validation, admin levels editor, About, English/German switch at
  runtime (same `settings.json`).
- **Release binaries are built with Go** instead of PyInstaller (same
  asset names, same nine platforms). Linux x64/ARM64, Windows x64/x86
  and macOS get the GUI; Linux x86, Linux ARMv7 and Windows ARM64 get a
  static CLI-only build (marked "CLI only" in the release
  table). The Linux GUI needs glibc 2.35+ and the usual OpenGL/X11
  desktop libraries. The Windows x64 one-folder zip is gone (the Go exe
  starts fast on its own).
- File → "Reload cvars & profiles" (Ctrl+R) is gone: the data is
  embedded in the binary, there is nothing on disk to re-read.

### Added

- **Admin right `bot` (letter `I`)** for VanguardMod v0.14.0
  (vanguard#90): "!bot: Omni-bot control (add/kick bots, bot count,
  difficulty)", English + German, in the admin levels editor, parser and
  validator of both the Go and the Python tool (no more "unknown token
  bot" warning). Like the mod it comes right before `immune`, and only
  `*` grants it by default (levels 4 and 5).
- **Go port, step 1: core + CLI** (Go code next to the Python package,
  module root `config-builder/`, entry point
  `cmd/vanguard-config-builder`). Every core module is ported
  (catalogue loading with all load-time checks, EN/DE i18n incl. the
  language resolution order, rules, validator, cfg generate/parse,
  profiles, admin levels, search, tooltip text) and the CLI has the same
  subcommands, flags, exit codes, help and output, byte for byte. The
  CLI-only build needs no cgo and cross-compiles for Linux
  amd64/arm64/armv7/i386, Windows and macOS. Without a subcommand that
  build says it has no GUI (EN/DE) and exits with 3; the GUI build plugs
  in through `cli.RunGUI`. Only dependency: `gopkg.in/yaml.v3` v3.0.1.
  The Python version stays the shipped one for now.
- Parity goldens: `tools/make_golden.py` records the Python output
  (catalogue, generated cfgs for every profile with/without header and
  only-changed, parse + validate of realistic cfgs, admin levels, search,
  tooltips, a CLI matrix in EN and DE); `internal/parity` checks the Go
  port against it, and CI regenerates the goldens with Python 3.13 and
  fails on any difference.
- `tests/test_i18n.py` also scans the Go code: every `i18n.T`/`i18n.N`
  literal needs a German entry, and entries only Go uses are not stale.
- CI: jobs `go-core` (gofmt, go vet, staticcheck, tests with cgo off,
  nogui cross-builds) and `golden`.

- **Always-visible search** above the category list (Ctrl+F focuses
  it): ranked hits with the matching text highlighted; clicking a hit
  (or Enter for the first) opens the category, scrolls to the cvar,
  flashes its name and focuses its input. Escape clears it.
- **Profile → Load profile file... / Save profile...**: save the
  current values (only those that differ from the defaults) as a
  profile YAML and load such a file again.
- **Copy** button under the live preview (the preview is read-only).
- Tooltips: hover the cvar name or description, or click the (i)
  button next to the input, for the full text, default, range/flags
  and since version.
- Windows: the .exe carries the VanguardMod icon and version info.

### Known differences of the Go port

- Schema errors of a broken `cvars.yaml` / profile name the same field
  but not always in pydantic's exact wording (the consistency messages
  are identical).
- Profiles accept only scalar values; YAML timestamps are rejected.
- The CLI help and errors follow Python 3.13.5's argparse (e.g. unquoted
  "choose from en, de"); other Python versions print some of it differently.
- macOS: the OS-locale fallback is English (the Python version asks
  `locale`); Windows: the help width comes from `COLUMNS` or is 80.

## [0.9.1] — 2026-12-06

### Added

- **Find cvar** (File → Find cvar..., Ctrl+F; German "Cvar suchen"): a
  non-modal search window over every category at once — cvar name,
  English *and* German description, enum options, bitmask flag labels
  and the category label; all typed words must match, name hits rank
  first. Enter or a double-click selects the category, scrolls the row
  into view and flashes the cvar name. Matcher in `core/search.py`,
  tests in `tests/test_search.py` (incl. "every catalogue cvar is
  listed in an editor category and found by its own name").

### Fixed

- Owner report "`vg_fun_tyranny` is not in the config editor": the cvar
  was there, but as row ~140 of 199 on the Fun Mode page (about a dozen
  screen heights down) it was practically impossible to find. The new
  search finds it with "tyranny"; in addition the name of a cvar whose
  `requires` prerequisite is unmet (e.g. `vg_fun_tyranny` while
  `vg_fun` is 0) is now greyed next to the existing orange
  "needs vg_fun=1" line — shown, never hidden.

## [0.9.0] — 2026-12-06

### Changed

- **`vg_fun_kick`**: new flag 64 "Armed dynamite (may bypass objective
  announcements)", English + German; flag 16 now reads "Unarmed
  dynamite". Matches the mod's v0.13.0 QA fix: armed dynamite has its
  own opt-in bit, and a kick ends its plant. The catalogue comment of
  the fun section now explains why the `vg_fun_*` sub-cvars are emitted
  with `set` although the mod registers them `CVAR_ARCHIVE`.

### Added

- **Fun mode, group A "items & classes"** (mod v0.13.0, `since_version`
  "v0.13.0", Fun tab, English + German): 35 cvars for dropping and
  giving items (`vg_fun_drop*`), any class picking up any weapon
  (`vg_fun_pickany*`), pack throwing (`vg_fun_packthrow*`), medics
  sharing adrenaline (`vg_fun_adrenshare*`), taking over a dead
  teammate's class (`vg_fun_classsteal*`) and stealing a uniform from a
  living enemy (`vg_fun_livesteal*`). Ranges equal the mod's clamps;
  bitmasks for drop types, classes, weapon groups and sharing ways,
  floats for the throw multiplier and the XP rewards; all require
  `vg_fun 1`, the pick-up, class take-over and uniform-steal settings
  also their switch.
- **Admin fun commands** (mod v0.13.0, English + German): the eight
  rights `slap (x)`, `fling (y)`, `launch (L)`, `throw (o)`, `pip (j)`,
  `pop (O)`, `burn (U)`, `lol (D)` in the admin levels editor, parser
  and validator (not in the default levels below `*`, like the mod),
  and the 8 `vg_fun_tyranny*` cvars (switch, cooldown, `all` target,
  slap damage/kill/force, fling speed, `!lol` grenade count) in the Fun
  tab.
- **Fun mode, group B** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 43 cvars for grenade kicking
  (`vg_fun_kick*`), party panzer (`vg_fun_partypanzer*`), medpack
  panzer (`vg_fun_panzer_*`), rocket speed / gravity / guided / homing
  (`vg_fun_rocket_*`), shootable projectiles (`vg_fun_vulnerable*`) and
  dynamite fuse and chains (`vg_fun_dynamite_*`). Ranges equal the
  mod's clamps (with "0 = off" where the mod allows it); bitmasks for
  projectile types and classes; all require `vg_fun 1`, the party-panzer
  settings also `vg_fun_partypanzer 1`.
- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **Fun mode, group C** (mod v0.13.0, `since_version` "v0.13.0",
  Fun tab, English + German): 35 cvars for kill announcements
  (`vg_fun_sprees*`, including the six optional sound paths), killer
  info (`vg_fun_killerhp*`), fear (`vg_fun_fear*`), instant spawn
  (`vg_fun_instantspawn*`), infinite ammo (`vg_fun_infiniteammo*`), no
  charge cost (`vg_fun_nocharge*`), crazy gravity
  (`vg_fun_crazygravity*`), damage XP (`vg_fun_damagexp`) and skill
  carry-over (`vg_fun_classmod_carry`). Ranges equal the mod's clamps;
  all require `vg_fun 1`, the switch-dependent ones also their switch.

## [0.8.1] — 2026-12-05

### Changed

- `since_version` "v0.11.0" (the mod release that ships admin phase 2
  and the fun-mode map settings) for `vg_admin_historyexpire`,
  `vg_fun_gravity` and `vg_fun_mapsettings`; tooltips and `list-cvars`
  now show "since v0.11.0". The `vg_fun_weaponwar` options `off` /
  `none` are labelled "mod v0.11.0+" (v0.10.0 also treats them as off,
  but logs a typo warning).

## [0.8.0] — 2026-12-05

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **Admin system phase 2** (mod vanguard#54, `docs/ADMIN.md` and
  `g_vg_admin_core.c` on that branch):
  - the four new rights in the admin levels editor, parser and
    validator: `finger (F)`, `seen (E)`, `adminchat (A)`, `report (T)`
    (mod table order, before `immune`), with EN + DE tooltips; `*`
    includes them;
  - the new default levels template: Guest + `report`, Regular +
    `seen`, Moderator + `finger` `adminchat` (levels 3–5 unchanged
    apart from what they repeat from Moderator), token for token the
    mod's strings;
  - cvar `vg_admin_historyexpire` (default `90d`, Server Admin): how
    long the name history behind `!seen` / `!finger` is kept; duration,
    `perm`/`0` = forever, `off` = no history. New string format
    `duration_or_off` (the mod silently keeps the history forever on
    an invalid value, so the validator reports it).
  - Checked against the mod's C parser of the phase 2 branch (compiled
    into a harness) on 209 level files (defaults, edge cases with the
    new letters/names, 200 random letters/flags mixes) and 23 history
    durations: identical results.
- **Fun-mode map settings** (mod vanguard#58): `vg_fun_mapsettings`
  (bool, default 1: apply the fun settings a map ships; no effect with
  `vg_fun 0`) and `vg_fun_gravity` (player gravity, 0 = off, otherwise
  100–1600; `vg_fun_lowgrav` still scales it). Both cup-locked like
  every `vg_fun_*` cvar. `vg_fun_weaponwar` also accepts `off` and
  `none`.
- New int field `allow_zero` in `cvars.yaml` ("0 = off, otherwise the
  range"): 1..99 for `vg_fun_gravity` is reported, because the mod
  clamps it silently.
- **Cvars VanguardMod release builds lack or ignore** (manual docs#59):
  new `release:` mark (`unavailable` / `no_effect` / `partial` +
  `missing_on`) on `lua_modules`, `lua_allowedModules`,
  `g_skillRating`, `g_prestige`, `g_allowBotSwap` (debug builds only),
  `g_xpSaver`, `g_xpSaverMaxAge`, `db_mode`, `db_uri` and — only on
  linux-armv7 — `omnibot_path`, `omnibot_flags`; `omnibot_enable`
  gets a hint in its description. The GUI greys the name and shows an
  orange note (EN + DE, same wording as the manual), the tooltip names
  the build switch, `list-cvars` adds `[RELEASE:...]` / a JSON field,
  the validator warns when one is set, and unavailable / no-effect
  cvars are no longer written at their default (also not with "write
  all"); a changed value is kept with a `// NOTE:` line. Source of
  truth is the manual's `reference.json`; the new
  `tools/sync_release_status.py` copies it into
  `tests/data/release_status.json` and the tests keep `cvars.yaml`
  equal to it.
- `since_version` of the three new cvars stays empty until the mod
  release that ships them is tagged.

### Changed

- `since_version` "v0.10.0" (the mod release tagged 2026-12-05) for
  `vg_link_enable` and the 18 cvars of the fun-mode feature pack
  (`vg_fun_shove*`, `vg_fun_goomba*`, `vg_fun_weaponwar*`,
  `vg_fun_headshotonly`, `vg_fun_instagib`, `vg_fun_infinitesprint`,
  `vg_fun_lowgrav`, `vg_fun_regen_*`, `vg_fun_knockback`,
  `vg_fun_dragbodies`); tooltips and `list-cvars` now show "since v0.10.0".

## [0.7.0] — 2026-12-05

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **VanguardMod admin system** (mod v0.10.0, mod `docs/ADMIN.md`).
  - New category **Server Admin** with the six admin cvars, defaults
    from the mod source (`src/game/g_cvars.c`), `since_version`
    v0.10.0, EN + DE descriptions: `vg_admin` (master switch, 1),
    `vg_adminlevels` (`vg_adminlevels.cfg`), `vg_admindb`
    (`vg_admin.db`), `vg_adminlog` (`vg_admin.log`, empty = off),
    `vg_admin_warnexpire` (`1d`), `vg_admin_warnlimit` (0, 0–100). The
    other five need `vg_admin 1` (live "needs" hint).
  - **Admin levels file editor** (GUI entry "Admin levels file" under
    Server Admin): edit `vg_adminlevels.cfg` — level list, number, name,
    greeting with `[n]`/`[l]` preview, one checkbox per permission (the
    26 rights of the mod with their letters; tooltip says what each
    grants), the mod's six default levels as template, Add / Duplicate /
    Remove / Default levels, import and export. Live validation:
    duplicate level numbers, unknown permission names or letters, more
    than 32 levels, texts longer than the server's buffers, characters
    the server replaces, missing level 0. "Export server.cfg" also
    writes the levels file next to it under the name in `vg_adminlevels`
    (asks before replacing a different file; skipped with `vg_admin 0`
    or when unticked). Built lazily like the category pages; edits
    survive a language switch and Ctrl+R.
  - CLI **`admin-levels generate`** (default levels, or `--from FILE`
    to check and rewrite a file) and **`admin-levels validate`** (text
    or `--format json`, `--warnings-as-errors`), exit codes as for
    `validate`.
  - The parser mirrors the mod's (`g_vg_admin_core.c`): `#` comments
    only at line start, case-insensitive keys and sections, `letters`
    before `flags`, `*` = all but `immune`, `-` removes, unknown
    keys/sections skipped. Checked against the mod's own C parser on
    203 generated files with identical results.
  - The admin database `vg_admin.db` is never written (the server owns
    it); `admin-levels generate` refuses a `.db` output name.
- `format` for `string` cvars in `cvars.yaml` (`duration`, `mod_file`,
  `mod_file_or_empty`): the validator reports a bad duration
  (`vg_admin_warnexpire 7` — no unit) or a file name the mod would
  replace with its default (`../x`, `a.pk3`, absolute paths) as an
  error. Documented in `docs/CVAR_DATABASE_SCHEMA.md`.

## [0.6.1] — 2026-12-05

### Fixed

- **GUI performance** (sluggish since 0.6.0's 325 cvars in 17 tabs,
  about 2000 widgets). Measured under Xvfb, before → after: start-up to
  first idle window 0.57 s → 0.10 s (plus package import 0.27 s →
  0.13 s), window resize 102 ms → 15 ms per step, cost of a keystroke
  3.7 ms → 0.2 ms, profile load 21 ms → 4 ms, language switch
  0.75 s → 0.10–0.24 s. Causes and fixes:
  - all 17 category pages were built at start-up and stayed mapped
    behind the selected one, so every resize re-laid-out all of them —
    pages are now built on first selection and hidden pages are
    unmapped (`gui/lazy.py`, `LazyPages`); the first visit of a large
    tab costs up to ~90 ms once;
  - every `<Configure>` event re-wrapped every description label — now
    only when the width really changed, and during a window drag once
    the drag pauses (60 ms);
  - every variable write (each keystroke, and each of the ~300 writes
    of a profile load or cfg import) regenerated the cfg, re-ran the
    validator and replaced the preview — now debounced to one refresh
    100 ms after the last edit (`Debouncer`);
  - the sash of the form/preview split was re-placed on every
    Configure of the paned window, also on height-only changes;
  - YAML files (cvar database, profiles, German catalogue) are parsed
    with PyYAML's C loader (libyaml) when available (`_yaml.py`), with
    the pure-Python loader as fallback.
  Behaviour is unchanged; `tests/test_gui_lazy.py` covers the debounce
  and lazy-page logic and checks that both YAML loaders read every
  bundled data file identically.
- **Slow start of the Windows binary.** The one-file `.exe` unpacks its
  whole bundle to `%TEMP%` on every start and the virus scanner checks
  each file; 0.6.0 unpacked 1016 files (39 MB). The build recipe is now
  a PyInstaller spec file (`packaging/vanguard-config-builder.spec`)
  that leaves out the Tcl time-zone and clock-translation files (736
  files the tool never reads), the unused OpenSSL and SQLite parts of
  the stdlib (`ssl`, `_hashlib` — on Windows the 5 MB libcrypto DLL)
  and test/build tooling, and turns UPX off. Frozen Linux binary built
  the same way, launch to window under Xvfb: 1.2 s → 0.47 s, 391 → 253
  unpacked files.

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **Windows x64 folder version** (`vanguard-config-builder-windows-x64-<version>.zip`)
  next to the one-file `.exe`: unzip and start
  `vanguard-config-builder\vanguard-config-builder.exe`. Nothing is
  unpacked at start, so it starts fastest (Linux equivalent: 0.35 s).
  Documented in the README (EN + DE); the release Downloads table lists
  it.

### Changed

- Package metadata and file headers name the maintainer by the handle
  "wahke" only; the personal e-mail address is removed and
  https://vanguardmod.com is listed as the project website/contact.

## [0.6.0] — 2026-12-05

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **German UI (bilingual EN/DE).** Every user-visible text is
  translated: menus, buttons, dialogs (incl. About — the credit line
  "Created by wahke" stays as is), section names, tooltips, validator
  and CLI messages, `--help`, quick-profile names/descriptions and all
  cvar descriptions, enum/bitmask labels, rule messages and
  not-configurable reasons of `cvars.yaml` (558 catalogue entries in
  `data/locale/de.yaml`). Language: `--lang en|de`, `VGM_LANG`, the new
  **Language / Sprache** menu (switches at runtime, saved to
  `settings.json` in the user config dir), else the OS locale (`de*` →
  German). Generated `server.cfg` files, cvar names, the CLI's
  `[error]`/`[warning]` tags and `list-cvars --format json` stay English.
  `tests/test_i18n.py` fails when any string lacks a German translation
  (or a translation is stale / drops a placeholder). See
  [docs/TRANSLATIONS.md](docs/TRANSLATIONS.md) and
  [README.de.md](README.de.md).

- **All ETLegacy 2.83.2 server cvars** (234 new entries), each with a
  short explanation and the default from the source (`g_cvars.c`,
  `sv_init.c`, `qcommon`). Ten new tabs: Security & Moderation (27),
  Gameplay (29), Teams & Limits (16), Voting (26), Maps & Campaign (9),
  XP, Skills & Ratings (15), Logging, Demos & IRC (23), Downloads (8),
  Bots (Omni-bot) (4), Engine, Lua & Debug (19); additions to existing
  tabs: Server Identity (+15), Network & Netcode (+19), Warmup & Match
  (+19), Anti-Cheat & Dev (+5, engine anti-wallhack and
  `sv_onlyVisibleClients`). Client-only
  cvars (`cg_`, `ui_`, `r_`, `s_`, `in_`, `cl_`) are not offered.
- **VanguardMod cvars that were missing:** `vanguard_hitbox_mode` and
  the ten `vanguard_dmg_*` multipliers, `vanguard_perf_stats`,
  `vanguard_diag_movement`, the six `vg_fun_throwknives*` cvars (mod
  v0.9.0) and the WolfGuard v0.9.0 cvars `wg_announce`, `wg_appeal_url`,
  `wg_bridge`, `wg_bridge_secret`, `wg_cvarrules`, and `vg_link_enable`
  (the `/vg_link` switch on mod main, Server Identity tab) (25 in total).
- **Fun-mode feature pack** (VanguardMod main, vanguard#44; not in a
  mod release yet, so no `since_version`, like `vg_link_enable`): 18 new
  cvars in the Fun Mode tab — `vg_fun_shove` (+ `_strength`,
  `_cooldown`), `vg_fun_goomba` (+ `_damage`), `vg_fun_weaponwar`
  (enum: off / `panzer` / `sniper` / `rifle` / `knife`; + `_ammo_regen`,
  `_damage`, `_reload`), `vg_fun_headshotonly`, `vg_fun_instagib`,
  `vg_fun_infinitesprint`, `vg_fun_lowgrav`, `vg_fun_regen_health`
  (+ `_delay`), `vg_fun_regen_ammo`, `vg_fun_knockback`,
  `vg_fun_dragbodies`. Defaults and ranges are the mod's cup defaults
  and clamps (`g_vg_funmods.c`). All are cup-locked (`requires:
  vg_fun=1`): a changed value while `vg_fun` is 0 is a warning; the
  shove and goomba tunables also need their own toggle. A misspelled
  weapon-war mode is an error (the mod would silently turn the war off).
  German translations included. The tooltip shows an empty enum value
  as `""`.
- **`bitmask` cvar type**: flag cvars (`g_misc`, `g_protect`,
  `sv_protect`, `sv_advert`, `g_voting`, `g_mapVoteFlags`,
  `omnibot_flags`, `g_xpSaver`, ...) render as one checkbox per flag;
  the validator rejects unknown bits. `vg_fun_doublejump_classes`
  became a bitmask (same values in the cfg).
- **`allow_percent`** for int cvars: the `team_max*` class and weapon
  limits accept `N%` / `N%-` like ETLegacy does.
- **`not_configurable`** list in `cvars.yaml` (79 names): read-only
  (`CVAR_ROM`), command-line-only (`CVAR_INIT`), cheat-protected and
  game-internal cvars plus `wg_telemetry_salt` and the `/vg_link`
  serverinfo key `vg_link`. A cfg that sets one now gets the warning
  "cannot be set from a cfg: <reason>" instead of "unknown cvar".
- GUI: **"Write all cvars (incl. defaults)"** checkbox under the
  preview. Off by default: preview and export only contain cvars that
  differ from their default. `generate_cfg(..., only_changed=True)` in
  the Python API; the CLI `generate` still writes every profile value.
- `list-cvars --format json` includes the labelled `flags` of bitmask
  cvars.
- VanguardMod logo as the window icon of the main window and all
  dialogs (instead of the Tk feather; `.ico` on Windows). Loaded with
  Tk's built-in PNG support — no new dependency; if the image cannot be
  loaded the stock icon stays.

### Changed

- GUI preview pane: the "Write all cvars (incl. defaults)" checkbox now
  sits on its own row above Refresh/Export, so the longer German label
  can no longer push the Export button out of the pane.

- Defaults corrected to the engine values: `sv_hostname` `ETLHost`
  (was `VanguardMod Server`), `sv_maxclients` `20` (was `32`, range now
  1-64), `g_warmup` `60` (was `30`), `g_password` `none` (was empty;
  both mean "no password").
- Category labels: "Network Settings" -> "Network & Netcode", "Match
  Rules" -> "Warmup & Match". `g_friendlyFire`, `g_speed`, `g_gravity`,
  `g_knockback` moved to Gameplay, the `team_max*` class limits to
  Teams & Limits. Category ids of the original seven tabs are unchanged.
- The 17 sections are a left-aligned list next to the form (17 tabs
  would not fit side by side); the selected section is highlighted.
- Every field shows its explanation as a wrapped line under the input,
  plus the tooltip with default and range/flags. The form takes about
  60 % of the window, text entries stretch to the pane width, bitmask
  labels wrap, and the form scrolls with the mouse wheel (X11, Windows,
  macOS). Default window size 1320x860.
- The Quick Profiles set `sv_hostname "VanguardMod Server"` (from
  `_base`) instead of leaving the engine's `ETLHost`.
- Password fields whose ETLegacy default is `none` (`g_password`,
  `refereePassword`, `shoutcastPassword`) show an empty field instead
  of `****`; an empty field is written as the default `none`. The
  password descriptions say what empty means.
- `sv_master1`'s description explains that slot 2 is fixed to the
  ETLegacy master (`sv_master2`, command line only).
- Import matches cvar names case-insensitively (`sv_maxClients`,
  `rconPassword` land on the catalogue's spelling).
- Help → About is now a proper modal window instead of a plain message
  box: logo, version, clickable links (website, mod, server tools,
  manual), "Created by wahke", "Built on ET: Legacy" and the license
  (GPL-3.0-or-later). OK, Esc and Enter close it.
- Brand images ship in the package (`assets/`) and in the release
  binaries (extra PyInstaller `--add-data`).

### Fixed

- A fresh start warned "g_warmup is set but g_doWarmup=0": a cvar left
  at its default no longer counts as "set" for `requires` warnings, so
  the defaults alone (and every Quick Profile) validate with 0 errors
  and 0 warnings.
- Import cut values containing `//` inside quotes (URLs such as
  `sv_wwwBaseURL "http://..."` became `http:`).

## [0.5.0] — 2026-12-04

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **`vanguard_cup_cvarrules`** (VanguardMod v0.8.1) in the "Network
  Settings" category next to `vanguard_netcode_profile`: bool, default
  `1`; `0` runs the cup netcode profile without the shipped client cvar
  rules (takes effect next map). Only has effect with
  `vanguard_netcode_profile cup`. Written with `set`. The cup and scrim
  profiles (both on the cup netcode profile) set it to `1` explicitly;
  public leaves it out.
- Cross-cvar rule `cup-without-cvarrules` (warning):
  `vanguard_netcode_profile cup` together with
  `vanguard_cup_cvarrules 0`.

- **"WolfGuard" category** with the two WolfGuard phase-1 cvars of
  VanguardMod v0.8.0: `wg_telemetry` (enum `0` off / `1` events /
  `2` events + every usercmd, default `0`) and `wg_checks` (bool,
  default `1`, log-only plausibility checks). Both are written with
  `set` (not archived by the mod). The read-only status key
  `wg_integrity` and the per-server secret `wg_telemetry_salt`
  (generated by the server itself) are intentionally not offered.
- Release binaries for more platforms: Linux ARM64, Linux x86 (32-bit),
  Linux ARMv7, Windows x86 (32-bit), Windows ARM64 and macOS Intel, in
  addition to Linux x64, Windows x64 and macOS Apple Silicon.
  Asset names stay `vanguard-config-builder-<platform>-<version>[.exe]`.
- Release workflow backfill mode: run it manually with `release_tag`
  (an existing tag) and `platforms` to build that tag and attach
  binaries that are missing from its release — no re-tagging.
- Every release build is smoke-tested (`--version` plus a real
  `generate` run) before it is uploaded.

### Changed

- Release: Linux x64 + Windows x64 create the draft release; every
  other platform is attached afterwards as soon as its build succeeds,
  so a queued or cancelled runner never holds up a release. The release
  notes list only the binaries that are actually attached.
- Linux x64 binary is built on Ubuntu 22.04 (was: latest Ubuntu), so
  it runs on glibc 2.35+ systems such as Ubuntu 22.04 and Debian 12.
- All release and CI jobs have a `timeout-minutes` limit.
- CI also runs the test suite on Linux ARM64, Windows x86 (32-bit),
  Windows ARM64 and macOS Intel.

## [0.4.0] — 2026-12-04

### Fixed

- Release workflow: a cancelled or missing macOS build no longer blocks the
  whole release; Linux and Windows binaries are required, macOS is
  optional and marked in the release notes when absent. (v0.2.0 and
  v0.3.0 were never published because the macOS job was cancelled.)

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **Severity levels for validation issues.** Every issue is now an
  `error` (config is broken: wrong type, unparseable value, out of
  range, invalid enum option, `increasing` rule violated) or a
  `warning` (works but probably unintended: unknown cvar, unmet
  `requires`, deprecated cvar in use, `conflict` rule).
- Optional per-rule `severity: error|warning` in the `rules:` list of
  `cvars.yaml`. Defaults: `conflict` → `warning`, `increasing` →
  `error`.
- `--warnings-as-errors` for `validate` and `generate`: fail (exit 2)
  on warnings too — the pre-0.4 behaviour.
- GUI: validation panel colours errors red and warnings orange, lists
  errors first, and shows "N errors, M warnings" in its title.
- `Issue` type (`vanguard_config_builder.Issue`, a `str` subclass with
  `.severity`) returned by `validate()`; existing string-based callers
  keep working.

### Changed

- **`validate` and `generate --strict` exit 2 only on errors.**
  Warnings are printed (`validate`: stdout, `generate`: stderr) and the
  run succeeds; `generate` still writes the file. Use
  `--warnings-as-errors` to restore the old "every issue fails"
  behaviour in CI.
- `validate` text output marks each issue as `[error]` / `[warning]`,
  errors first; header is `FAILED (...)`, `OK with warnings (...)` or
  `OK (...)`.
- **`validate --format json`:** `issues` is now a list of
  `{"severity", "message"}` objects instead of bare strings; new keys
  `error_count`, `warning_count`, `warnings_as_errors`. `valid` mirrors
  the exit code (false only when the run fails).
- Unknown cvars are a warning now (engine / other-mod cvars are
  legitimate in real configs and are preserved verbatim on export).

## [0.3.0] — 2026-12-04

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **`float` cvar type** (database schema, cfg parser, validator, GUI
  Spinbox). Needed for VanguardMod tunables such as `38.75` or `0.75`.
- **"Fun Mode (vg_fun)" category** with all 21 VanguardMod `vg_fun`
  cvars (v0.7.0 – v0.7.4): master switch, falldamage (damage, gib
  threshold, Tier-2 landing thresholds and stun), double-jump and
  fast-reload. Defaults equal the mod's engine values, so an untouched
  config behaves exactly like cup mode.
- **Tooltips on every cvar field** (GUI). Hovering — or tabbing into —
  a cvar's name, input or description shows the full description, the
  default value, the range (int/float), the labelled options (enum) or
  `0 = off, 1 = on` (bool), and the VanguardMod `since_version` when
  known. Secret cvars never display a default. Plain tkinter helper in
  `gui/tooltip.py`, no new dependency.
- `CvarDatabase.as_legacy_dict()` entries now also carry
  `since_version`, `deprecated` and `options` (enum value/label pairs).

- **Per-cvar `requires` field** in `cvars.yaml` (+ optional
  `inactive_value`): declares that a cvar only takes effect while
  another cvar holds a value. The loader checks references, value
  types, message templates and cycles; the validator warns about an
  active cvar whose prerequisite is unmet (`core/rules.py`); the GUI
  shows a live-coloured "needs X=V" hint and lists prerequisites in
  the tooltip. Documented in `docs/CVAR_DATABASE_SCHEMA.md`.
- All 20 `vg_fun_*` sub-cvars require `vg_fun=1`; the double-jump
  tunables additionally require `vg_fun_doublejump=1`. A changed
  sub-cvar under `vg_fun 0` is now reported; untouched defaults are not.
- **Cross-cvar rule engine** driven by a new optional top-level
  `rules:` list in `cvars.yaml` (`core/rules.py`). Two rule kinds:
  `conflict` (warn when all `{cvar, op, value}` conditions hold) and
  `increasing` (numeric cvars must be strictly ordered). Loader checks
  references, operators, value types, message templates and duplicate
  ids. `schema_version` stays 1 (additive).
- Rule `vg-fun-falldmg-delta-order`: the vg_fun landing thresholds must
  keep `short < 10 < 15 < 25 < 50 < die`.
- `validate()` takes an optional `rules` argument (default: the bundled
  rules; `[]` disables them); the package exposes `RULES`; the CLI
  passes the rules of the database it loaded.
- **`since_version` / `deprecated` surfaced**: the GUI shows a grey
  version badge next to each cvar name and renders deprecated cvars
  struck through in red with a "deprecated" badge (tooltip too);
  `list-cvars` text output appends `since=…` / `[DEPRECATED]`, JSON
  output gains `since_version`, `deprecated` and `requires`. The
  validator warns when a config sets a deprecated cvar to a non-default
  value.
- **Live reload** (GUI): *File → Reload cvars & profiles* (Ctrl+R)
  re-reads `cvars.yaml` and `profiles/*.yaml` from disk and rebuilds
  the editor, keeping the values already entered and the selected tab.
  A broken YAML shows an error dialog and leaves the current data
  untouched. Backed by the new package function `reload_data()`, which
  updates `CVARS` / `RULES` / `CATEGORIES` / `PROFILES` in place.

### Changed

- The hard-coded "g_warmup without g_doWarmup" check moved out of
  `core/validator.py` into `cvars.yaml` (`g_warmup.requires`), with the
  v0.1.0 message text kept verbatim. Side effect: a non-numeric
  `g_warmup` no longer crashes the validator (it is reported once by
  the type check instead).
- The hard-coded "sv_fps>=40 without g_antilag" check moved into
  `cvars.yaml` as rule `high-fps-without-antilag`, message unchanged.
  `core/validator.py` now contains no cvar names at all.
- `cup` profile sets `vg_fun 0` explicitly.
- `public` profile enables `vg_fun 1` with the public falldamage values
  recommended in the mod's `docs/VG_FUN_MODE.md` (-20% damage, no gib
  on fall). Double-jump and fast-reload stay off.

### Fixed

- `validate({"sv_fps": "abc", ...})` no longer crashes in the fps/antilag
  cross-check (unguarded `int()`); the bad value is reported once.

### Planned

- Switch GUI from tkinter to customtkinter for modern look

## [0.2.0] — 2026-05-03

This release lifts the v0.1.0 single-file prototype into an
extensible product. Server admins can now add cvars, build profiles,
and script the tool from CI / Ansible without touching Python.

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- **Externalized cvar database** at
  `data/cvars.yaml`. Schema-validated on load via pydantic v2
  (discriminated union over bool/int/string/enum, unknown-field
  rejection, range and enum-membership checks). Errors surface in
  the GUI / CLI as readable messages, not stack traces.
- **Externalized profile templates** at `data/profiles/*.yaml` with
  single-string `extends:` inheritance, max-depth 4, cycle
  detection, and root-to-leaf merge with last-write-wins semantics.
  Files starting with an underscore (`_base.yaml`) are abstract and
  hidden from user-facing listings.
- **Headless CLI** — `vanguard-config-builder` ships five
  subcommands: `generate` (render a profile to `server.cfg`),
  `validate` (check an existing cfg), `list-profiles`, `list-cvars`
  (with `--category` filter and `--format json`), `diff` (cvar-by-
  cvar comparison). Default `--strict` blocks `generate` on
  validation issues; exit codes match CI expectations
  (0 / 2 / 3).
- **`python -m vanguard_config_builder`** as an alternative entry
  point that dispatches to the same CLI.
- **Three reference docs** under `docs/` for admins:
  `CVAR_DATABASE_SCHEMA.md` (cvar YAML format + cookbook),
  `PROFILE_FORMAT.md` (inheritance rules + cookbook), `CLI_USAGE.md`
  (every subcommand with Ansible / CI examples).
- **Unit test suites** for every core module — generator, parser,
  validator, cvar database loader, profile loader, CLI dispatcher.
  104 tests run on a 3 OS × 4 Python matrix in CI.

### Changed

- **Repackaged as `src/vanguard_config_builder/`** (proper
  src-layout). The single-file `main.py` is gone; module layout is
  now `__init__.py` + `__main__.py` + `cli.py` + `_resources.py` +
  `core/` + `gui/` + `data/`.
- **GUI split** into three modules: `gui/main_window.py`
  (orchestrator), `gui/section_panels.py` (per-cvar form factories),
  `gui/cfg_preview.py` (preview pane factory + render). The
  `ConfigBuilderApp` class now delegates widget construction to
  pure factory functions.
- **Bundle data lookup** centralized in `_resources.py` — handles
  both source/editable installs and PyInstaller `--onefile` bundles
  (`sys._MEIPASS`).
- **Runtime dependencies**: PyYAML >= 6.0, pydantic >= 2.0 (declared
  in `pyproject.toml [project] dependencies`; `requirements.txt` and
  `requirements-dev.txt` are now pointer files (`-e .` / `-e .[dev]`)
  with pyproject as the single source of truth).
- **Release workflow** adds `--add-data` for the bundled YAMLs with
  cross-OS path separator handling, and switches the PyInstaller
  build target from `main.py` to `entrypoint.py` (a one-line
  driver). PyInstaller bundles now ship the YAML files inside the
  executable.

### Fixed

- **Cross-OS PowerShell line-continuation bug** in CI workflow
  defaults — `shell: bash` is now the default for both
  `config-builder-ci.yml` and `config-builder-release.yml`, so
  multi-line `run:` blocks build cleanly on `windows-latest`.

### Removed

- The inline `CVARS` and `PROFILES` Python dicts that lived in the
  v0.1.0 `main.py`. Same data, now in YAML.
- The single-file `main.py` (replaced by the package; the legacy
  `main:main` entry point was switched to
  `vanguard_config_builder.cli:main`).

## [0.1.0] — 2026-05-01

Initial rough prototype scaffold. Working end-to-end but intentionally
single-file with extension markers throughout — see the TODOs in
`main.py` for the modularization roadmap.

### Added

- **Fun mode, group D** (mod v0.13.0, `since_version` "v0.13.0", Fun
  tab, English + German): 31 cvars for play dead (`vg_fun_playdead*`),
  poison syringes (`vg_fun_poison*`), dog tags (`vg_fun_dogtags*`) and
  hurt speed (`vg_fun_hurtspeed*`). Ranges equal the mod's clamps;
  bitmasks for classes / cure / effects / announce; all require
  `vg_fun 1` plus their feature switch.
- Tabbed GUI editor (Server Identity / Network / Match Rules /
  Hitbox / Anti-Cheat)
- Three built-in profile templates: Cup/Tournament, Public Server,
  Practice/Scrim
- Live preview pane that re-renders `server.cfg` as values change
- Real-time validation: range checks, enum membership, two
  cross-cvar sanity rules (warmup-without-doWarmup, fps>=40-without-antilag)
- Import existing `server.cfg` files via File menu
- Export with optional metadata header (creation date, profile name,
  generator version)
- Inline cvar database covering ~25 cvars across all categories
- Smoke test suite that runs without tkinter (CI-safe)
