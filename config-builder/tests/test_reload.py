# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for ``vanguard_config_builder.reload_data`` (live reload, Phase 3).

The GUI's "Reload cvars & profiles" action is a thin wrapper around
this function (plus widget rebuilding, checked manually on a display).
What matters headless: the public tables change *in place*, a broken
YAML leaves them untouched, and the validator's rule cache is dropped.
"""
from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.core.cvar_database import (
    CvarDatabaseError,
    default_database_path,
)
from vanguard_config_builder.core.profiles import ProfileError, default_profiles_path
from vanguard_config_builder.core.validator import validate


@pytest.fixture
def data_copy(tmp_path: Path) -> Iterator[tuple[Path, Path]]:
    """Copy the bundled YAMLs to *tmp_path*; restore bundled data after.

    The package tables are process-global, so every test that reloads
    from a modified copy must put the bundled state back, or later
    tests would run against the edited data.
    """
    db = tmp_path / "cvars.yaml"
    shutil.copy(default_database_path(), db)
    profiles = tmp_path / "profiles"
    shutil.copytree(default_profiles_path(), profiles)
    yield db, profiles
    m.reload_data()


def _edit(path: Path, old: str, new: str) -> None:
    """Replace *old* with *new* in *path* (must occur)."""
    text = path.read_text(encoding="utf-8")
    assert old in text, f"fixture text not found: {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


class TestReloadData:
    def test_tables_are_updated_in_place(self, data_copy) -> None:
        db, profiles = data_copy
        ids_before = (id(m.CVARS), id(m.RULES), id(m.CATEGORIES), id(m.PROFILES))
        _edit(db, 'description: "Server tick rate.', 'description: "RELOADED tick rate.')
        m.reload_data(db, profiles)
        assert m.CVARS["sv_fps"]["description"].startswith("RELOADED")
        # Same objects: references taken via ``from ... import CVARS``
        # (the GUI does that) see the new content.
        assert ids_before == (id(m.CVARS), id(m.RULES), id(m.CATEGORIES), id(m.PROFILES))

    def test_new_profile_appears(self, data_copy) -> None:
        db, profiles = data_copy
        (profiles / "lan.yaml").write_text(
            'profile_name: "LAN Party"\nextends: _base\noverrides:\n  sv_maxclients: 20\n',
            encoding="utf-8",
        )
        m.reload_data(db, profiles)
        assert m.PROFILES["LAN Party"]["sv_maxclients"] == 20

    def test_broken_cvars_yaml_keeps_old_data(self, data_copy) -> None:
        db, profiles = data_copy
        snapshot = dict(m.CVARS)
        db.write_text("schema_version: 1\ncategories: [oops\n", encoding="utf-8")
        with pytest.raises(CvarDatabaseError):
            m.reload_data(db, profiles)
        assert m.CVARS == snapshot

    def test_broken_profile_keeps_old_data(self, data_copy) -> None:
        db, profiles = data_copy
        snapshot = dict(m.PROFILES)
        _edit(profiles / "cup.yaml", "sv_fps: 40", "sv_fps_typo: 40")
        with pytest.raises(ProfileError):
            m.reload_data(db, profiles)
        assert m.PROFILES == snapshot

    def test_rules_reload_and_validator_cache_is_cleared(self, data_copy) -> None:
        db, profiles = data_copy
        # Prime the validator's bundled-rules cache.
        assert validate({"sv_fps": 40, "g_antilag": 0}, m.CVARS) != []
        _edit(db, "id: high-fps-without-antilag", "id: renamed-rule")
        m.reload_data(db, profiles)
        assert m.RULES[0]["id"] == "renamed-rule"
        # Wrapper uses RULES -> still warns, now from the reloaded file.
        assert m.validate({"sv_fps": 40, "g_antilag": 0}) != []

    def test_default_reload_restores_bundled_state(self, data_copy) -> None:
        db, profiles = data_copy
        _edit(db, 'description: "Server tick rate.', 'description: "X.')
        m.reload_data(db, profiles)
        m.reload_data()
        assert m.CVARS["sv_fps"]["description"].startswith("Server tick rate.")
