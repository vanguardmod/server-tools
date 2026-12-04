# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for ``vanguard_cup_cvarrules`` (VanguardMod v0.8.1).

Pins the contract with the mod (bool, default 1, network category next
to ``vanguard_netcode_profile``, since v0.8.1, written with ``set``),
the profile values (explicit 1 wherever the netcode profile is cup,
untouched in public) and the ``cup-without-cvarrules`` warning.
"""
from __future__ import annotations

import vanguard_config_builder as m
from vanguard_config_builder.core.profiles import (
    default_profiles_path,
    load_profile_set,
)
from vanguard_config_builder.core.validator import validate

_RULE_MSG = (
    "vanguard_netcode_profile cup with vanguard_cup_cvarrules 0: the shipped "
    "client cvar rules are off; make sure your own sv_cvar rules are loaded"
)


class TestCupCvarrulesCvar:
    def test_metadata(self) -> None:
        meta = m.CVARS["vanguard_cup_cvarrules"]
        assert meta["type"] == "bool"
        assert meta["default"] == 1
        # Same category as the preset it modifies.
        assert meta["category"] == m.CVARS["vanguard_netcode_profile"]["category"]
        assert meta["since_version"] == "v0.8.1"
        assert meta["archive"] is False
        assert "only has effect with vanguard_netcode_profile cup" in (
            meta["description"].lower()
        )

    def test_generated_with_set(self) -> None:
        text = m.generate_cfg({"vanguard_cup_cvarrules": 0})
        assert 'set vanguard_cup_cvarrules "0"' in text
        assert "seta vanguard_cup_cvarrules" not in text


class TestCupCvarrulesProfiles:
    def test_cup_profiles_pin_it_on(self) -> None:
        ps = load_profile_set(default_profiles_path())
        # Every bundled profile running the cup netcode sets it to 1.
        for name in ("cup", "scrim"):
            values = ps.resolve(name).values
            assert values["vanguard_netcode_profile"] == "cup"
            assert values["vanguard_cup_cvarrules"] == 1

    def test_public_leaves_it_unset(self) -> None:
        # Without the cup netcode profile the switch has no effect, so
        # the public cfg does not mention it.
        ps = load_profile_set(default_profiles_path())
        assert "vanguard_cup_cvarrules" not in ps.resolve("public").values

    def test_bundled_profiles_validate_clean(self) -> None:
        ps = load_profile_set(default_profiles_path())
        for name in ("cup", "scrim", "public"):
            assert validate(ps.resolve(name).values, m.CVARS) == [], name


class TestCupWithoutCvarrulesRule:
    def test_warns_on_cup_with_rules_off(self) -> None:
        issues = validate(
            {"vanguard_netcode_profile": "cup", "vanguard_cup_cvarrules": 0},
            m.CVARS,
        )
        assert issues == [_RULE_MSG]
        assert issues[0].severity == "warning"

    def test_silent_when_rules_on(self) -> None:
        assert validate(
            {"vanguard_netcode_profile": "cup", "vanguard_cup_cvarrules": 1},
            m.CVARS,
        ) == []

    def test_silent_on_public_profile(self) -> None:
        # 0 without the cup profile changes nothing in the mod.
        assert validate(
            {"vanguard_netcode_profile": "public", "vanguard_cup_cvarrules": 0},
            m.CVARS,
        ) == []

    def test_silent_when_switch_absent(self) -> None:
        # Mod default is 1, so a cfg that omits it is fine.
        assert validate({"vanguard_netcode_profile": "cup"}, m.CVARS) == []
