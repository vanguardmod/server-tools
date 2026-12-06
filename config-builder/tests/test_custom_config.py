# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""g_customConfig / defaultpublic.config (0.10.1).

The official servers lost the cup preset's class limits, g_doWarmup and
team balance after the first map change: ETLegacy loads
configs/<g_customConfig>.config (default "defaultpublic") at every map
start and its values replace server.cfg's. These tests pin the fix:
every preset writes g_customConfig "", the presets state the values
they used to get from that file, and the validator warns when a cfg
still lets defaultpublic override its values.
"""

from __future__ import annotations

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.core.rules import (
    DEFAULTPUBLIC_VALUES,
    check_custom_config,
)

# PROFILES is keyed by the display name; the tests think in file stems.
NAMES = {"cup": "Cup / Tournament", "public": "Public Server", "scrim": "Practice / Scrim"}


def _warns(values: dict) -> list[str]:
    return [str(i) for i in check_custom_config(values, m.CVARS)]


def test_table_only_has_catalogue_cvars() -> None:
    assert all(name in m.CVARS for name, _v in DEFAULTPUBLIC_VALUES)


@pytest.mark.parametrize("profile", ["cup", "public", "scrim"])
def test_presets_load_no_custom_config_and_validate_clean(profile: str) -> None:
    values = m.PROFILES[NAMES[profile]]
    assert values["g_customConfig"] == ""
    assert _warns(values) == []
    # No warning of any kind for the bundled presets.
    assert m.validate(values) == []


def test_cup_states_what_it_relies_on() -> None:
    cup = m.PROFILES[NAMES["cup"]]
    assert cup["sv_wh_active"] == 1      # WolfGuard integrity check
    assert cup["g_pronedelay"] == 1      # used to come from defaultpublic
    assert cup["team_maxplayers"] == 6
    assert cup["g_doWarmup"] == 1 and cup["team_maxSoldiers"] == 1


def test_public_keeps_the_values_defaultpublic_gave_it() -> None:
    pub = m.PROFILES[NAMES["public"]]
    assert pub["g_teamForceBalance"] == 1
    assert pub["match_timeoutcount"] == 0
    assert pub["g_friendlyFire"] == 0


def test_missing_line_means_engine_default_defaultpublic() -> None:
    issues = _warns({"g_doWarmup": 1, "team_maxSoldiers": 1, "sv_hostname": "x"})
    assert len(issues) == 1
    assert "overrides g_doWarmup, team_maxSoldiers from this cfg" in issues[0]
    assert check_custom_config({"g_doWarmup": 1}, m.CVARS)[0].severity == "warning"


def test_case_insensitive_name_and_other_configs() -> None:
    assert _warns({"g_customConfig": "DefaultPublic", "g_doWarmup": 1})
    # Contents of other configs are unknown: no guess.
    assert _warns({"g_customConfig": "legacy6", "g_doWarmup": 1}) == []
    assert _warns({"g_customConfig": "", "g_doWarmup": 1}) == []


def test_defaults_and_same_values_are_not_reported() -> None:
    # g_warmup 60 = catalogue default (skipped, the GUI validates every
    # field); team_maxLandmines 10 = what the file sets anyway.
    assert _warns({"g_warmup": 60, "team_maxLandmines": 10, "sv_fps": "20"}) == []


def test_cup_without_wh_active_rule() -> None:
    values = dict(m.PROFILES[NAMES["cup"]], sv_wh_active=0)
    texts = [str(i) for i in m.validate(values)]
    assert any("sv_wh_active 0" in t and "integrity weak" in t for t in texts)


def test_german_message() -> None:
    from vanguard_config_builder import i18n
    i18n.set_language("de")
    assert "bei jedem Mapstart" in _warns({"g_doWarmup": 1})[0]
