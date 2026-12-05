# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke <info@wahke.lu> (https://wahke.lu)
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Bundle-aware paths to the YAML data files and the GUI brand assets.

Two execution contexts need different lookups:

* **Source / editable / wheel install** — the data files ship as
  package data inside ``vanguard_config_builder/data/``. We can find
  them via ``Path(__file__).parent``.

* **PyInstaller --onefile bundle** — at runtime the bundle extracts
  to a temp directory exposed as ``sys._MEIPASS``. The release
  workflow's ``pyinstaller --add-data`` puts the data files at
  ``sys._MEIPASS/vanguard_config_builder/data/``.

Both core/cvar_database.py and core/profiles.py call into the
helpers below so the path resolution happens in exactly one place.

The GUI's brand images (``assets/`` — VanguardMod emblem PNGs and the
Windows ``favicon.ico``, used for the window icon and the About
dialog) resolve the same way: package data for pip installs, an extra
``--add-data`` for the PyInstaller bundles. They are plain files, not
importlib.resources lookups, because Tk wants a real filesystem path
(``PhotoImage(file=...)`` / ``iconbitmap``) and a zipped install is
not a supported layout for this tool anyway.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _bundle_root() -> Path:
    """Directory that holds the bundled ``data/`` subtree.

    Returns ``Path(sys._MEIPASS) / "vanguard_config_builder"`` when
    running from a PyInstaller bundle, or the package directory
    (``Path(__file__).parent``) when running from source.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "vanguard_config_builder"
    return Path(__file__).resolve().parent


def cvars_yaml_path() -> Path:
    """Absolute path to the bundled ``cvars.yaml``."""
    return _bundle_root() / "data" / "cvars.yaml"


def profiles_dir() -> Path:
    """Absolute path to the bundled ``data/profiles/`` directory."""
    return _bundle_root() / "data" / "profiles"


def locale_dir() -> Path:
    """Absolute path to the bundled ``data/locale/`` directory.

    Holds one ``<lang>.yaml`` translation catalogue per non-English
    language (currently only ``de.yaml``; English is the source
    language and needs no file). Resolved like the other data files so
    the PyInstaller bundles find it via ``--add-data`` (see the build
    and release workflows) and pip installs via package data.
    """
    return _bundle_root() / "data" / "locale"


# Brand assets shipped in ``assets/``. Copied from the website repo's
# generated brand set (public/images/brand/, made from the master logo
# docs/images/logo.png in the docs repo) — re-copy from there when the
# logo changes instead of editing these files by hand:
#   emblem-128.png  logo at the top of the About dialog
#   emblem-64.png   window icon (larger size for task switchers / docks)
#   favicon-32.png  window icon (title bar size; shield-only crop that
#                   stays readable that small)
#   favicon.ico     16/32/48 icon for Windows title bars (iconbitmap)
# Kept as a tuple so the tests can check every listed file really ships.
BRAND_ASSETS: tuple[str, ...] = (
    "emblem-128.png",
    "emblem-64.png",
    "favicon-32.png",
    "favicon.ico",
)


def assets_dir() -> Path:
    """Absolute path to the bundled ``assets/`` directory (brand images)."""
    return _bundle_root() / "assets"


def asset_path(name: str) -> Path:
    """Absolute path to one bundled asset file, e.g. ``"emblem-128.png"``.

    Only builds the path — callers decide what a missing file means
    (the GUI treats it as "no logo" and carries on, see
    ``gui/branding.py``), so nothing here raises.
    """
    return assets_dir() / name
