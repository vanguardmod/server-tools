# Cvar Database (`cvars.yaml`)

This document explains the format of the cvar database that drives the
config-builder. If you're a VanguardMod server admin and you want to
add new cvars, change defaults, or restructure the categories shown in
the GUI, this is the file you edit — no code changes required.

## Where it lives

The database is shipped at:

```
config-builder/src/vanguard_config_builder/data/cvars.yaml
```

Since v0.10.0 the release binaries are built in Go, which **embeds**
this file (with the profiles and translations) into the binary at build
time (`src/vanguard_config_builder/data/embed.go`). There is no copy on
disk to edit next to a downloaded binary, and nothing is extracted at
launch. The legacy Python package (until it is removed) reads the same
file from its package directory.

If you maintain a fork or want to ship your own cvar set, edit this
file in your checkout and rebuild (`go build ./cmd/vanguard-config-builder`
in `config-builder/`, see the [README](../README.md#run-from-source)).

Both implementations apply the same load-time checks (types, ranges,
enum membership, `requires` references and cycles, rules). A broken file
is reported with the same consistency messages; the wording of pure
schema errors (unknown field, wrong type) can differ slightly between
the Go loader and pydantic, but names the same field.

## Top-level structure

```yaml
schema_version: 1

categories:
  - { id: identity,  label: "Server Identity",  order: 1 }
  - { id: network,   label: "Network Settings", order: 2 }
  # ...

cvars:
  sv_hostname:
    type: string
    default: "ETLHost"
    category: identity
    description: "Server name shown in the server browser"
    archive: true
    secret: false
  # ...
```

**Defaults must be the real engine / mod defaults** (the value the
server uses when the cfg does not mention the cvar). Since 0.6 the GUI
only writes cvars whose value differs from `default` (unless "Write
all cvars" is ticked), so a wrong default silently drops a setting from
the generated cfg. Take them from the source: ETLegacy's
`src/game/g_cvars.c`, `src/server/sv_init.c`, `src/qcommon/*`, and
VanguardMod's `trap_Cvar_Register` / `vg_Fun_RegisterCvar` calls. When
the engine and the game register the same cvar with different defaults,
the engine's wins (it registers first; e.g. `g_complaintlimit` 6).

Three required top-level keys and one optional key:

| Key | Purpose |
|---|---|
| `schema_version` | Currently `1`. Bumped if the format changes in a backward-incompatible way; the loader rejects unknown versions so an out-of-date binary fails fast. |
| `categories` | Ordered list of category descriptors. The GUI renders one tab per category in `order`. |
| `cvars` | Mapping of cvar name to its declaration. Order is preserved; the GUI renders rows in YAML order within each category. |
| `rules` | *Optional.* Cross-cvar rules evaluated by the validator — see [Cross-cvar rules](#cross-cvar-rules-rules). Added in Phase 3 without a schema version bump: files without it stay valid. |
| `not_configurable` | *Optional (0.6).* Mapping of cvar name to a reason for cvars that exist in ETLegacy / VanguardMod but cannot be set from a cfg — see [Not configurable cvars](#not-configurable-cvars-not_configurable). Additive, no schema version bump. |

The loader rejects any other top-level key. Typos like `cars:` instead
of `cvars:` will fail at startup with a clear message.

## Categories

Each entry has three fields:

```yaml
- { id: network, label: "Network Settings", order: 2 }
```

| Field | Required | Description |
|---|---|---|
| `id` | yes | Short identifier referenced by `cvars[*].category`. Use lowercase. |
| `label` | yes | Human-readable text shown on the GUI tab. |
| `order` | yes | Integer sort key. Categories are displayed in ascending order. |

Category IDs must be unique. Every cvar must point at a declared
category — the loader cross-checks this and rejects orphan references.

## Cvars — the six types

Every cvar declaration shares a baseline of fields and adds type-
specific keys. Unknown fields are rejected.

### Shared fields

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | enum | required | One of `bool`, `int`, `float`, `string`, `enum`, `bitmask` (0.6) |
| `default` | type-dependent | required | Initial value used when no profile sets it |
| `category` | string | required | Must match a declared category `id` |
| `description` | string | required | Help text shown next to the field in the GUI (truncated by the pane width) and in full in the field's tooltip |
| `archive` | bool | `true` | Emit as `seta` (persisted across map changes) vs `set` (session-only) |
| `secret` | bool | `false` | Render with masked input in the GUI; mark `[SECRET]` in CLI listings |
| `since_version` | string | unset | VanguardMod release that introduced this cvar (e.g. `"v0.7.3"`). Shown as a small grey badge next to the name and in the tooltip in the GUI; `since=` marker and JSON field in `list-cvars` |
| `deprecated` | bool | `false` | Marks the cvar as scheduled for removal: red struck-through name + "deprecated" badge in the GUI, `[DEPRECATED]` in `list-cvars`, and a validator warning when a config sets it to a non-default value |
| `requires` | list | `[]` | Prerequisites: other cvars that must hold a given value for this one to take effect. See [Cross-cvar requirements](#cross-cvar-requirements-requires) |
| `release` | mapping | unset | *(0.8)* Availability in VanguardMod **release builds**: `{ status, missing_on, reason }`. `status` is `unavailable` (the release game module does not have the cvar), `no_effect` (it exists but is stubbed) or `partial` (missing on the platforms in `missing_on`, e.g. `[linux-armv7]`; required for `partial`, empty otherwise). `reason` names the build switch or stub (`FEATURE_LUA`, `g_xp_saver_stub.c`), shown in the tooltip. Effect: greyed name and an orange note in the GUI, `[RELEASE:STATUS]` marker and JSON field in `list-cvars`, a validator warning when a config sets the cvar to a non-default value, and `unavailable` / `no_effect` cvars are never written at their default (a changed value is written with a `// NOTE:` line). Must match the manual's `reference.json` (`release` of `etl_cvars`); `tools/sync_release_status.py` copies it into `tests/data/release_status.json`, and the tests compare. Omit for cvars that work everywhere |
| `inactive_value` | type-dependent | `default` | An extra value at which this cvar does nothing; `requires` warnings are suppressed while the cvar sits at it or at its `default` |

### `bool`

```yaml
g_antilag:
  type: bool
  default: 1
  category: network
  description: "Enable lag compensation for hit detection"
  archive: true
```

`default` must be `0` or `1` (the game engine's bool convention).

### `int`

```yaml
sv_fps:
  type: int
  default: 20
  range: [20, 125]
  category: network
  description: "Server tick rate. Cup standard: 40."
  archive: true
  common_values: [20, 40]
```

| Field | Required | Description |
|---|---|---|
| `range` | optional | Two-element list `[min, max]`. The validator rejects values outside this range; the GUI renders a Spinbox bounded by it. Omit for unbounded ints. |
| `common_values` | optional | List of integers shown as quick-select hints in the GUI. Purely cosmetic. |
| `allow_zero` | optional (0.8) | `true` = `0` (off) is valid next to `range`, for "0 = off, otherwise min..max" cvars such as `vg_fun_gravity` (0 or 100–1600): the mod clamps 1..min-1 silently, so `range` stays `[100, 1600]` and the validator reports the gap, while `0` (also as `default`) passes. The GUI Spinbox then starts at 0; the tooltip says "0 (off) or min .. max". |
| `allow_percent` | optional (0.6) | `true` = the value may also be a share of the team, `"25%"` (rounded up) or `"25%-"` (rounded down), as ETLegacy's `team_max*` limits accept. The validator accepts those strings (and rejects shares above 100 %); the GUI renders a free-text field instead of a Spinbox. `default` stays a plain integer. |

The loader checks that `range[0] <= default <= range[1]` and that
`range[0] <= range[1]`.

### `float` (since config-builder 0.3.0)

```yaml
vg_fun_fastreload_multiplier:
  type: float
  default: 1.0
  range: [0.1, 1.0]
  category: fun
  description: "Reload time multiplier (0.75 = 25% faster)"
  archive: true
```

Same fields and loader checks as `int` (`range`, `common_values`), but
values may have a fractional part. The parser coerces cfg values with
`float()`, the validator reports non-numbers and out-of-range values,
and the GUI renders a Spinbox with a 0.05 step when `range` is set.

### `string`

```yaml
sv_hostname:
  type: string
  default: "VanguardMod Server"
  category: identity
  description: "Server name shown in the server browser"
  archive: true
```

`default` may be empty.

| Field | Required | Description |
|---|---|---|
| `format` | optional (0.7) | Value format the validator checks (error on mismatch); omit for free text. `duration`: the admin system's duration syntax — number + unit `s`/`m`/`h`/`d`/`w`, combinable (`1h30m`), or `perm`/`0`; a bare number is refused. `duration_or_off` (0.8): the same plus `off` (any case, the whole value), for `vg_admin_historyexpire` where `off` means "no name history". `mod_file`: a file name the mod accepts for its own files (1–63 characters `A-Z a-z 0-9 _ . / -`, relative, no `..`, not starting with `.`, no `.pk3/.so/.dll/.dylib/.exe`). `mod_file_or_empty`: the same, or empty (= feature off). Used by the `vg_admin*` cvars, because the mod silently falls back to a default on a bad value. `db_file_or_empty` (mod v0.15.0): a plain SQLite file name as `vg_progressdb` needs it (4–63 characters `A-Z a-z 0-9 _ . -`, no `/`, not starting with `.`, no `..`, ending in `.db`, any case), or empty; mirrors the mod's `G_DB_ValidFileName`, because a bad value (like an empty one) switches off XP save, prestige and skill rating. |
| `color_codes` | optional (0.10.2), string only | `true` when the game shows the value with ET colour codes (`^1` red, `^7` white, …): server name, MOTD lines, server messages. The GUI then draws a live preview in the game's colours under the field. Default `false`; the value itself is not checked. |

### `enum`

```yaml
vanguard_netcode_profile:
  type: enum
  default: public
  options:
    - { value: cup,    label: "Cup (40fps tight)" }
    - { value: public, label: "Public (20fps standard)" }
    - { value: custom, label: "Custom" }
  category: network
  description: "Netcode preset"
  archive: true
```

| Field | Required | Description |
|---|---|---|
| `options` | yes | List of `{ value, label }` pairs. `value` is what's written to `server.cfg`; `label` is what the GUI's dropdown displays. |

`default` must equal one of the `options[*].value` entries.

### `bitmask` (since config-builder 0.6)

```yaml
sv_protect:
  type: bitmask
  default: 0
  flags:
    - { value: 1, label: "Rate-limit status/info queries (ioquake3 style)" }
    - { value: 2, label: "Drop reflected DRDoS traffic (OpenWolf style)" }
    - { value: 4, label: "Print attack warnings to the console" }
  category: security
  description: "Engine-side protection against query floods and reflection attacks"
  archive: false
```

| Field | Required | Description |
|---|---|---|
| `flags` | yes | List of `{ value, label }`. `value` is the bit as the engine sees it (1, 2, 4, 8, ...), not the bit index; each must be a distinct power of two. |
| `zero_label` | optional | Meaning of `0` when it is not simply "nothing selected" — e.g. `"all classes"` for `vg_fun_doublejump_classes`. Shown in the tooltip and under the checkboxes. |

The value in the cfg is the sum of the selected flags. The GUI renders
one checkbox per flag (kept in sync with the number in both
directions); the validator rejects negative values and bits that no
flag declares (error); the loader checks that `default` only uses
declared bits. In the legacy dict (`CVARS`) `range` is `(0, mask)` and
`flags` holds the labelled bits.

## Not configurable cvars (`not_configurable`)

```yaml
not_configurable:
  mod_version: "read-only status cvar (CVAR_ROM), set by the server itself"
  dedicated: "CVAR_INIT: only settable on the server command line (+set ...)"
  g_userAim: "cheat-protected (CVAR_CHEAT): only works with sv_cheats 1 (devmap)"
```

Cvars that exist but do nothing in a server.cfg: read-only status
cvars (`CVAR_ROM`), cvars the engine creates with `CVAR_INIT` before
any cfg runs (command line only), cheat-protected debug cvars, and
per-server secrets such as `wg_telemetry_salt`. They are not editable
in the GUI. When a cfg sets one, the validator reports
`<name> cannot be set from a cfg: <reason>` as a **warning** instead of
the generic `unknown cvar`. Names are matched case-insensitively. A
name must not appear both here and under `cvars` (load error).

## Cross-cvar requirements (`requires`)

Many cvars only matter while another cvar is switched on: `g_warmup`
is ignored unless `g_doWarmup 1`, every `vg_fun_*` tunable is ignored
unless `vg_fun 1`. Declare that with `requires`:

```yaml
vg_fun_doublejump_height:
  type: int
  default: 270
  range: [0, 1000]
  category: fun
  description: "Vertical velocity of the second jump"
  requires:
    - { cvar: vg_fun, value: 1 }
    - { cvar: vg_fun_doublejump, value: 1 }
```

Each entry has:

| Field | Required | Description |
|---|---|---|
| `cvar` | yes | Name of the prerequisite cvar. Must exist in the database and must not be the cvar itself. |
| `value` | yes | Value the prerequisite must hold. Checked against that cvar's type: `0`/`1` for bool (not `true`/`false`), within `range` for int/float, one of `options` for enum. |
| `message` | no | Custom warning text, a template with the placeholders `{cvar}`, `{value}`, `{required_cvar}`, `{required_value}` and `{actual}`. Default: `{cvar} is set but {required_cvar}={actual} — {cvar} will be ignored (requires {required_cvar}={required_value})`. |

### What the tool does with it

- **Validator** (`validate`, `generate --strict`, GUI validation
  panel): warns when the cvar is *active* — its value differs from
  its `default` and from `inactive_value` (if set) — **and** the
  prerequisite cvar is present in the config with a different value.
  Two deliberate gaps:
  - A cvar left at its default or inactive value never warns, so a cup
    config with `vg_fun 0` and untouched `vg_fun_*` defaults is clean,
    and so is a fresh GUI where every field is at its default.
  - If the prerequisite cvar is *missing* from the config, nothing is
    reported: server configs are often layered (`exec base.cfg` sets
    the switch), so the tool doesn't guess.
- **GUI**: rows with `requires` show an italic `needs vg_fun=1` hint
  before the description. It turns orange while the prerequisite is
  not met (the field currently has no effect) and is grey otherwise.
  The tooltip lists the prerequisites as well.

### `inactive_value`

A cvar at its default never warns (since 0.6: the default is what the
server uses anyway when the cfg leaves the cvar out, so it is not a
setting the admin wasted). `inactive_value` names one *more* harmless
value. `g_warmup` defaults to 60 seconds, but `g_warmup 0` is harmless
too while warmup is off, so it declares `inactive_value: 0`; any other
value warns:

```yaml
g_warmup:
  type: int
  default: 60
  range: [0, 300]
  requires:
    - cvar: g_doWarmup
      value: 1
      message: "{cvar} is set but {required_cvar}={actual} — warmup will be ignored"
  inactive_value: 0
```

The loader type-checks `inactive_value` like `default` and rejects
circular chains (`a` requires `b` requires `a`).

## Cross-cvar rules (`rules`)

Checks that span several cvars and are not a simple "A needs B=V"
prerequisite live in the top-level `rules:` list. They are evaluated
in file order after the per-cvar checks and the `requires` checks; the
issues show up in `validate`, `generate --strict` and the GUI
validation panel. There are two kinds.

Every rule has an `id` (unique, used in docs/tests), an optional
`description` (maintainer rationale, not shown to users) and an
optional `severity`.

### Severity

| Field | Required | Description |
|---|---|---|
| `severity` | no | `error` or `warning`. Default depends on the kind: `conflict` → `warning`, `increasing` → `error`. |

- **`error`** fails `validate` and `generate --strict` (exit `2`) and
  is shown red in the GUI. Use it when the combination produces
  broken game behaviour.
- **`warning`** is printed (exit `0` unless `--warnings-as-errors`) and
  shown orange in the GUI. Use it for unusual-but-working setups.

Why the defaults: a `conflict` rule describes a combination that is
*unusual* (the server runs, the admin may have a reason), so it warns.
An `increasing` rule guards thresholds the mod evaluates as
consecutive bands — an out-of-order pair makes a band unreachable,
which is a real gameplay bug, so it errors. Override per rule when a
specific rule doesn't fit its kind's default:

```yaml
  - id: some-cosmetic-order
    kind: increasing
    severity: warning        # ordering is a convention, not a bug
    cvars: [a, b]
```

The other checks have fixed severities: type/range/option violations
are errors; unknown cvars, unmet `requires` and deprecated cvars in
use are warnings (see [CLI usage](CLI_USAGE.md#severity-levels)).

### `kind: conflict` — report when all conditions hold

```yaml
rules:
  - id: high-fps-without-antilag
    kind: conflict
    when:
      - { cvar: sv_fps, op: ">=", value: 40 }
      - { cvar: g_antilag, op: "==", value: 0 }
    message: "sv_fps>=40 without g_antilag=1 is unusual for high-tickrate play"
```

| Field | Required | Description |
|---|---|---|
| `when` | yes | Non-empty list of `{cvar, op, value}` conditions; the rule fires only if **all** hold. `op` is one of `==`, `!=`, `<`, `<=`, `>`, `>=`. Ordering operators need a numeric (bool/int/float) cvar. `value` is type-checked against the cvar like a `default`. |
| `message` | yes | Issue text. May use the condition cvars' names as placeholders, e.g. `"sv_fps is {sv_fps}"`. |
| `severity` | no | Default `warning`, see [Severity](#severity). |

A condition on a cvar that is missing from the config, or whose value
is not a valid number, does **not** hold — the rule stays silent (the
bad value is reported by the per-cvar type check).

### `kind: increasing` — numeric cvars must be strictly ordered

```yaml
rules:
  - id: vg-fun-falldmg-delta-order
    kind: increasing
    cvars:
      - vg_fun_falldmg_delta_short
      - vg_fun_falldmg_delta_10
      - vg_fun_falldmg_delta_15
      - vg_fun_falldmg_delta_25
      - vg_fun_falldmg_delta_50
      - vg_fun_falldmg_delta_die
    message: "falldamage thresholds out of order: {higher} ({higher_value}) must be greater than {lower} ({lower_value}); keep short < 10 < 15 < 25 < 50 < die"
```

| Field | Required | Description |
|---|---|---|
| `cvars` | yes | Two or more distinct `int`/`float` cvars in the required order. |
| `message` | no | Template with `{lower}`, `{lower_value}`, `{higher}`, `{higher_value}`. Default: `{higher} ({higher_value}) must be greater than {lower} ({lower_value})`. |
| `severity` | no | Default `error`, see [Severity](#severity). |

One issue per adjacent pair that is not strictly increasing (equal
values count as a violation). Cvars missing from the config are
skipped and their neighbours compared directly.

### Bundled rules

| id | Severity | What it checks |
|---|---|---|
| `high-fps-without-antilag` | warning | `sv_fps >= 40` together with `g_antilag 0` (moved from the v0.1.0 Python code, message unchanged) |
| `vg-fun-falldmg-delta-order` | error | vg_fun landing thresholds `short < 10 < 15 < 25 < 50 < die` — out of order makes a damage band unreachable |
| `cup-without-cvarrules` | warning | `vanguard_netcode_profile cup` together with `vanguard_cup_cvarrules 0` — legitimate with custom `sv_cvar` rules, but the shipped client cvar rules are then off (VanguardMod v0.8.1) |

## Common error messages

The loader stops the tool at startup if `cvars.yaml` is malformed.
You'll see a message in the GUI dialog or in the CLI's stderr.

| Message | Meaning | Fix |
|---|---|---|
| `cvar database not found` | The file is missing or unreadable. | Check the path and permissions. |
| `cvar database is not valid YAML` | YAML parser couldn't read the file. | Look for unbalanced quotes, bad indentation, or stray tabs. The error usually points at the line. |
| `schema validation` (with field path) | A field has the wrong type, is missing, or is unknown. | Compare your cvar entry against an existing one of the same type. |
| `cvar 'X' references unknown category 'Y'` | A cvar's `category` doesn't match any declared category. | Add `Y` to the `categories` list, or fix the typo. |
| `bool default must be 0 or 1` | A `bool` cvar has a default like `true` (literal) or `2`. | Use the integer `0` or `1`. |
| `default 'X' is not in options` | An `enum` cvar's `default` isn't one of its `options[*].value`. | Pick a value from the options list. |
| `default N outside range [LO..HI]` | An `int` cvar's default falls outside its declared range. | Either widen the range or change the default. |
| `cvar 'X' requires unknown cvar 'Y'` | A `requires` entry names a cvar that isn't declared. | Fix the typo or add the cvar. |
| `cvar 'X' requires itself` | A `requires` entry points back at its own cvar. | Remove the entry. |
| `cvar 'X' requires Y=V: ...` | The required value doesn't fit cvar `Y` (wrong type, out of range, not an option). | Use a legal value of `Y`. |
| `bad message template` | A `message` uses an unknown `{placeholder}` or broken braces. | Use only the placeholders listed above; write `{{`/`}}` for literal braces. |
| `circular requires chain: a -> b -> a` | Two or more cvars require each other. | Break the loop. |
| `rule 'X' references unknown cvar 'Y'` | A rule condition or `cvars` list names an undeclared cvar. | Fix the typo or add the cvar. |
| `rule 'X': operator '<' needs a numeric cvar` | Ordering operator on a string/enum cvar. | Use `==` / `!=`, or a numeric cvar. |
| `rule 'X': '<name>' is <type>, increasing rules need int or float cvars` | Non-numeric cvar in an `increasing` rule. | Remove it from the list. |
| `duplicate rule id 'X'` | Two rules share an `id`. | Rename one. |

## Cookbook

### Add a new cvar

1. Pick the category. If it doesn't exist yet, see "Add a new category" below.
2. Decide the type (`bool` / `int` / `float` / `string` / `enum`).
3. Add the entry under `cvars:`. Keep it grouped near related cvars
   so the GUI ordering stays sensible.
4. Provide a clear `description` — that's the helper text the admin
   sees in the GUI. The full text (plus default, range/options and
   `since_version`) also appears in the field's hover tooltip, so it
   may be longer than the visible description column.
5. **Add the German translation** of every new text (description, enum
   option / bitmask flag labels, `zero_label`, `requires` message) to
   `src/vanguard_config_builder/data/locale/de.yaml` — English text as
   key, German text as value. `tests/test_i18n.py` fails otherwise, and
   also when you *edit* an English text without updating its German
   entry. See [Translations](TRANSLATIONS.md).
6. Save, rebuild (`go build ./cmd/vanguard-config-builder`) and start
   the new binary. `CGO_ENABLED=0 go test ./...` loads the catalogue
   with every check, and the parity goldens need a refresh
   (`python tools/make_golden.py`). If the file is invalid, the tool
   reports the loader message at start and exits. (The GUI's *Reload
   cvars & profiles*, Ctrl+R, of the Python versions is gone since
   v0.10.0: the data is embedded.)

Example — adding `g_logSync`:

```yaml
g_logSync:
  type: bool
  default: 0
  category: anticheat
  description: "Force a flush of the server log on every write"
  archive: true
```

### Add a new category

1. Pick a short lowercase `id` (e.g. `stats`).
2. Decide where in the tab order it should appear (`order` value).
   Other categories with higher `order` values get nudged to the right.
3. Add it to the `categories:` list.
4. Add (or repoint) the cvars that belong in it.

Example — adding a Stats tab (the bundled file already has `fun` at 6
and `wolfguard` at 7):

```yaml
categories:
  - { id: identity,  label: "Server Identity",  order: 1 }
  - { id: network,   label: "Network Settings", order: 2 }
  - { id: match,     label: "Match Rules",      order: 3 }
  - { id: hitbox,    label: "Hitbox / Combat",  order: 4 }
  - { id: anticheat, label: "Anti-Cheat & Dev", order: 5 }
  - { id: fun,       label: "Fun Mode (vg_fun)", order: 6 }
  - { id: wolfguard, label: "WolfGuard",        order: 7 }
  - { id: stats,     label: "Stats",            order: 8 }    # NEW
```

### Mark a cvar deprecated

Set `deprecated: true`. The GUI then shows the name struck through in
red with a "deprecated" badge, `list-cvars` appends `[DEPRECATED]`,
and the validator warns ("`X is deprecated and may be removed in a
future VanguardMod release`") whenever a config sets the cvar to
anything other than its default (or `inactive_value`). Untouched
defaults don't warn, so keeping a deprecated cvar in the database for
a transition period is harmless.

```yaml
g_oldKnockbackHack:
  type: bool
  default: 0
  category: match
  description: "Legacy knockback compatibility shim — slated for removal"
  archive: true
  deprecated: true
```

## Schema versioning

The `schema_version: 1` line at the top is mandatory. If a future
version of the config-builder introduces an incompatible change
(renamed fields, restructured shape), it will bump to `2` and refuse
to load older files; older binaries will likewise refuse to load
newer files. This is intentional — silent partial reads cause far
worse confusion than an explicit "version mismatch" error. Until
that happens, leave `schema_version` at `1`.
