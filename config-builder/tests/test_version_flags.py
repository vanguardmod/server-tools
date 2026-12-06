# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for surfacing ``since_version`` / ``deprecated`` (Phase 3).

The GUI badges themselves need a display (checked manually); what is
covered here is everything headless: the tooltip text, the validator
warning for deprecated cvars in use, and the ``list-cvars`` output.
"""
from __future__ import annotations

import json

import pytest

import vanguard_config_builder as m
from vanguard_config_builder import cli
from vanguard_config_builder.core.rules import check_deprecated
from vanguard_config_builder.core.validator import validate
from vanguard_config_builder.gui.tooltip import format_cvar_tooltip

# One deprecated and one current cvar, legacy-dict shaped.
_CVARS = {
    "old": {"type": "int", "default": 0, "range": (0, 10), "deprecated": True,
            "description": "legacy knob", "inactive_value": None},
    "new": {"type": "int", "default": 0, "range": (0, 10), "deprecated": False,
            "description": "current knob"},
}


class TestDeprecatedValidation:
    def test_deprecated_cvar_in_use_warns(self) -> None:
        assert check_deprecated({"old": 3}, _CVARS) == [
            "old is deprecated and may be removed in a future VanguardMod release",
        ]

    def test_deprecated_cvar_at_default_is_silent(self) -> None:
        # The GUI always holds every cvar; untouched defaults must not warn.
        assert check_deprecated({"old": 0}, _CVARS) == []

    def test_current_cvar_never_warns(self) -> None:
        assert check_deprecated({"new": 3}, _CVARS) == []

    def test_validator_includes_deprecation_warning(self) -> None:
        issues = validate({"old": 3}, _CVARS, [])
        assert any("deprecated" in i for i in issues)

    def test_only_known_cvars_are_deprecated(self) -> None:
        # Pin the current state; extend deliberately when a cvar is retired
        # (the bundled profiles must then stop using it).
        # vg_fun_tripmines_classes: the trip mine is engineer-only since
        # the mod release after v0.15.0 and the mod ignores the mask.
        assert sorted(n for n, meta in m.CVARS.items() if meta["deprecated"]) == [
            "vg_fun_tripmines_classes",
        ]

    def test_bundled_profiles_do_not_use_deprecated_cvars(self) -> None:
        # A shipped preset that sets a retired cvar would greet every user
        # with a deprecation warning on the first validation.
        from pathlib import Path

        data = Path(m.__file__).parent / "data"
        deprecated = {n for n, meta in m.CVARS.items() if meta["deprecated"]}
        for f in data.rglob("*"):
            # cvars.yaml defines the cvar, locale/ only translates its text.
            if f.suffix in (".yaml", ".yml", ".json", ".cfg") and f.name != "cvars.yaml" and "locale" not in f.parts:
                text = f.read_text(encoding="utf-8", errors="replace")
                for name in deprecated:
                    assert name not in text, f"{f.name} uses deprecated {name}"


class TestDeprecatedTooltip:
    def test_tooltip_flags_deprecation_under_description(self) -> None:
        lines = format_cvar_tooltip("old", _CVARS["old"]).splitlines()
        assert lines[1] == "legacy knob"
        assert lines[2].startswith("DEPRECATED")

    def test_current_cvar_tooltip_has_no_flag(self) -> None:
        assert "DEPRECATED" not in format_cvar_tooltip("new", _CVARS["new"])


class TestListCvarsMetadata:
    def test_text_shows_since_version(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["list-cvars", "--category", "fun"]) == cli.EXIT_SUCCESS
        out = capsys.readouterr().out
        line = next(ln for ln in out.splitlines() if ln.startswith("vg_fun "))
        assert line.endswith("since=v0.7.0")

    def test_text_without_since_has_no_marker(
        self, capsys: pytest.CaptureFixture[str],
    ) -> None:
        # A cvar without since_version gets no marker on its line. Checked
        # per line: since mod v0.10.0 no category is free of since_version
        # any more (identity has vg_link_enable since=v0.10.0).
        cli.main(["list-cvars", "--category", "identity"])
        out = capsys.readouterr().out
        lines = [line for line in out.splitlines() if "sv_hostname" in line]
        assert lines and all("since=" not in line for line in lines)
        assert any("vg_link_enable" in line and "since=v0.10.0" in line for line in out.splitlines())

    def test_text_marks_deprecated(
        self, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # No bundled cvar is deprecated, so flip one on the loaded model.
        from vanguard_config_builder.core import cvar_database

        real_load = cvar_database.load_cvar_database

        def load_with_deprecated(path):
            db = real_load(path)
            db["sv_fps"].deprecated = True
            return db

        monkeypatch.setattr(cli, "load_cvar_database", load_with_deprecated)
        cli.main(["list-cvars", "--category", "network"])
        line = next(ln for ln in capsys.readouterr().out.splitlines()
                    if ln.startswith("sv_fps"))
        assert line.endswith("[DEPRECATED]")

    def test_json_carries_version_and_requires(
        self, capsys: pytest.CaptureFixture[str],
    ) -> None:
        cli.main(["list-cvars", "--format", "json"])
        data = {e["name"]: e for e in json.loads(capsys.readouterr().out)}
        assert data["vg_fun_doublejump_height"]["since_version"] == "v0.7.2"
        assert data["vg_fun_doublejump_height"]["deprecated"] is False
        assert data["vg_fun_doublejump_height"]["requires"] == [
            {"cvar": "vg_fun", "value": 1},
            {"cvar": "vg_fun_doublejump", "value": 1},
        ]
        assert data["sv_fps"]["since_version"] is None
        assert data["sv_fps"]["requires"] == []
