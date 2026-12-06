# Translations (English / German)

The config builder is bilingual. **Every user-visible string needs EN + DE**
— in the Go code (since v0.10.0 the shipped GUI and CLI), in the legacy
Python code (until it is removed) and in the data YAMLs. The test suite
enforces it. Both implementations share one catalogue,
`src/vanguard_config_builder/data/locale/de.yaml`.

## How it works

- English is the source language. Code and YAML are written in English.
- **Go:** displaying a text goes through `i18n.T()` from
  `internal/i18n`; `i18n.N()` only marks a literal for the scanner
  (package-level tables) and returns it unchanged, `T()` is applied when
  it is shown. Placeholders are filled *after* the lookup:

  ```go
  widget.NewLabel(i18n.T("Quick Profile"))                        // UI literal
  i18n.T(c.Description)                                           // text from cvars.yaml
  fill(i18n.T("Version {version}"), "version", v)                 // GUI helper (internal/gui/i18nfmt.go)
  var PermissionLabels = map[string]string{"bot": i18n.N("!bot: Omni-bot control ...")}
  ```

  The German catalogue is embedded into the binary
  (`data/embed.go`), so a translation change needs a rebuild.
- **Python (legacy):** displaying a text goes through `_()` from
  `vanguard_config_builder.i18n`:

  ```python
  from ..i18n import N_, _

  ttk.Label(parent, text=_("Quick Profile"))                  # UI literal
  ttk.Label(parent, text=_(meta["description"]))              # text from cvars.yaml
  error(_("{cvar}: value {value} out of range [{low}..{high}]").format(...))
  STATUS_TITLE = N_("Validation")   # module constant: mark now, _() when shown
  ```

- `i18n.T()` / `_()` look the English text up in `src/vanguard_config_builder/data/locale/de.yaml`
  (a flat `messages:` mapping, English text → German text) when German is
  active, and falls back to English otherwise.
- Why YAML and not gettext `.po`/`.mo`: no compile step in the build/release
  jobs, no committed binary files to keep fresh, no extra dependency (the Go
  build embeds it with `go:embed` like `cvars.yaml`; Python reads it with
  PyYAML). Details in the `internal/i18n` package comment and the `i18n.py`
  docstring.

## Adding or changing a string

1. Write the English text in code — Go: `i18n.T("...")` / `i18n.N("...")`
   with **one string literal** (or literals joined with `+`) as the first
   argument, never a variable built at run time, or the scanner cannot see
   it; Python: `_("...")` / `N_("...")`. One complete sentence or phrase
   per template — no gluing of fragments; put values in `{named}`
   placeholders and fill them *after* the lookup (`fill(...)` in Go,
   `.format()` in Python). Or write it in `cvars.yaml` / a profile YAML.
2. Add `"English text": "Deutscher Text"` to `data/locale/de.yaml` (any
   place; the section comments are only for orientation). When you edit an
   English text, change the key of its German entry too.
3. Run `python -m pytest tests/test_i18n.py`. It scans the Python code,
   the YAMLs **and every non-test `*.go` file under `config-builder/`**
   (the literal first argument of `i18n.T`, `i18n.N` and package-local
   `tr` helpers). It fails on
   - a Go `i18n.T`/`i18n.N` literal, a Python `_()`/`N_()` literal or a YAML text (category label, cvar
     description, enum option / bitmask flag / zero label, `requires` or
     rule message, not-configurable reason, profile name/description)
     without a German entry,
   - stale German entries whose English key no longer exists in either
     implementation (an entry only Go uses is not stale),
   - German texts with different `{placeholders}` than the English one,
   - tkinter widgets that get a bare string as `text=` / `label=` /
     `title=` (Python only; in Go, review that every user-visible literal
     is wrapped in `i18n.T`).

   The Go side has its own tests too: `go test ./internal/i18n/` (lookup,
   language resolution) and the parity goldens, which run the CLI in
   English and German.

New cvars (e.g. more Fun-mode cvars) therefore always come with their German
description and labels in the same commit.

## German style

- Lowercase "du", short and natural, no word-by-word translation.
- ET terms the German community uses stay English: Cvar (*die* Cvar), Map,
  Warmup, Spawn/Respawn, Referee, Shoutcaster, Stopwatch, Limbo, Axis/Allies,
  the class names (Medic, Engineer, Field Ops, Covert Ops, Soldier), XP,
  Skill, Hitbox, Antilag, Rcon, MOTD, Friendly Fire, Kick/Ban/Mute.
- default → Standard, enabled/disabled → aktiviert/deaktiviert, on/off → an/aus.
- Keep cvar names, values, colour codes and `{placeholders}` verbatim.

## Deliberately not translated

- cvar names and the generated `server.cfg` incl. its comments — cfg files
  are shared between communities and tools;
- the CLI's `[error]` / `[warning]` tags and `list-cvars --format json` —
  stable for grep and scripts;
- the About credit line "Created by wahke" (owner decision) and the
  bilingual menu label "Language / Sprache" plus the native language names;
- load/schema errors about a broken `cvars.yaml` (aimed at its editor;
  the YAML is English).

## Language selection

`--lang en|de` > `VGM_LANG` > the GUI menu choice saved in `settings.json`
(user config dir, see README) > OS locale (`de*` → German) > English. The
library default without any of these (scripts, tests) is English;
`tests/conftest.py` pins `VGM_LANG=en` for the test suite. Go and Python
read and write the same `settings.json`, so a choice made in one is used by
the other. The OS locale comes from `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG` (and
the UI language on Windows), as in Python; on macOS, when none of these
variables is set (started from Finder), the Go build falls back to
English, while the Python version asked the system locale.
