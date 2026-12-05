# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke <info@wahke.lu> (https://wahke.lu)
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""VanguardMod config-builder — GUI and CLI for editing server.cfg.

The package surface mirrors what the v0.1.0 prototype exposed at the
top of ``main.py`` so existing callers (the smoke suite, downstream
scripts) keep working without code changes:

* ``CVARS`` — flat dict of cvar metadata, loaded from
  ``data/cvars.yaml`` at import time.
* ``CATEGORIES`` — list of ``(id, label)`` tuples in display order.
* ``RULES`` — cross-cvar rules from ``cvars.yaml`` as plain dicts
  (Phase 3).
* ``NOT_CONFIGURABLE`` — name -> reason for cvars that exist but
  cannot be set from a cfg (read-only, command-line only, cheat
  protected); the validator explains them instead of calling them
  unknown (0.6).
* ``PROFILES`` — flat dict of profile-name -> values dict, with each
  profile resolved through its ``extends`` chain.
* ``__version__`` — tool version string.
* ``Issue`` — the validator's result type: a message string with a
  ``severity`` (``"error"`` / ``"warning"``).
* ``generate_cfg``, ``parse_cfg``, ``validate`` — the same wrapper
  functions the GUI calls; they delegate to ``core/`` and inject the
  module-level cvar table.
* ``reload_data()`` — re-read the YAML files in place (Phase 3, used
  by the GUI's reload action).
* ``main()`` — launch the GUI. Used by ``python -m
  vanguard_config_builder`` and by the legacy entry point.

The GUI implementation lives in ``vanguard_config_builder.gui``; the
CLI in ``vanguard_config_builder.cli``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .core.cfg_generator import generate_cfg as _generate_cfg
from .core.cfg_parser import parse_cfg as _parse_cfg
from .core.cvar_database import default_database_path, load_cvar_database
from .core.issues import Issue
from .core.profiles import ProfileSet, default_profiles_path, load_profile_set
from .core.validator import _bundled_not_configurable, _bundled_rules
from .core.validator import validate as _validate

# ---------------------------------------------------------------------------
# Version
# ---------------------------------------------------------------------------
# Kept in sync with ../../VERSION manually as part of the release flow
# (M11 of Phase 2 bumps both). M11 also updates pyproject.toml's
# ``[project] version`` to match. Reading from the VERSION file at
# import time is intentionally NOT done here — it would require either
# extra package data or fragile path math that breaks in PyInstaller
# bundles. One hardcoded number, three sources to keep aligned, all
# touched together at release time.
__version__ = "0.6.1"


# ---------------------------------------------------------------------------
# Data loading — once at import, again on reload_data()
# ---------------------------------------------------------------------------
def _build_legacy_profiles_dict(
    profile_set: ProfileSet,
    cvars: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Render a loaded ProfileSet into the v0.1.0 inline shape.

    Each user-visible profile resolves through its inheritance chain;
    the human-readable ``profile_name`` becomes the dict key
    (matching the v0.1.0 keys ``"Cup / Tournament"``, ``"Public
    Server"``, ``"Practice / Scrim"``) and the merged values dict
    becomes the value. Cvar names are validated against *cvars*
    during the resolve so a typo in a profile YAML fails at load
    time, not silently in the GUI.
    """
    known = set(cvars.keys())
    out: dict[str, dict[str, Any]] = {}
    for stem in profile_set.list_names():
        resolved = profile_set.resolve(stem, valid_cvars=known)
        out[resolved.profile_name] = resolved.values
    return out


def _load_all(
    db_path: Path,
    profiles_path: Path,
) -> tuple[
    dict[str, dict[str, Any]],
    list[dict[str, Any]],
    list[tuple[str, str]],
    dict[str, dict[str, Any]],
    dict[str, str],
]:
    """Load database + profiles and build the five public tables.

    Pure with respect to module state: nothing global is touched, so
    ``reload_data`` can call it and only swap the results in once
    everything loaded cleanly.

    Returns:
        ``(cvars, rules, categories, profiles, not_configurable)`` in
        the legacy shapes.

    Raises:
        CvarDatabaseError / ProfileError: on any invalid YAML.
    """
    database = load_cvar_database(db_path)
    cvars = database.as_legacy_dict()
    rules = database.as_legacy_rules()
    categories = [(cat.id, cat.label) for cat in database.categories]
    profiles = _build_legacy_profiles_dict(load_profile_set(profiles_path), cvars)
    return cvars, rules, categories, profiles, database.not_configurable


# The four public tables. They are created ONCE and only ever mutated
# in place (see ``reload_data``), because the GUI and other callers hold
# references obtained via ``from vanguard_config_builder import CVARS``;
# rebinding the names would leave those references pointing at stale
# data.
#
# CVARS      — v0.1.0-shaped flat dict the GUI layout code and smoke
#              tests inspect. Generated from the typed schema; the YAML
#              is the source of truth.
# RULES      — cross-cvar rules (Phase 3) as plain dicts, passed to the
#              validator explicitly so the wrapper always uses the same
#              database as CVARS.
# CATEGORIES — ``(id, label)`` tuples in display order.
# PROFILES   — profile_name -> resolved values dict.
# NOT_CONFIGURABLE — cvar name -> why it cannot be set from a cfg (0.6).
CVARS: dict[str, dict[str, Any]]
RULES: list[dict[str, Any]]
CATEGORIES: list[tuple[str, str]]
PROFILES: dict[str, dict[str, Any]]
NOT_CONFIGURABLE: dict[str, str]
CVARS, RULES, CATEGORIES, PROFILES, NOT_CONFIGURABLE = _load_all(
    default_database_path(), default_profiles_path(),
)


def reload_data(
    db_path: Path | None = None,
    profiles_path: Path | None = None,
) -> None:
    """Re-read cvars.yaml and the profile YAMLs from disk (Phase 3).

    Used by the GUI's "Reload cvars & profiles" action so admins can
    edit the YAML files and pick up the change without a restart.

    All-or-nothing: everything is loaded and validated first; only if
    that succeeds are ``CVARS`` / ``RULES`` / ``CATEGORIES`` /
    ``PROFILES`` updated — in place, so existing references see the
    new content. On error the old data stays fully intact.

    Args:
        db_path: cvars.yaml to read; default is the bundled file.
        profiles_path: profile directory; default is the bundled one.
            (Both overridable mainly for tests.)

    Raises:
        CvarDatabaseError / ProfileError: when a YAML is invalid.
    """
    cvars, rules, categories, profiles, not_configurable = _load_all(
        db_path or default_database_path(),
        profiles_path or default_profiles_path(),
    )
    CVARS.clear()
    CVARS.update(cvars)
    RULES[:] = rules
    CATEGORIES[:] = categories
    PROFILES.clear()
    PROFILES.update(profiles)
    NOT_CONFIGURABLE.clear()
    NOT_CONFIGURABLE.update(not_configurable)
    # The validator caches the bundled rules for its two-argument call
    # form; drop the cache so that path sees the new file too.
    _bundled_rules.cache_clear()
    _bundled_not_configurable.cache_clear()


# ---------------------------------------------------------------------------
# Wrapper functions — keep the v0.1.0 call signatures
# ---------------------------------------------------------------------------
def generate_cfg(
    values: dict[str, Any],
    profile_name: str = "custom",
    with_header: bool = True,
    only_changed: bool = False,
) -> str:
    """Render *values* into server.cfg syntax (delegates to core).

    ``only_changed`` drops cvars that sit at their default (the GUI's
    default; see ``core.cfg_generator.generate_cfg``).
    """
    return _generate_cfg(
        values, CVARS, __version__,
        profile_name=profile_name, with_header=with_header,
        only_changed=only_changed,
    )


def parse_cfg(text: str) -> dict[str, Any]:
    """Parse server.cfg text and return a dict of cvar -> value."""
    return _parse_cfg(text, CVARS)


def validate(values: dict[str, Any]) -> list[Issue]:
    """Return a list of validation issues (strings with ``.severity``).

    ``Issue`` is a ``str`` subclass, so pre-severity callers that treat
    the result as ``list[str]`` keep working unchanged.
    """
    return _validate(values, CVARS, RULES, NOT_CONFIGURABLE)


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------
def main() -> int:
    """Launch the GUI. Used by ``python -m vanguard_config_builder``."""
    from .gui.main_window import run_gui
    return run_gui()


__all__ = [
    "CATEGORIES",
    "CVARS",
    "Issue",
    "NOT_CONFIGURABLE",
    "PROFILES",
    "RULES",
    "__version__",
    "generate_cfg",
    "main",
    "parse_cfg",
    "reload_data",
    "validate",
]
