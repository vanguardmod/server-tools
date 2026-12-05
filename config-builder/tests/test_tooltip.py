# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Unit tests for the GUI tooltip text builder (``gui.tooltip``).

Only the pure ``format_cvar_tooltip()`` is tested here: the ``Tooltip``
widget class needs a real display, and conftest.py stubs tkinter out
so the suite runs headless. The widget behaviour is checked manually
on the virtual display (see the PR description).
"""
from __future__ import annotations

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.gui.tooltip import format_cvar_tooltip


class TestFormatCvarTooltip:
    """Each cvar type renders the facts an admin needs to set it."""

    def test_int_shows_description_default_range(self) -> None:
        text = format_cvar_tooltip("sv_fps", m.CVARS["sv_fps"])
        assert text.splitlines()[0] == "sv_fps  (int)"
        # Full description, not truncated.
        assert m.CVARS["sv_fps"]["description"] in text
        assert "Default: 20" in text
        assert "Range:   20 .. 125" in text

    def test_float_uses_compact_number_format(self) -> None:
        text = format_cvar_tooltip(
            "vg_fun_falldmg_delta_10", m.CVARS["vg_fun_falldmg_delta_10"],
        )
        # 38.75 stays exact, 1000.0 drops the useless ".0".
        assert "Default: 38.75" in text
        assert "Range:   0 .. 1000" in text

    def test_since_version_is_shown_when_known(self) -> None:
        text = format_cvar_tooltip("vg_fun", m.CVARS["vg_fun"])
        assert "Since:   VanguardMod v0.7.0" in text

    def test_since_version_absent_for_engine_cvars(self) -> None:
        # Engine cvars have no since_version; no empty "Since:" line.
        text = format_cvar_tooltip("sv_fps", m.CVARS["sv_fps"])
        assert "Since:" not in text

    def test_requires_line_lists_every_prerequisite(self) -> None:
        text = format_cvar_tooltip(
            "vg_fun_doublejump_height", m.CVARS["vg_fun_doublejump_height"],
        )
        assert "Requires: vg_fun=1, vg_fun_doublejump=1 (ignored otherwise)" in text

    def test_no_requires_line_without_prerequisites(self) -> None:
        assert "Requires:" not in format_cvar_tooltip("sv_fps", m.CVARS["sv_fps"])

    def test_bool_spells_out_values(self) -> None:
        text = format_cvar_tooltip("g_antilag", m.CVARS["g_antilag"])
        assert "Values:  0 = off, 1 = on" in text
        assert "Default: 1" in text

    def test_enum_lists_labelled_options(self) -> None:
        text = format_cvar_tooltip(
            "vanguard_netcode_profile", m.CVARS["vanguard_netcode_profile"],
        )
        assert "Options:" in text
        assert "  cup = Cup (40fps tight)" in text
        assert "  custom = Custom" in text

    def test_enum_empty_option_value_is_shown_quoted(self) -> None:
        # vg_fun_weaponwar's "off" option is the empty string; the
        # tooltip spells it as "" instead of a bare "  = Off" line.
        text = format_cvar_tooltip("vg_fun_weaponwar", m.CVARS["vg_fun_weaponwar"])
        assert '  "" = Off' in text
        assert "  panzer = Panzerfaust / Bazooka" in text

    def test_enum_without_labels_falls_back_to_value_list(self) -> None:
        # Hand-built legacy tables (tests, scripts) have no "options".
        meta = {"type": "enum", "default": "a", "range": ["a", "b"],
                "description": "d"}
        assert "Options: a, b" in format_cvar_tooltip("x", meta)

    def test_secret_default_is_never_shown(self) -> None:
        meta = dict(m.CVARS["rconpassword"], default="hunter2")
        text = format_cvar_tooltip("rconpassword", meta)
        assert "hunter2" not in text
        assert "secret" in text

    def test_empty_string_default_is_marked(self) -> None:
        text = format_cvar_tooltip("g_motd", m.CVARS["g_motd"])
        assert "Default: (empty)" in text

    def test_unbounded_int(self) -> None:
        meta = {"type": "int", "default": 5, "range": None, "description": "d"}
        assert "Range:   unbounded" in format_cvar_tooltip("x", meta)

    @pytest.mark.parametrize("name", list(m.CVARS))
    def test_every_bundled_cvar_renders(self, name: str) -> None:
        # Guards against a future cvars.yaml entry that the formatter
        # can't handle (it would otherwise only crash when the GUI opens).
        text = format_cvar_tooltip(name, m.CVARS[name])
        assert text.startswith(name)
        assert "Default:" in text


class TestLegacyDictTooltipKeys:
    """``as_legacy_dict`` carries the extra keys the tooltip reads."""

    def test_keys_present_on_every_cvar(self) -> None:
        for name, meta in m.CVARS.items():
            for key in ("since_version", "deprecated", "options"):
                assert key in meta, f"{name} missing {key}"

    def test_enum_options_carry_labels(self) -> None:
        opts = m.CVARS["vanguard_netcode_profile"]["options"]
        assert {"value": "cup", "label": "Cup (40fps tight)"} in opts

    def test_non_enum_options_is_none(self) -> None:
        assert m.CVARS["sv_fps"]["options"] is None
