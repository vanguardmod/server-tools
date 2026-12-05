# Translations (English / German)

The config builder is bilingual. **Every user-visible string needs EN + DE**
— in the Python code and in the data YAMLs. The test suite enforces it.

## How it works

- English is the source language. Code and YAML are written in English.
- Displaying a text goes through `_()` from `vanguard_config_builder.i18n`:

  ```python
  from ..i18n import N_, _

  ttk.Label(parent, text=_("Quick Profile"))                  # UI literal
  ttk.Label(parent, text=_(meta["description"]))              # text from cvars.yaml
  error(_("{cvar}: value {value} out of range [{low}..{high}]").format(...))
  STATUS_TITLE = N_("Validation")   # module constant: mark now, _() when shown
  ```

- `_()` looks the English text up in `src/vanguard_config_builder/data/locale/de.yaml`
  (a flat `messages:` mapping, English text → German text) when German is
  active, and falls back to English otherwise.
- Why YAML and not gettext `.po`/`.mo`: no compile step in the build/release
  jobs, no committed binary files to keep fresh, no new dependency (PyYAML is
  already required), and PyInstaller bundles it like `cvars.yaml`
  (`data/locale` in `packaging/vanguard-config-builder.spec`). Details in the
  `i18n.py` docstring.

## Adding or changing a string

1. Write the English text in code (`_("...")` / `N_("...")`, one complete
   sentence or phrase per template — no gluing of fragments, put values in
   `{named}` placeholders and call `.format()` *after* `_()`), or in
   `cvars.yaml` / a profile YAML.
2. Add `"English text": "Deutscher Text"` to `data/locale/de.yaml` (any
   place; the section comments are only for orientation). When you edit an
   English text, change the key of its German entry too.
3. Run `python -m pytest tests/test_i18n.py`. It fails on
   - a `_()`/`N_()` literal or a YAML text (category label, cvar
     description, enum option / bitmask flag / zero label, `requires` or
     rule message, not-configurable reason, profile name/description)
     without a German entry,
   - stale German entries whose English key no longer exists,
   - German texts with different `{placeholders}` than the English one,
   - GUI widgets that get a bare string as `text=` / `label=` / `title=`.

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
`tests/conftest.py` pins `VGM_LANG=en` for the test suite.
