# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Translations (English / German) for every user-visible string.

How it works
------------
English is the *source* language: every string in the code and in the
data YAMLs (cvar descriptions, enum/bitmask labels, category names,
validator templates, profile names) is written in English. Displaying
a string goes through ``_()``::

    label = _("Quick Profile")             # literal UI string
    text = _(meta["description"])          # catalogue text from cvars.yaml
    msg = _("{cvar}: value {value} out of range").format(...)

``_()`` looks the English text up in the active language's catalogue
(``data/locale/<lang>.yaml``, a flat ``English: Deutsch`` mapping) and
returns the translation, or the English text when the language is
English or no translation exists. Placeholders (``{cvar}``) are
translated as part of the template and filled in *after* the lookup.

``N_()`` only *marks* a string for the catalogue without translating
it — for module-level constants that are translated later, at display
time, when the user may already have switched the language.

Why a YAML catalogue and not gettext .po/.mo
--------------------------------------------
* No build step: gettext needs compiled ``.mo`` files (``msgfmt``),
  which would have to be generated in every build/release job or be
  committed and kept fresh by a CI check. The YAML file is read as-is.
* No new dependency: PyYAML is already required for ``cvars.yaml``.
* PyInstaller: it is one more plain data file, bundled with the same
  ``--add-data`` pattern as ``cvars.yaml`` / ``profiles/``.
* Keyed by the English text, like gettext msgids, so the catalogue
  stays shared between UI strings and catalogue texts (duplicates such
  as the 79 "not configurable" reasons collapse to one entry) and a
  changed English text automatically shows up as "missing German
  translation" in ``tests/test_i18n.py`` instead of silently keeping
  an outdated German text.

Completeness is enforced by ``tests/test_i18n.py``: every ``_()`` /
``N_()`` literal in the package and every text in ``cvars.yaml`` and
the profile YAMLs must have a German entry, placeholders must match,
and the catalogue may not carry stale entries.

Language selection (``resolve_language``), first match wins:

1. CLI ``--lang en|de``
2. environment variable ``VGM_LANG``
3. the choice saved from the GUI's "Language / Sprache" menu
   (``settings.json`` in the user's config directory)
4. the OS locale: ``de*`` -> German, anything else -> English

The library default (when nothing calls ``set_language``) is English,
so importing the package from scripts or the test suite never depends
on the machine's locale.
"""

from __future__ import annotations

import json
import locale
import os
import sys
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from ._resources import locale_dir

# 0.6.1: C-accelerated safe loader (libyaml), see _yaml.py.
from ._yaml import safe_load as _yaml_load

# Supported language codes. English first: it is the source language
# and the fallback for everything else.
SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "de")
DEFAULT_LANGUAGE = "en"

# Native names for the language menu. Deliberately *not* translated:
# a user who cannot read the current UI language must still recognise
# their own language in the menu.
LANGUAGE_NAMES: dict[str, str] = {"en": "English", "de": "Deutsch"}

# Environment variable that overrides the saved/OS language (handy for
# scripts, CI and testing the other language without touching the GUI).
ENV_VAR = "VGM_LANG"

# Directory name below the platform config dir that holds settings.json.
APP_DIR_NAME = "vanguard-config-builder"
SETTINGS_FILE = "settings.json"

# The active language. Module state on purpose: ``_()`` is called from
# deep inside the validator, the tooltip formatter and the CLI, and
# threading a language argument through every call would touch every
# public signature. The tool is single-threaded (Tk main loop / one
# CLI run), so a module global is safe.
_current: str = DEFAULT_LANGUAGE


class LocaleError(Exception):
    """Raised when a locale catalogue is missing or malformed."""


# ---------------------------------------------------------------------------
# Catalogue loading
# ---------------------------------------------------------------------------
def catalogue_path(lang: str, directory: Path | None = None) -> Path:
    """Path of the catalogue file for *lang* (``data/locale/<lang>.yaml``)."""
    return (directory or locale_dir()) / f"{lang}.yaml"


@cache
def load_catalogue(lang: str) -> dict[str, str]:
    """English -> *lang* mapping from the bundled catalogue (cached).

    English has no catalogue (it is the source language) and maps to
    an empty dict. Cached because ``_()`` runs for every widget label
    and tooltip; the file never changes while the tool runs.

    Raises:
        LocaleError: when the file is missing or not a
            ``messages: {str: str}`` mapping. A broken bundle should
            fail loudly in the test suite rather than silently show
            English.
    """
    if lang == DEFAULT_LANGUAGE:
        return {}
    path = catalogue_path(lang)
    try:
        data = _yaml_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise LocaleError(f"cannot read locale catalogue {path}: {exc}") from exc
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in messages.items()
    ):
        raise LocaleError(f"{path}: expected a 'messages:' mapping of strings to strings")
    return messages


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------
def _(text: str) -> str:
    """Translate *text* (English source) into the active language.

    Falls back to *text* itself for English, for empty/None-ish input
    and for strings the catalogue does not know (e.g. descriptions of a
    user-edited cvars.yaml) — showing English is better than showing
    nothing.
    """
    if not text or _current == DEFAULT_LANGUAGE:
        return text
    try:
        return load_catalogue(_current).get(text, text)
    except LocaleError:
        # A broken/missing catalogue in a user's install must not crash
        # the GUI; the test suite catches it for the bundled one.
        return text


def N_(text: str) -> str:  # noqa: N802 — gettext naming convention
    """Mark *text* for translation without translating it now.

    Used for module-level constants: they are evaluated once at import
    (always English), and translated with ``_()`` where they are shown.
    The test suite collects ``N_()`` literals like ``_()`` literals.
    """
    return text


def get_language() -> str:
    """The active language code (``"en"`` or ``"de"``)."""
    return _current


def set_language(lang: str) -> str:
    """Activate *lang* (normalised; unknown values fall back to English).

    Returns:
        The language actually activated.
    """
    global _current
    _current = normalize_language(lang) or DEFAULT_LANGUAGE
    return _current


# ---------------------------------------------------------------------------
# Language detection / resolution
# ---------------------------------------------------------------------------
def normalize_language(value: str | None) -> str | None:
    """Map a locale-ish string to a supported code, or ``None``.

    Accepts plain codes (``de``, ``EN``), POSIX locales (``de_DE.UTF-8``,
    ``de-AT``) and the Windows names ``locale.getlocale()`` returns
    (``German_Germany``). Anything else (``fr_FR``, ``C``, ``POSIX``,
    empty) is ``None`` so the caller can try the next source.
    """
    if not value:
        return None
    v = value.strip().lower()
    if v.startswith("de") or v.startswith("german"):
        return "de"
    if v.startswith("en") or v.startswith("english"):
        return "en"
    return None


def _windows_ui_language() -> str | None:
    """German/English from the Windows UI language, or ``None``.

    ``GetUserDefaultUILanguage`` returns a LANGID whose low 10 bits are
    the primary language (0x07 = German, 0x09 = English). Used first on
    Windows because the C-runtime locale often stays ``C`` there.
    """
    try:
        import ctypes

        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
    except (AttributeError, OSError, ImportError):
        return None
    primary = int(langid) & 0x3FF
    return {0x07: "de", 0x09: "en"}.get(primary)


def detect_os_language(env: Mapping[str, str] | None = None) -> str:
    """The OS UI language: ``"de"`` for any German locale, else ``"en"``.

    Order: the POSIX variables gettext itself honours (``LANGUAGE``,
    ``LC_ALL``, ``LC_MESSAGES``, ``LANG``), then the Windows UI
    language, then ``locale.getlocale()`` (covers macOS app bundles
    without ``LANG``). The first *set* source decides, so an English
    ``LANG`` on a German Windows box still means English.
    """
    env = os.environ if env is None else env
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        raw = env.get(var)
        if raw:
            # LANGUAGE may be a priority list "de:en"; the first counts.
            first = raw.split(":")[0]
            if first and first not in ("C", "POSIX"):
                return normalize_language(first) or DEFAULT_LANGUAGE
    if sys.platform == "win32":
        win = _windows_ui_language()
        if win:
            return win
    try:
        loc = locale.getlocale()[0]
    except ValueError:
        loc = None
    return normalize_language(loc) or DEFAULT_LANGUAGE


def resolve_language(
    cli_lang: str | None = None,
    env: Mapping[str, str] | None = None,
    settings: Mapping[str, Any] | None = None,
) -> str:
    """Pick the UI language: CLI > ``VGM_LANG`` > saved setting > OS.

    Args:
        cli_lang: Value of ``--lang`` (argparse already limits it to
            the supported codes), or ``None``.
        env: Environment (default ``os.environ``; injectable for tests).
        settings: Parsed settings.json (default: read from disk).
    """
    env = os.environ if env is None else env
    for candidate in (cli_lang, env.get(ENV_VAR)):
        lang = normalize_language(candidate)
        if lang:
            return lang
    if settings is None:
        settings = load_settings()
    saved = normalize_language(str(settings.get("language") or ""))
    if saved:
        return saved
    return detect_os_language(env)


# ---------------------------------------------------------------------------
# Persisted settings (GUI language choice)
# ---------------------------------------------------------------------------
def config_dir(env: Mapping[str, str] | None = None) -> Path:
    """Per-user config directory for this tool (not created here).

    The app had no settings file before the language menu, so this is
    the first: ``%APPDATA%`` on Windows, ``~/Library/Application
    Support`` on macOS, ``$XDG_CONFIG_HOME`` (default ``~/.config``)
    elsewhere — the platform conventions, without a dependency such as
    platformdirs.
    """
    env = os.environ if env is None else env
    if sys.platform == "win32" and env.get("APPDATA"):
        base = Path(env["APPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / APP_DIR_NAME


def settings_path(env: Mapping[str, str] | None = None) -> Path:
    """Path of ``settings.json`` (see ``config_dir``)."""
    return config_dir(env) / SETTINGS_FILE


def load_settings(path: Path | None = None) -> dict[str, Any]:
    """Saved settings as a dict; ``{}`` if absent or unreadable.

    Never raises: a corrupt or foreign settings file must not keep the
    tool from starting, it just means "nothing saved".
    """
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_language(lang: str, path: Path | None = None) -> bool:
    """Persist *lang* in settings.json, keeping other keys.

    Returns:
        ``True`` on success, ``False`` if the file could not be written
        (read-only home, sandbox) — the switch still applies for the
        running session, it just won't survive a restart.
    """
    path = path or settings_path()
    data = load_settings(path)
    data["language"] = lang
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError:
        return False
    return True
