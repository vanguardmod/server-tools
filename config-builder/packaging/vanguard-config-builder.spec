# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""PyInstaller build recipe for the release binaries (0.6.1).

Replaces the long ``pyinstaller --onefile --add-data ...`` command line
the build workflow used up to 0.6.0. A spec file is needed because the
start-up fix below filters the collected data files, which the CLI
cannot do.

Usage (from ``config-builder/``)::

    pyinstaller --noconfirm packaging/vanguard-config-builder.spec
    VGM_BUNDLE=onedir pyinstaller --noconfirm packaging/vanguard-config-builder.spec

Output: ``dist/vanguard-config-builder[.exe]`` (one file, the default)
or ``dist/vanguard-config-builder/`` (a folder; ``VGM_BUNDLE=onedir``).

Why it matters (owner report: the Windows build is slow to *start*):
a one-file binary unpacks its whole bundle into a fresh temp folder on
every start, and on Windows the virus scanner inspects every one of
those files. The 0.6.0 Windows exe unpacked 1016 files (39 MB) per
start; 736 of them were Tcl time-zone and clock-translation files the
tool never uses. This recipe

* drops ``tcl/tzdata`` (609 files) and ``tcl/msgs`` (127 files): only
  Tcl's ``clock`` command reads them, and the tool never formats dates
  in Tcl. Tk's own dialog translations (``tk/msgs``, used by the Linux
  file dialog in German) and the encodings stay;
* excludes native stdlib parts the frozen app never uses (OpenSSL via
  ``ssl`` / ``_hashlib`` — ``hashlib`` falls back to its built-in
  implementations — and SQLite; on Windows this removes the 5 MB
  ``libcrypto`` DLL) plus test / doc / build tooling (see EXCLUDES);
* turns UPX off: UPX-packed DLLs must be decompressed in memory on
  every start and are a frequent virus-scanner false positive.

The one-folder build (``VGM_BUNDLE=onedir``) is shipped in addition for
Windows x64 as a zip: nothing is unpacked at start, so it starts
fastest.
"""

import os
from pathlib import Path

# SPECPATH = directory of this file (set by PyInstaller).
ROOT = Path(SPECPATH).parent  # noqa: F821 — injected by PyInstaller
PKG = ROOT / "src" / "vanguard_config_builder"
ONEDIR = os.environ.get("VGM_BUNDLE", "onefile").lower() == "onedir"
NAME = "vanguard-config-builder"

# Bundled data, same layout as the source tree so _resources.py finds it
# below sys._MEIPASS: cvar database, profiles, German catalogue, brand
# assets (window icon, About logo).
DATAS = [
    (str(PKG / "data" / "cvars.yaml"), "vanguard_config_builder/data"),
    (str(PKG / "data" / "profiles"), "vanguard_config_builder/data/profiles"),
    (str(PKG / "data" / "locale"), "vanguard_config_builder/data/locale"),
    (str(PKG / "assets"), "vanguard_config_builder/assets"),
]

# Never imported by the tool (see the docstring); excluding them keeps
# their files out of the bundle.
EXCLUDES = [
    # Native libraries the tool never needs: OpenSSL (``ssl``; and
    # ``_hashlib``, without which ``hashlib`` uses its built-in
    # implementations) and SQLite. On Windows this drops the 5 MB
    # libcrypto and the libssl DLLs from every start's unpack.
    "_hashlib", "_ssl", "ssl", "sqlite3", "_sqlite3",
    # Test / doc / REPL tooling.
    "unittest", "pydoc", "pydoc_data", "doctest", "lib2to3", "idlelib",
    "tkinter.test", "test", "_pyrepl",
    # Build-time only; pulled in through pydantic's mypy plugin.
    "setuptools", "pkg_resources", "pydantic.mypy",
    # NOT excluded on purpose: pure-Python stdlib packages such as
    # ``urllib`` or ``http``. They cost no unpacked files (they live in
    # the compressed PYZ archive) and the stdlib imports them in places
    # that differ between Python versions — Python 3.12's ``pathlib``
    # imports ``urllib.parse``, 3.13's does not; excluding ``urllib``
    # broke the 3.12 release build's start.
]

# Data directories (paths inside the bundle) that are left out.
DROP_DATA_PREFIXES = (
    "_tcl_data/tzdata/", "_tcl_data/msgs/",
    # Older PyInstaller layouts name them tcl/ and tk/.
    "tcl/tzdata/", "tcl/msgs/",
)


def _keep(entry) -> bool:
    dest = entry[0].replace("\\", "/")
    # assets/ also holds embed.go, the go:embed hook of the Go port
    # (go:embed cannot reach files outside its package directory); it
    # is source code, not a runtime asset, so it stays out of the bundle.
    if dest.endswith(".go"):
        return False
    return not dest.startswith(DROP_DATA_PREFIXES)


a = Analysis(  # noqa: F821
    [str(ROOT / "entrypoint.py")],
    pathex=[str(ROOT / "src")],
    datas=DATAS,
    excludes=EXCLUDES,
    noarchive=False,
)
a.datas = [d for d in a.datas if _keep(d)]
pyz = PYZ(a.pure)  # noqa: F821

if ONEDIR:
    exe = EXE(  # noqa: F821
        pyz, a.scripts, [],
        exclude_binaries=True,
        name=NAME,
        console=False,  # GUI program (was --windowed)
        upx=False,
    )
    coll = COLLECT(  # noqa: F821
        exe, a.binaries, a.datas,
        upx=False,
        name=NAME,
    )
else:
    exe = EXE(  # noqa: F821
        pyz, a.scripts, a.binaries, a.datas, [],
        name=NAME,
        console=False,  # GUI program (was --windowed)
        upx=False,
        runtime_tmpdir=None,
    )
