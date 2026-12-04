# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for the WolfGuard phase-1 cvars (VanguardMod v0.8.0).

Pins the contract agreed with the mod: names, types, defaults, options,
not archived, since_version, no ``requires`` — and that the read-only
status key ``wg_integrity`` stays out of the builder.
"""
from __future__ import annotations

import vanguard_config_builder as m
from vanguard_config_builder.core.validator import validate


class TestWolfGuardCvars:
    def test_category_exists(self) -> None:
        assert ("wolfguard", "WolfGuard") in m.CATEGORIES

    def test_telemetry_is_enum_off_by_default(self) -> None:
        meta = m.CVARS["wg_telemetry"]
        assert meta["type"] == "enum"
        assert meta["default"] == "0"
        assert meta["range"] == ["0", "1", "2"]
        assert meta["category"] == "wolfguard"

    def test_checks_is_bool_on_by_default(self) -> None:
        meta = m.CVARS["wg_checks"]
        assert meta["type"] == "bool"
        assert meta["default"] == 1

    def test_shared_metadata(self) -> None:
        for name in ("wg_telemetry", "wg_checks"):
            meta = m.CVARS[name]
            # Not CVAR_ARCHIVE in the mod -> emitted with ``set``.
            assert meta["archive"] is False
            assert meta["since_version"] == "v0.8.0"
            assert meta["requires"] == []

    def test_integrity_status_key_not_offered(self) -> None:
        # Read-only (CVAR_ROM) status set by the game, not a config option.
        assert "wg_integrity" not in m.CVARS

    def test_defaults_validate_clean(self) -> None:
        assert validate({"wg_telemetry": "0", "wg_checks": 1}, m.CVARS) == []

    def test_invalid_telemetry_level_is_error(self) -> None:
        issues = validate({"wg_telemetry": "3"}, m.CVARS)
        assert len(issues) == 1 and issues[0].severity == "error"

    def test_generated_with_set(self) -> None:
        text = m.generate_cfg({"wg_telemetry": "1", "wg_checks": 0})
        assert 'set wg_telemetry "1"' in text
        assert 'set wg_checks "0"' in text

    def test_round_trip_through_parser(self) -> None:
        values = m.parse_cfg('set wg_telemetry "2"\nset wg_checks "1"\n')
        assert values == {"wg_telemetry": "2", "wg_checks": 1}
        assert validate(values, m.CVARS) == []
