#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Render an official-servers profile with the config builder's own CLI.

Usage::

    python tools/render_profile.py official-cup -o profile.cfg [generate args]

Why this wrapper exists: the official profiles (``profiles/*.yaml``) are
written in the config builder's profile format and extend its bundled
presets (``official-cup`` extends ``cup``, ``official-fun`` extends
``public``, ``official-insanity`` extends ``official-fun``). They are NOT
bundled into the config builder itself, on purpose: every bundled profile
becomes a quick-profile button in both GUIs and a line in
``list-profiles`` for every admin, and the project's own server presets
(hostnames, slot counts) do not belong there. The CLI however only loads
profiles from its bundled directory, so this script

1. copies the bundled profile YAMLs and ours into one temporary directory,
2. points the CLI's ``default_profiles_path`` at it, and
3. runs the normal ``generate`` command (same validation, same
   ``--warnings-as-errors`` behaviour, byte-identical output format).

Only the CLI's lookup of the profile directory is replaced; resolving,
validating and rendering are the config builder's unchanged code paths.
Needs the config builder installed (``pip install -e config-builder``).
If a future config builder gets a ``--profile-file`` option, this script
can be replaced by a plain CLI call.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OFFICIAL_PROFILES = HERE.parent / "profiles"


def main(argv: list[str]) -> int:
    """Render ``argv[0]`` (a profile stem) via ``generate``; returns the exit code."""
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        from vanguard_config_builder import cli
        from vanguard_config_builder.core.profiles import default_profiles_path
    except ImportError:
        print("render_profile: the config builder is not installed "
              "(pip install -e config-builder)", file=sys.stderr)
        return 3

    profile, rest = argv[0], argv[1:]
    with tempfile.TemporaryDirectory(prefix="vg-official-profiles-") as tmp:
        merged = Path(tmp)
        # Bundled first, then ours: a name clash would make ours win, but
        # the official-* stems never collide with the bundled ones.
        for src in (default_profiles_path(), OFFICIAL_PROFILES):
            for yml in sorted(src.glob("*.yaml")):
                shutil.copy2(yml, merged / yml.name)
        # cli imported the function by name, so patch it in cli's namespace.
        cli.default_profiles_path = lambda: merged  # type: ignore[assignment]
        return cli.main(["generate", "--profile", profile, *rest])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
