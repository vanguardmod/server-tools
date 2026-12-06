# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Cvars VanguardMod release builds lack or ignore (config-builder 0.8).

The expectations come from the manual's reference.json (docs repo,
``tools/gen_reference.py`` release_status(), derived from the mod
source), copied into ``tests/data/release_status.json`` by
``tools/sync_release_status.py``. When the mod's build flags change,
re-run that script; these tests then list the cvars.yaml entries whose
``release:`` mark has to follow.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.core.cfg_generator import generate_cfg
from vanguard_config_builder.core.cvar_database import ReleaseNote
from vanguard_config_builder.core.issues import errors_only, warnings_only
from vanguard_config_builder.core.rules import check_release, release_note_text
from vanguard_config_builder.gui.tooltip import format_cvar_tooltip

SNAPSHOT = json.loads(
    (Path(__file__).parent / "data" / "release_status.json").read_text(encoding="utf-8"))


def _marked() -> dict[str, dict]:
    return {n: meta["release"] for n, meta in m.CVARS.items() if meta.get("release")}


# ---------------------------------------------------------------------------
# cvars.yaml == synced snapshot of reference.json
# ---------------------------------------------------------------------------
def test_every_offered_cvar_carries_the_snapshot_mark() -> None:
    missing = []
    for name, rel in SNAPSHOT["cvars"].items():
        if name in m.NOT_CONFIGURABLE:
            continue  # not offered at all, nothing to mark
        if name not in m.CVARS:
            continue  # the catalogue does not offer it either
        if m.CVARS[name].get("release") != rel:
            missing.append(f"{name}: want release {rel}, have {m.CVARS[name].get('release')}")
    assert missing == [], "cvars.yaml release marks out of sync:\n" + "\n".join(missing)


def test_no_mark_without_snapshot_entry() -> None:
    # A stale mark would hide a cvar that works fine in release builds.
    stale = sorted(set(_marked()) - set(SNAPSHOT["cvars"]))
    assert stale == []


def test_snapshot_matches_the_known_list() -> None:
    # Pinned so an accidental snapshot edit is visible in review; update
    # together with a re-sync. First pinned from docs#59 (mod v0.10.0);
    # mod v0.15.0 builds SQLite + Lua into the release builds, so Lua,
    # skill rating, prestige and XP save lost their marks. db_mode /
    # db_uri stay no_effect with a new reason: the mod uses its own DB
    # (vg_progressdb), never the engine's etl.db.
    by_status: dict[str, set[str]] = {}
    for name, rel in SNAPSHOT["cvars"].items():
        by_status.setdefault(rel["status"], set()).add(name)
    assert by_status == {
        "unavailable": {"g_allowBotSwap", "g_synchronousClients"},
        "no_effect": {"db_mode", "db_uri"},
        "partial": {"omnibot_path", "omnibot_flags", "omnibot_playing"},
    }
    assert all(SNAPSHOT["cvars"][n]["missing_on"] == ["linux-armv7"]
               for n in by_status["partial"])
    # The offered ones (others are read-only / internal, not_configurable).
    assert set(_marked()) == {
        "g_allowBotSwap", "db_mode", "db_uri", "omnibot_path", "omnibot_flags",
    }
    # g_luaModuleList left this list with mod v0.15.0: it is an admin
    # setting (file of Lua script names), now offered in the catalogue.
    for name in ("g_synchronousClients", "omnibot_playing"):
        assert name in m.NOT_CONFIGURABLE


def test_omnibot_enable_is_hint_only() -> None:
    # Available itself (engine side); only the bots are missing on armv7.
    meta = m.CVARS["omnibot_enable"]
    assert meta["release"] is None
    assert "linux-armv7" in meta["description"]


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
def test_partial_needs_platforms() -> None:
    with pytest.raises(ValueError):
        ReleaseNote(status="partial")
    with pytest.raises(ValueError):
        ReleaseNote(status="unavailable", missing_on=["linux-armv7"])
    assert ReleaseNote(status="no_effect").missing_on == []


# ---------------------------------------------------------------------------
# Texts, validator, generator, tooltip
# ---------------------------------------------------------------------------
def test_note_texts() -> None:
    assert release_note_text(None) is None
    # g_allowBotSwap: the one offered "unavailable" cvar left after mod
    # v0.15.0 (lua_modules served as the example before).
    assert release_note_text(m.CVARS["g_allowBotSwap"]["release"]) == \
        "Not available in VanguardMod release builds"
    assert release_note_text(m.CVARS["db_mode"]["release"]) == \
        "No effect in VanguardMod release builds"
    assert release_note_text(m.CVARS["omnibot_path"]["release"]) == \
        "Not available in the VanguardMod release build for linux-armv7"


def test_validator_warns_only_when_set() -> None:
    # Defaults (what the GUI holds for untouched fields) stay silent.
    defaults = {n: m.CVARS[n]["default"] for n in _marked()}
    assert check_release(defaults, m.CVARS) == []
    issues = m.validate({"g_allowBotSwap": 1, "db_uri": "x.db", "omnibot_flags": 64,
                         "lua_modules": "x.lua", "g_xpSaver": 1})
    warns = [str(i) for i in warnings_only(issues)]
    assert errors_only(issues) == []
    assert any(w.startswith("g_allowBotSwap is set, but VanguardMod release builds do not have it")
               for w in warns)
    assert any(w.startswith("db_uri is set, but it has no effect") for w in warns)
    # Since mod v0.15.0 Lua and XP save work in release builds: no
    # release warning for them any more.
    assert not any(w.startswith(("lua_modules", "g_xpSaver")) for w in warns)
    assert any("omnibot_flags" in w and "linux-armv7" in w for w in warns)


def test_generator_skips_defaults_even_when_writing_all() -> None:
    values = {"sv_hostname": "x", "g_allowBotSwap": 0, "db_mode": "2", "omnibot_path": "legacy/omni-bot"}
    cfg = generate_cfg(values, m.CVARS, "test", with_header=False, only_changed=False)
    assert "g_allowBotSwap" not in cfg
    assert "db_mode" not in cfg
    # partial: works on every other platform, written as usual.
    assert 'set omnibot_path "legacy/omni-bot"' in cfg


def test_generator_keeps_a_changed_value_with_a_note() -> None:
    cfg = generate_cfg({"g_allowBotSwap": 1, "db_uri": "x.db"}, m.CVARS, "test",
                       with_header=False)
    assert "// NOTE: g_allowBotSwap is not available in VanguardMod release builds\n" \
           'set g_allowBotSwap "1"' in cfg
    assert "// NOTE: db_uri has no effect in VanguardMod release builds\n" \
           'set db_uri "x.db"' in cfg


def test_tooltip_shows_note_and_reason() -> None:
    text = format_cvar_tooltip("db_mode", m.CVARS["db_mode"])
    assert "No effect in VanguardMod release builds" in text
    assert "Build detail: own database (vg_progressdb), engine etl.db unused" in text


def test_note_in_german() -> None:
    from vanguard_config_builder import i18n
    old = i18n.get_language()
    try:
        i18n.set_language("de")
        assert release_note_text(m.CVARS["g_allowBotSwap"]["release"]) == \
            "In VanguardMod-Release-Builds nicht verfügbar"
    finally:
        i18n.set_language(old)


def test_list_cvars_shows_the_mark(capsys: pytest.CaptureFixture[str]) -> None:
    from vanguard_config_builder import cli
    assert cli.main(["list-cvars", "--category", "progress"]) == cli.EXIT_SUCCESS
    out = capsys.readouterr().out
    assert any(ln.startswith("db_mode") and ln.endswith("[RELEASE:NO_EFFECT]")
               for ln in out.splitlines())
    # Unmarked since mod v0.15.0.
    assert not any(ln.startswith("g_xpSaver ") and "[RELEASE:" in ln for ln in out.splitlines())
    assert cli.main(["list-cvars", "--format", "json"]) == cli.EXIT_SUCCESS
    data = {e["name"]: e for e in json.loads(capsys.readouterr().out)}
    assert data["omnibot_path"]["release"]["missing_on"] == ["linux-armv7"]
    assert data["sv_fps"]["release"] is None
