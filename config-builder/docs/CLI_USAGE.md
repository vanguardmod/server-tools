# Command-Line Usage

The config-builder ships with a CLI that exposes the same data the
GUI uses, so you can render profiles and validate cfgs from scripts,
Ansible playbooks, CI pipelines, or just a one-off shell command.

## Invoking the CLI

The release binary (`vanguard-config-builder-<platform>-<version>`,
renamed or not) is the command; the examples call it
`vanguard-config-builder`:

```bash
vanguard-config-builder COMMAND [OPTIONS]
```

From a checkout, build it with Go first (module root `config-builder/`):

```bash
cd config-builder
go build ./cmd/vanguard-config-builder                         # GUI + CLI
CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder   # CLI only
./vanguard-config-builder COMMAND [OPTIONS]
```

Since v0.10.0 the binaries are built from the Go code; the CLI —
subcommands, flags, help text, output and exit codes — is the same as in
the Python versions up to v0.9.1, byte for byte (checked against goldens
in CI). The legacy Python package still works from a checkout
(`pip install -e .`, or `python -m vanguard_config_builder COMMAND`)
until it is removed.

Without a command the GUI launches — same behavior as v0.1.0's
double-click flow. A **CLI-only build** has no GUI: the release binaries
for Linux x86, Linux ARMv7 and Windows ARM64, and any build made with
`-tags nogui` or `CGO_ENABLED=0`. Started without a command it prints
"This build of the config builder has no GUI. Use a subcommand (see
--help)." (German with `--lang de`) to stderr and exits with `3`; every
subcommand works as usual.

### Language (`--lang`, `VGM_LANG`)

Messages and `--help` are available in English and German:

```bash
vanguard-config-builder --lang de validate server.cfg
vanguard-config-builder validate server.cfg --lang de   # also fine
VGM_LANG=de vanguard-config-builder list-profiles
```

Order: `--lang` > `VGM_LANG` > the language saved in the GUI > the OS
locale (`de*` → German, else English). For scripts that parse output,
pass `--lang en` (or set `VGM_LANG=en`) to pin English. These parts stay
English regardless: the `[error]` / `[warning]` tags, `list-cvars
--format json`, and the generated cfg (incl. its comments). The
`message` texts of `validate --format json` follow the chosen language.

## Subcommand overview

| Command | Purpose |
|---|---|
| `generate` | Render a profile to a `server.cfg` file |
| `validate` | Check an existing `server.cfg` for problems |
| `list-profiles` | Print the bundled profiles |
| `list-cvars` | Print the known cvar database |
| `diff` | Compare two `server.cfg` files cvar-by-cvar |
| `admin-levels generate` / `admin-levels validate` | Write or check the admin levels file `vg_adminlevels.cfg` (0.7) |

`--help` works at every level:

```bash
vanguard-config-builder --help
vanguard-config-builder generate --help
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success — warnings may have been printed |
| `1` | Usage error (argparse output, e.g. missing required flag) |
| `2` | Validation **errors** found — by `validate`, or by `generate --strict`. With `--warnings-as-errors`, warnings count too. |
| `3` | IO / configuration error — file not found, profile not found, unwritable path; also a CLI-only build started without a command |

CI pipelines should treat `2` as "config has problems, fix it" and
`3` as "infrastructure issue, retry won't help".

## Severity levels

Every validation issue is either an **error** or a **warning**:

| Severity | Meaning | Produced by |
|---|---|---|
| `error` | The config is broken — the engine/mod rejects, clamps or misreads the value, or game behaviour breaks. Fails `validate` / `generate` (exit `2`). | wrong type / unparseable value, out-of-range number, invalid enum option, bool not `0`/`1`, `increasing` rules (default), any rule declared `severity: error` |
| `warning` | The config works but is probably not what you meant. Printed, exit `0`. | unknown cvar (not in the database — e.g. an engine cvar, or a typo), unmet `requires` (the setting is ignored), deprecated cvar in use, `conflict` rules (default), any rule declared `severity: warning` |

Pass `--warnings-as-errors` (both `validate` and `generate`) to fail
on warnings too — the behaviour of config-builder 0.3.0 and earlier,
where every issue exited `2`. Rule severities are configured per rule
in `cvars.yaml`, see
[Cross-cvar rules](CVAR_DATABASE_SCHEMA.md#severity).

---

## `generate` — render a profile

```text
vanguard-config-builder generate --profile NAME -o PATH
                                 [--no-header]
                                 [--strict | --no-strict]
                                 [--warnings-as-errors]
```

Resolves PROFILE through its `extends:` chain, validates the result
against the cvar schema (unless you opt out), and writes the rendered
cfg to OUTPUT.

| Flag | Default | Description |
|---|---|---|
| `--profile NAME` | required | Profile filename stem (e.g. `cup`, `public`, `scrim`). Run `list-profiles` to see what's available. |
| `-o`, `--output PATH` | required | Where to write the cfg. The file is overwritten if it exists. |
| `--no-header` | header on | Skip the `// Generated by ...` metadata block at the top. Use for diff-friendly outputs. |
| `--strict` / `--no-strict` | strict on | Validate before writing; fail with exit `2` (nothing written) on **errors**. Warnings are printed to stderr and the file is still written. With `--no-strict` validation is skipped and the file is always written. |
| `--warnings-as-errors` | off | With `--strict`: warnings also fail with exit `2` and nothing is written. |

### Examples

Render the bundled Cup profile and write to `/etc/vanguard/server.cfg`:

```bash
vanguard-config-builder generate --profile cup -o /etc/vanguard/server.cfg
```

Render without the metadata header (useful for cfgs you check into git):

```bash
vanguard-config-builder generate --profile public -o public.cfg --no-header
```

Force-write even if validation complains (rare; usually the validator
is right):

```bash
vanguard-config-builder generate --profile experimental \
                                 -o /tmp/experimental.cfg --no-strict
```

Exit codes:
- `0` — file written; no errors (warnings may have been printed to
  stderr), or `--no-strict` set
- `2` — `--strict` found validation errors (or any issue with
  `--warnings-as-errors`); nothing was written
- `3` — profile not found, unwritable output path, broken cvar database

---

## `validate` — check an existing cfg

```text
vanguard-config-builder validate FILE [--format text|json]
                                     [--warnings-as-errors]
```

Parses FILE and reports cvar-schema and cross-cvar issues, each with a
[severity](#severity-levels):

- Unknown cvars (not in the database) — warning
- Cvars that exist but cannot be set from a cfg (read-only, command-line
  only, cheat-protected; the `not_configurable` list in `cvars.yaml`) —
  warning with the reason (0.6)
- Invalid bitmask values (negative, or bits no flag declares) — error (0.6)
- Type mismatches (`sv_fps "abc"`) — error
- Out-of-range integers / floats — error
- Invalid enum values — error
- Cross-cvar warnings (e.g. `g_warmup` set with `g_doWarmup=0`, or a
  changed `vg_fun_*` cvar with `vg_fun 0`). These come from the
  `requires` declarations in `cvars.yaml` — see
  [Cvar Database Schema](CVAR_DATABASE_SCHEMA.md#cross-cvar-requirements-requires).
  Always warnings.
- Deprecated cvars set to a non-default value — warning
- Cross-cvar rules from the `rules:` list in `cvars.yaml` (e.g.
  `sv_fps>=40` without antilag — warning; vg_fun falldamage thresholds
  out of order — error) — see [Cross-cvar rules](CVAR_DATABASE_SCHEMA.md#cross-cvar-rules-rules).

| Flag | Default | Description |
|---|---|---|
| `--format text` | text | One issue per line as `  - [severity] message`, errors first. |
| `--format json` | | Machine-readable, see below. |
| `--warnings-as-errors` | off | Exit `2` on warnings too, not only on errors. |

JSON report (`issues` keeps the config order; changed in 0.4 from a
list of bare strings to objects):

```json
{
  "file": "server.cfg",
  "valid": false,
  "warnings_as_errors": false,
  "error_count": 1,
  "warning_count": 1,
  "issues": [
    {"severity": "error", "message": "sv_fps: value 9999 out of range [20..125]"},
    {"severity": "warning", "message": "unknown cvar: my_engine_cvar"}
  ],
  "cvar_count": 2
}
```

`valid` mirrors the exit code: it is `false` exactly when the run
exits `2` (errors, or any issue with `--warnings-as-errors`).

### Examples

Quick check of an in-place config:

```bash
vanguard-config-builder validate /etc/vanguard/server.cfg
```

Output on a clean file:

```text
/etc/vanguard/server.cfg: OK (24 cvars)
```

Output on a file with only warnings (exit `0`):

```text
/etc/vanguard/server.cfg: OK with warnings (24 cvars, 0 errors, 1 warning):
  - [warning] g_warmup is set but g_doWarmup=0 — warmup will be ignored
```

Output on a file with errors (exit `2`):

```text
/etc/vanguard/server.cfg: FAILED (1 error, 1 warning):
  - [error] sv_fps: value 9999 out of range [20..125]
  - [warning] g_warmup is set but g_doWarmup=0 — warmup will be ignored
```

Pipe JSON output into `jq` for tooling, e.g. only the errors:

```bash
vanguard-config-builder validate server.cfg --format json \
  | jq -r '.issues[] | select(.severity == "error") | .message'
```

Exit codes:
- `0` — no errors (warnings may be listed)
- `2` — at least one error (or any issue with `--warnings-as-errors`)
- `3` — file not found / unreadable

---

## `list-profiles`

```text
vanguard-config-builder list-profiles
```

Prints the user-visible profiles bundled with the tool: filename
stem, display label, description, inheritance chain, and resolved
cvar count. Profiles starting with `_` (abstract bases) are not
listed.

### Example

```text
$ vanguard-config-builder list-profiles
cup         Cup / Tournament
            ESL-ready competitive setup (40fps, 6v6, strict class limits)
            (chain: cup <- _base, 19 cvars)
public      Public Server
            32-slot pub setup (20fps, no friendly fire, unlimited classes)
            (chain: public <- _base, 19 cvars)
scrim       Practice / Scrim
            Fast practice loop with diagnostics enabled
            (chain: scrim <- _base, 19 cvars)
```

Exit code: always `0` unless a profile YAML is broken.

---

## `list-cvars`

```text
vanguard-config-builder list-cvars [--category ID] [--format text|json]
```

Prints every cvar known to the tool. Use `--category` to narrow by
category (`identity`, `network`, `match`, `hitbox`, `anticheat`,
`fun`, `wolfguard` —
whatever your `cvars.yaml` declares).

| Flag | Description |
|---|---|
| `--category ID` | Show only cvars in this category. |
| `--format text` (default) | Aligned columns: name, type, category, default, then optional markers: `[SECRET]`, `since=<VanguardMod version>`, `[DEPRECATED]`. |
| `--format json` | Array of `{name, type, default, category, description, archive, secret, since_version, deprecated, requires}` objects. `since_version` is `null` for engine cvars; `requires` is a list of `{cvar, value}`. |

### Examples

```bash
$ vanguard-config-builder list-cvars --category network
sv_fps                          int       network     default=20
sv_maxclients                   int       network     default=32
g_antilag                       bool      network     default=1
g_antiwarp                      bool      network     default=1
vanguard_netcode_profile        enum      network     default='public'

$ vanguard-config-builder list-cvars --category fun | head -2
vg_fun                          bool      fun         default=0  since=v0.7.0
vg_fun_falldmg_dmg_10           int       fun         default=10  since=v0.7.1
```

List every cvar a server needs VanguardMod v0.7.3 or newer for:

```bash
vanguard-config-builder list-cvars --format json \
  | jq -r '.[] | select(.since_version == "v0.7.3") | .name'
```

Generate a documentation table from JSON:

```bash
vanguard-config-builder list-cvars --format json \
  | jq -r '.[] | [.name, .type, .description] | @tsv' \
  > cvars.tsv
```

Exit code: always `0` unless the cvar database is broken.

---

## `diff` — compare two cfgs

```text
vanguard-config-builder diff A B
```

Parses two cfg files and reports cvar-level differences:

- `+ cvar = value` — present in B, absent in A
- `- cvar = value` — present in A, absent in B
- `~ cvar: old -> new` — value changed

Output is sorted by cvar name so two runs against the same inputs
produce identical output (good for `git diff`-style review).

### Example

```bash
$ vanguard-config-builder diff /etc/vanguard/server.cfg.before \
                               /etc/vanguard/server.cfg.after
# /etc/vanguard/server.cfg.before vs /etc/vanguard/server.cfg.after (3 change(s))
+ vanguard_dev = 1
- g_warmup = 30
~ sv_fps: 20 -> 40
```

Exit codes:
- `0` — comparison done (regardless of whether differences were found)
- `3` — file not found / unreadable

---

## `admin-levels` — the admin levels file (0.7)

```text
vanguard-config-builder admin-levels generate -o PATH [--from FILE]
                                              [--warnings-as-errors]
vanguard-config-builder admin-levels validate FILE [--format text|json]
                                                   [--warnings-as-errors]
```

The VanguardMod admin system (mod v0.10.0, mod `docs/ADMIN.md`) reads
its levels — number, name, greeting, permissions — from
`vg_adminlevels.cfg` in the mod's home directory (cvar `vg_adminlevels`).

- `generate` writes the mod's six default levels (Guest … Server Owner),
  byte-for-byte the layout the server writes itself. With `--from FILE`
  it reads an existing levels file, checks it and writes it back sorted
  and normalised (the `letters`/`flags` notation of each level is kept).
  Validation errors in FILE stop it with exit `2`; warnings go to stderr.
- `validate` checks FILE the way the server reads it and reports, with
  [severities](#severity-levels):
  - errors: duplicate level numbers, numbers outside 0–999999, more than
    32 levels, `[level]` without a valid `level =`, unknown permission
    names or letters (e.g. `kik`), texts longer than the server's buffers
    (name 39, greeting 127, letters/flags 255, line 511 characters);
  - warnings: missing `# vg_adminlevels 1` first line, unknown keys or
    sections, `[admin]`/`[ban]`/`[mute]`/`[warn]` records (they belong
    in the database), characters the server replaces (`" ; \`), a level
    without a name, no level 0.
  `--format json` prints the same object as `validate --format json`,
  with `level_count` instead of `cvar_count`.

The admin **database** (`vg_admin.db`: admins, bans, mutes, warnings) is
written by the server only; `generate` refuses an output name ending in
`.db`.

```bash
$ vanguard-config-builder admin-levels generate -o ~/.etlegacy/vanguard/vg_adminlevels.cfg
wrote /home/et/.etlegacy/vanguard/vg_adminlevels.cfg (6 levels)
$ vanguard-config-builder admin-levels validate vg_adminlevels.cfg
vg_adminlevels.cfg: FAILED (1 errors, 0 warnings):
  - [error] level 2 (line 23): unknown permission(s): kik
```

Exit codes: `0` OK (possibly with warnings), `2` errors (or warnings with
`--warnings-as-errors`), `3` file not found / unwritable / `.db` output.

---

## Headless use cases

### Render config in Ansible

```yaml
- name: Render VanguardMod server.cfg from Cup profile
  ansible.builtin.command:
    cmd: >
      vanguard-config-builder generate
        --profile cup
        -o /etc/vanguard/server.cfg
        --strict
  notify: restart vanguardmod
  changed_when: true
```

The `--strict` default-on means a broken profile fails the playbook
loudly; the validator is your safety net before reload.

### Validate config in CI

A GitHub Actions step that fails the PR if the committed cfg has
problems:

```yaml
- name: Validate server.cfg
  run: |
    pip install vanguard-config-builder
    vanguard-config-builder validate ops/server.cfg --format json \
      | tee validation.json
    test "$(jq -r .valid validation.json)" = "true"
```

Exit `2` from `validate` propagates as a non-zero step result and
fails the workflow. Warnings don't fail it; add `--warnings-as-errors`
for a zero-hint policy.

### Diff configs before deploy

Quick sanity check during a deploy script:

```bash
#!/usr/bin/env bash
set -euo pipefail

vanguard-config-builder diff /etc/vanguard/server.cfg \
                             /tmp/staged-server.cfg \
  | tee /tmp/cfg-diff.txt

read -rp "Apply changes? [y/N] " ans
[[ "$ans" == "y" ]] || exit 1

cp /tmp/staged-server.cfg /etc/vanguard/server.cfg
systemctl reload vanguardmod
```

### Render multiple profiles in one shot

```bash
for p in cup public scrim; do
  vanguard-config-builder generate \
    --profile "$p" \
    -o "/etc/vanguard/profiles/${p}.cfg"
done
```

## When to use which

| If you... | Use |
|---|---|
| Need a fresh `server.cfg` from a known profile | `generate` |
| Got an existing cfg from somewhere and want to sanity-check it | `validate` |
| Want to know what profiles are available | `list-profiles` |
| Want to know what cvars exist or filter by category | `list-cvars` |
| Want to review a config change before applying | `diff` |
| Want the GUI for interactive editing | run the binary with no subcommand (not on the CLI-only builds) |
