# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for the per-cvar ``requires`` field (Phase 3).

Three layers:

1. Loader contract — which ``requires`` / ``inactive_value`` entries
   ``load_cvar_database`` accepts and which it rejects.
2. ``core.rules`` evaluation helpers on hand-built tables.
3. The bundled database: g_warmup and every vg_fun_* sub-cvar declare
   their prerequisites, and the validator reports them correctly.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.core.cvar_database import (
    CvarDatabaseError,
    default_database_path,
    load_cvar_database,
)
from vanguard_config_builder.core.rules import (
    check_requirements,
    format_requirement,
    is_active,
    normalize,
    requirement_met,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
# Two-cvar database: ``sub`` (int) hangs off the ``master`` switch (bool)
# and an enum ``mode``. ``{REQ}`` / ``{EXTRA}`` are filled per test.
_TEMPLATE = """\
schema_version: 1
categories:
  - {{ id: c, label: "C", order: 1 }}
cvars:
  master:
    type: bool
    default: 0
    category: c
    description: "switch"
  mode:
    type: enum
    default: a
    options:
      - {{ value: a, label: "A" }}
      - {{ value: b, label: "B" }}
    category: c
    description: "mode"
  sub:
    type: int
    default: 5
    range: [0, 10]
    category: c
    description: "sub"
{req}
"""


def _load(tmp_path: Path, req_block: str):
    """Write the template with *req_block* under ``sub`` and load it."""
    text = _TEMPLATE.format(req=textwrap.indent(textwrap.dedent(req_block), "    "))
    path = tmp_path / "cvars.yaml"
    path.write_text(text, encoding="utf-8")
    return load_cvar_database(path)


# ---------------------------------------------------------------------------
# 1. Loader contract
# ---------------------------------------------------------------------------
class TestRequiresSchema:
    def test_valid_requirement_loads(self, tmp_path: Path) -> None:
        db = _load(tmp_path, """
            requires:
              - { cvar: master, value: 1 }
              - { cvar: mode, value: b, message: "{cvar} needs {required_cvar}" }
            inactive_value: 0
        """)
        reqs = db["sub"].requires
        assert [(r.cvar, r.value) for r in reqs] == [("master", 1), ("mode", "b")]
        assert db["sub"].inactive_value == 0

    def test_requires_defaults_to_empty(self, tmp_path: Path) -> None:
        db = _load(tmp_path, "")
        assert db["sub"].requires == []
        assert db["sub"].inactive_value is None

    @pytest.mark.parametrize(("block", "match"), [
        ("requires: [{ cvar: nope, value: 1 }]", "unknown cvar 'nope'"),
        ("requires: [{ cvar: sub, value: 1 }]", "requires itself"),
        ("requires: [{ cvar: master, value: 2 }]", "bool value must be 0 or 1"),
        ("requires: [{ cvar: master, value: true }]", "bool value must be 0 or 1"),
        ("requires: [{ cvar: mode, value: c }]", "not in options"),
        ("requires: [{ cvar: master, value: 1, message: '{oops}' }]",
         "bad message template"),
        ("requires: [{ cvar: master, value: 1, extra: x }]", "schema validation"),
        ("inactive_value: 99", "inactive_value value 99 outside range"),
        ("inactive_value: '5'", "inactive_value int value expected"),
    ])
    def test_rejections(self, tmp_path: Path, block: str, match: str) -> None:
        with pytest.raises(CvarDatabaseError, match=match):
            _load(tmp_path, block)

    def test_requirement_value_range_checked(self, tmp_path: Path) -> None:
        # ``master`` -> ``sub`` with sub out of its [0..10] range.
        text = _TEMPLATE.format(req="").replace(
            '    description: "switch"\n',
            '    description: "switch"\n    requires: [{ cvar: sub, value: 42 }]\n',
        )
        path = tmp_path / "cvars.yaml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(CvarDatabaseError, match="outside range"):
            load_cvar_database(path)

    def test_cycle_rejected(self, tmp_path: Path) -> None:
        text = _TEMPLATE.format(
            req="    requires: [{ cvar: master, value: 1 }]",
        ).replace(
            '    description: "switch"\n',
            '    description: "switch"\n    requires: [{ cvar: sub, value: 1 }]\n',
        )
        path = tmp_path / "cvars.yaml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(CvarDatabaseError, match="circular requires chain"):
            load_cvar_database(path)


# ---------------------------------------------------------------------------
# 2. Evaluation helpers
# ---------------------------------------------------------------------------
_TABLE = {
    "master": {"type": "bool", "default": 0},
    "sub": {
        "type": "float", "default": 38.75, "inactive_value": None,
        "requires": [{"cvar": "master", "value": 1, "message": None}],
    },
}


class TestRulesHelpers:
    @pytest.mark.parametrize(("value", "ctype", "expected"), [
        ("1", "bool", 1), (1.0, "int", 1), ("1.5", "int", None),
        ("abc", "int", None), ("38.75", "float", 38.75), (None, "float", None),
        (3, "string", "3"),
    ])
    def test_normalize(self, value, ctype, expected) -> None:
        assert normalize(value, ctype) == expected

    def test_is_active_compares_against_default(self) -> None:
        # A GUI StringVar hands floats over as text; "38.75" == 38.75.
        assert not is_active("38.75", _TABLE["sub"])
        assert is_active("40", _TABLE["sub"])
        # Garbage is reported by the type check, not here.
        assert not is_active("abc", _TABLE["sub"])

    def test_is_active_honours_inactive_value(self) -> None:
        meta = {"type": "int", "default": 30, "inactive_value": 0}
        assert is_active(45, meta)
        assert not is_active(0, meta)
        # 0.6: the default itself is never "active" (it is what the
        # server uses anyway when the cfg leaves the cvar out).
        assert not is_active(30, meta)

    def test_requirement_met_tristate(self) -> None:
        req = _TABLE["sub"]["requires"][0]
        assert requirement_met(req, {"master": "1"}, _TABLE) is True
        assert requirement_met(req, {"master": 0}, _TABLE) is False
        # Absent switch = unknown (layered configs), not "unmet".
        assert requirement_met(req, {}, _TABLE) is None

    def test_default_message(self) -> None:
        issues = check_requirements({"sub": 40.0, "master": 0}, _TABLE)
        assert issues == [
            "sub is set but master=0 — sub will be ignored (requires master=1)",
        ]

    def test_no_warning_when_switch_absent(self) -> None:
        assert check_requirements({"sub": 40.0}, _TABLE) == []

    def test_legacy_tables_without_requires_key(self) -> None:
        # Pre-Phase-3 tables have no "requires" key at all.
        assert check_requirements({"x": 1}, {"x": {"type": "int", "default": 0}}) == []

    def test_format_requirement(self) -> None:
        assert format_requirement({"cvar": "vg_fun", "value": 1}) == "vg_fun=1"


# ---------------------------------------------------------------------------
# 3. Bundled database
# ---------------------------------------------------------------------------
class TestBundledRequires:
    def test_every_vg_fun_subcvar_requires_master_switch(self) -> None:
        db = load_cvar_database(default_database_path())
        subs = [n for n in db.cvars if n.startswith("vg_fun_")]
        # 20 up to 0.5 + the 6 throwing-knife cvars (mod v0.9.0) + the
        # 18 cvars of the fun-mode feature pack (vanguard#44) + the map
        # settings switch and free gravity (vanguard#58, 0.8) + the 35
        # group-C cvars of mod v0.13.0 (sprees ... classmod_carry) + the
        # 31 group-D cvars (play dead, poison, dog tags, hurt speed) + the 43
        # group-B cvars (kick, panzer, rockets, shootable, dynamite) + the
        # 8 vg_fun_tyranny* cvars (admin fun commands, v0.13.0) + the 35
        # group-A cvars (drop, pickany, packthrow, adrenshare, classsteal,
        # livesteal) + the 4 weapon-war sub-cvars and 3 fun camera cvars
        # of mod v0.14.0 (charge, pliers, smoke, missile/killer cam) + the
        # 12 Venom rotary gun cvars of mod v0.14.0 + the 11 trip mine
        # cvars of mod v0.15.0 + the 29 Hide 'n Seek cvars of mod v0.16.0.
        assert len(subs) == 257
        for name in subs:
            assert ("vg_fun", 1) in [(r.cvar, r.value) for r in db[name].requires], name

    def test_doublejump_tunables_also_require_doublejump(self) -> None:
        db = load_cvar_database(default_database_path())
        for name in ("vg_fun_doublejump_height", "vg_fun_doublejump_classes",
                     "vg_fun_doublejump_stamina"):
            pairs = [(r.cvar, r.value) for r in db[name].requires]
            assert pairs == [("vg_fun", 1), ("vg_fun_doublejump", 1)], name

    def test_warmup_requires_dowarmup(self) -> None:
        db = load_cvar_database(default_database_path())
        assert [(r.cvar, r.value) for r in db["g_warmup"].requires] == [("g_doWarmup", 1)]
        assert db["g_warmup"].inactive_value == 0

    def test_warmup_message_is_unchanged_from_v010(self) -> None:
        # Exact v0.1.0 wording — CI pipelines may grep for it.
        # g_customConfig "": keep the 0.10.1 defaultpublic warning out.
        assert m.validate({"g_warmup": 90, "g_doWarmup": 0, "g_customConfig": ""}) == [
            "g_warmup is set but g_doWarmup=0 — warmup will be ignored",
        ]
        # A changed value with warmup off still warns, like v0.1.0.
        assert m.validate({"g_warmup": 30, "g_doWarmup": "0", "g_customConfig": ""}) != []
        assert m.validate({"g_warmup": 0, "g_doWarmup": 0, "g_customConfig": ""}) == []
        # 0.6: the source default (60) never warns: a fresh GUI has
        # every field at its default and must start without warnings.
        assert m.validate({"g_warmup": 60, "g_doWarmup": 0, "g_customConfig": ""}) == []

    def test_changed_fun_cvar_with_fun_off_warns(self) -> None:
        issues = m.validate({"vg_fun": 0, "vg_fun_doublejump": 1})
        assert issues == [
            "vg_fun_doublejump is set but vg_fun=0 — vg_fun_doublejump will "
            "be ignored (requires vg_fun=1)",
        ]

    def test_untouched_fun_cvars_with_fun_off_are_clean(self) -> None:
        # Cup mode: every vg_fun_* at its default (= engine value).
        values = {n: meta["default"] for n, meta in m.CVARS.items()
                  if n.startswith("vg_fun")}
        values["vg_fun"] = 0
        assert m.validate(values) == []

    def test_gui_string_floats_at_default_are_clean(self) -> None:
        # The GUI stores floats in StringVars: "38.75" must equal 38.75.
        assert m.validate({"vg_fun": 0, "vg_fun_falldmg_delta_10": "38.75"}) == []

    def test_doublejump_height_needs_both_switches(self) -> None:
        issues = m.validate({"vg_fun": 1, "vg_fun_doublejump": 0,
                             "vg_fun_doublejump_height": 400})
        assert len(issues) == 1
        assert "vg_fun_doublejump=0" in issues[0]

    def test_fun_on_with_changes_is_clean(self) -> None:
        assert m.validate({"vg_fun": 1, "vg_fun_doublejump": 1,
                           "vg_fun_doublejump_height": 400}) == []

    # -- Fun-mode feature pack (vanguard#44) -------------------------------
    def test_fun_pack_subcvars_also_require_their_toggle(self) -> None:
        # Shove and goomba tunables are only read while their own toggle
        # is on, the same pattern as the double-jump tunables.
        db = load_cvar_database(default_database_path())
        for name, toggle in (("vg_fun_shove_strength", "vg_fun_shove"),
                             ("vg_fun_shove_cooldown", "vg_fun_shove"),
                             ("vg_fun_goomba_damage", "vg_fun_goomba")):
            pairs = [(r.cvar, r.value) for r in db[name].requires]
            assert pairs == [("vg_fun", 1), (toggle, 1)], name

    def test_fun_pack_cvar_on_cup_server_warns(self) -> None:
        # Cup lock: the mod ignores the pack while vg_fun is 0, so a
        # cup config that turns a feature on must get a warning.
        issues = m.validate({"vg_fun": 0, "vg_fun_instagib": 1,
                             "vg_fun_weaponwar": "panzer"})
        assert issues == [
            "vg_fun_instagib is set but vg_fun=0 — vg_fun_instagib will "
            "be ignored (requires vg_fun=1)",
            "vg_fun_weaponwar is set but vg_fun=0 — vg_fun_weaponwar will "
            "be ignored (requires vg_fun=1)",
        ]

    def test_fun_pack_weaponwar_only_knows_the_mod_words(self) -> None:
        # The empty default means "off"; anything but the words the
        # mod parses is an error instead of a silently disabled war.
        # "off"/"none" are the mod's explicit "no war" spellings
        # (vanguard#58, vg_FM_ParseWeaponWar), accepted since 0.8.
        # grenade .. pistol are the mod v0.14.0 modes (mode table in
        # bg_vg_funwar.c); pinned in order so a dropped or reordered mode
        # shows up here, not only in the GUI dropdown. "venom" (mod
        # v0.14.0, vanguard#93) only runs once the Venom's assets are
        # installed, but it is a word the mod parses.
        db = load_cvar_database(default_database_path())
        assert db["vg_fun_weaponwar"].default == ""
        assert [o.value for o in db["vg_fun_weaponwar"].options] == [
            "", "panzer", "sniper", "rifle", "knife",
            "grenade", "riflenade", "flamethrower", "poison", "smoke",
            "binoculars", "pliers", "mortar", "smg", "mg", "pistol",
            "venom", "off", "none",
        ]

    def test_weaponwar_v014_sub_cvars_match_the_mod_clamps(self) -> None:
        # Mod v0.14.0 (vg_FunMods_Refresh / bg_vg_funwar.c /
        # g_vg_fun_cams.c): defaults are the registered defaults (= cup
        # values), ranges the clamps. ammo_regen gained -1 (= never).
        db = load_cvar_database(default_database_path())
        expected = {
            "vg_fun_weaponwar_ammo_regen":    (0,   (-1, 300)),
            "vg_fun_weaponwar_charge":        (0.0, (0.0, 1.0)),
            "vg_fun_weaponwar_pliers_damage": (25,  (1, 200)),
            "vg_fun_weaponwar_pliers_rate":   (500, (100, 2000)),
            "vg_fun_weaponwar_smoke_damage":  (5,   (0, 50)),
            "vg_fun_killercam_time":          (3,   (1, 10)),
        }
        for name, (default, rng) in expected.items():
            cvar = db[name]
            assert cvar.default == default, name
            assert tuple(cvar.range) == rng, name
        assert db["vg_fun_killercam"].default == 0
        assert db["vg_fun_missilecam"].default == 0
        assert [f.value for f in db["vg_fun_missilecam"].flags] == [1, 2]
        for name in ("vg_fun_weaponwar_charge", "vg_fun_weaponwar_pliers_damage",
                     "vg_fun_weaponwar_pliers_rate", "vg_fun_weaponwar_smoke_damage",
                     "vg_fun_missilecam", "vg_fun_killercam",
                     "vg_fun_killercam_time"):
            assert db[name].since_version == "v0.14.0", name
            assert db[name].requires[0].cvar == "vg_fun", name

    def test_weaponwar_v014_values_validate(self) -> None:
        import vanguard_config_builder as m
        from vanguard_config_builder.core.issues import errors_only
        for value in ("grenade", "smoke", "pliers", "pistol"):
            assert errors_only(m.validate({"vg_fun": 1, "vg_fun_weaponwar": value})) == [], value
        assert errors_only(m.validate({"vg_fun": 1, "vg_fun_weaponwar_ammo_regen": -1})) == []
        assert errors_only(m.validate({"vg_fun": 1, "vg_fun_weaponwar_ammo_regen": -2})) != []
        assert errors_only(m.validate({"vg_fun": 1, "vg_fun_missilecam": 3})) == []
        assert errors_only(m.validate({"vg_fun": 1, "vg_fun_missilecam": 4})) != []


# ---------------------------------------------------------------------------
# 4. Map settings + free gravity (vanguard#58, config-builder 0.8)
# ---------------------------------------------------------------------------
# Expectations from the mod branch feat/fun-mapsettings, not from this
# tool: g_cvars.c registers vg_fun_mapsettings "1" CVAR_ARCHIVE;
# vg_Fun_Init registers vg_fun_gravity "0" and vg_FunMods_Refresh clamps
# every value > 0 to 100..1600; vg_FM_ParseWeaponWar takes "off"/"none".
class TestFunMapSettings:
    def test_catalogue_entries_match_the_mod(self) -> None:
        import vanguard_config_builder as m
        grav = m.CVARS["vg_fun_gravity"]
        assert (grav["type"], grav["default"], grav["range"], grav["allow_zero"]) == \
            ("int", 0, (100, 1600), True)
        ms = m.CVARS["vg_fun_mapsettings"]
        assert (ms["type"], ms["default"]) == ("bool", 1)
        for name in ("vg_fun_gravity", "vg_fun_mapsettings"):
            assert m.CVARS[name]["category"] == "fun"
            # Cup lock like every vg_fun_* cvar.
            assert {"cvar": "vg_fun", "value": 1, "message": None} in m.CVARS[name]["requires"]
            # Shipped in mod v0.11.0.
            assert m.CVARS[name]["since_version"] == "v0.11.0"

    def test_gravity_zero_or_range(self) -> None:
        import vanguard_config_builder as m
        from vanguard_config_builder.core.issues import errors_only

        def errors(value: object) -> list[str]:
            return [str(i) for i in errors_only(m.validate({"vg_fun": 1, "vg_fun_gravity": value}))]

        for ok in (0, 100, 400, 800, 1600, "200"):
            assert errors(ok) == [], ok
        # 1..99 and > 1600 would be clamped silently by the mod.
        for bad in (1, 99, 1601, -5):
            msgs = errors(bad)
            assert len(msgs) == 1 and "neither 0 (off) nor in [100..1600]" in msgs[0], bad
        assert errors("low") != []

    def test_gravity_off_on_cup_server_is_silent(self) -> None:
        import vanguard_config_builder as m
        # Default 0 is the inactive value: no "needs vg_fun 1" warning.
        assert m.validate({"vg_fun": 0, "vg_fun_gravity": 0}) == []
        assert any("vg_fun_gravity" in str(i)
                   for i in m.validate({"vg_fun": 0, "vg_fun_gravity": 400}))

    def test_mapsettings_zero_on_cup_server_warns(self) -> None:
        import vanguard_config_builder as m
        assert m.validate({"vg_fun": 0, "vg_fun_mapsettings": 1}) == []
        assert any("vg_fun_mapsettings" in str(i)
                   for i in m.validate({"vg_fun": 0, "vg_fun_mapsettings": 0}))

    def test_weaponwar_off_and_none_are_valid(self) -> None:
        import vanguard_config_builder as m
        from vanguard_config_builder.core.issues import errors_only
        for value in ("", "off", "none", "sniper"):
            assert errors_only(m.validate({"vg_fun": 1, "vg_fun_weaponwar": value})) == [], value
        assert errors_only(m.validate({"vg_fun": 1, "vg_fun_weaponwar": "of"})) != []

    def test_gravity_tooltip_mentions_off(self) -> None:
        import vanguard_config_builder as m
        from vanguard_config_builder.gui.tooltip import format_cvar_tooltip
        text = format_cvar_tooltip("vg_fun_gravity", m.CVARS["vg_fun_gravity"])
        assert "0 (off) or 100 .. 1600" in text
