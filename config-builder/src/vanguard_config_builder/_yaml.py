# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Fast, safe YAML loading shared by every data file reader.

0.6.1 performance fix: ``yaml.safe_load`` always uses PyYAML's
pure-Python parser. Parsing the bundled ``cvars.yaml`` (325 cvars), the
profiles and the German catalogue with it took most of the tool's
start-up (~0.2 s of ~0.3 s import time on a fast Linux box, several
times that on an older Windows PC running the PyInstaller build).

PyYAML ships a C-accelerated loader (``CSafeLoader``, backed by
libyaml) in its regular wheels for Windows, macOS and Linux, so this
is no new dependency. It accepts the same documents and builds the
same Python objects as ``SafeLoader``; only the wording of syntax-error
messages differs slightly, and both raise ``yaml.YAMLError``. When the
C extension is missing (a source build of PyYAML without libyaml) we
fall back to the pure-Python loader, so behaviour never depends on it.

Kept in its own module without package imports, because both
``i18n`` and ``core`` need it and ``core`` already imports ``i18n``.
"""

from __future__ import annotations

from typing import Any

import yaml

# ``CSafeLoader`` only exists when PyYAML was built with libyaml.
SAFE_LOADER: type = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def safe_load(text: str) -> Any:
    """Drop-in replacement for ``yaml.safe_load`` using the C loader.

    Raises:
        yaml.YAMLError: on malformed YAML, exactly like ``safe_load``.
    """
    return yaml.load(text, Loader=SAFE_LOADER)  # noqa: S506 — safe loader
