#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Refresh tests/data/release_status.json from the manual's reference.json.

Which ETLegacy cvars VanguardMod *release builds* lack or ignore is not
decided here: the docs repo's ``tools/gen_reference.py`` derives it from
the mod source (``#ifdef`` guards around the cvars in g_cvars.c, the
CMake flags of every release workflow leg, stub files) and writes it as
the ``release`` object of every ``etl_cvars`` entry in reference.json
(``make reference`` in the docs repo; also attached to docs releases).

This script copies the interesting part of that file — every cvar whose
status is not ``yes`` — into a small, committed snapshot. The test
``tests/test_release_status.py`` then requires the ``release:`` marks in
``data/cvars.yaml`` to match the snapshot exactly, so a new mod release
that changes the build flags shows up as a failing test with the list of
entries to edit, instead of the builder silently offering dead cvars.

Why a snapshot and not reading reference.json at run time: the builder
is a standalone binary without network access to the docs build, and
the tests must run offline in CI. Why not rewrite cvars.yaml directly:
it is a hand-commented file; a YAML round trip would lose the comments.

Usage (from config-builder/):
    python tools/sync_release_status.py PATH/TO/reference.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parent / "tests" / "data" / "release_status.json"


def extract(reference: dict) -> dict:
    """The snapshot content: mod ref plus every not-fully-available cvar."""
    cvars = {}
    for entry in reference.get("etl_cvars", []):
        rel = entry.get("release") or {}
        status = rel.get("status", "yes")
        if status == "yes":
            continue
        cvars[entry["name"]] = {
            "status": status,
            "missing_on": list(rel.get("missing_on") or []),
            "reason": rel.get("reason", ""),
        }
    return {
        # Provenance, so a reviewer sees which mod release the marks
        # describe (reference.json is generated for one mod ref).
        "mod_ref": reference.get("mod_ref"),
        "commit": reference.get("commit"),
        "cvars": dict(sorted(cvars.items(), key=lambda kv: kv[0].lower())),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("reference", type=Path, help="reference.json from the docs build")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    data = json.loads(args.reference.read_text(encoding="utf-8"))
    if "etl_cvars" not in data:
        print(f"{args.reference}: no etl_cvars (docs build too old?)", file=sys.stderr)
        return 1
    snap = extract(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
    print(f"{args.out}: {len(snap['cvars'])} cvars from mod {snap['mod_ref']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
