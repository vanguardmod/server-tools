# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for the ETLegacy server cvar import (config-builder 0.6).

0.6 grew the catalogue from 48 VanguardMod-centric cvars to ~300 that
cover every server-side cvar ETLegacy 2.83.2 + VanguardMod provide.
That brought three new schema features and one new output mode, each
pinned down here:

* catalogue hygiene — every entry is complete and self-consistent
  (type, default, description, default inside its range / options /
  flags), and the defaults match the engine source for the cvars
  admins touch most;
* ``bitmask`` cvars (one checkbox per flag in the GUI) and their
  validation;
* ``allow_percent`` int cvars (team limits such as "25%");
* ``not_configurable`` — known cvars that cannot be set from a cfg get
  a specific warning instead of "unknown cvar";
* ``only_changed`` generation (the GUI default) and the import/export
  round trip through it;
* case-insensitive cvar names on import.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.core.cfg_generator import generate_cfg, is_default
from vanguard_config_builder.core.cfg_parser import parse_cfg
from vanguard_config_builder.core.cvar_database import (
    BitmaskCvar,
    CvarDatabaseError,
    default_database_path,
    load_cvar_database,
)
from vanguard_config_builder.core.validator import validate
from vanguard_config_builder.gui.tooltip import format_cvar_tooltip

# Categories the 0.6 import added (the tabs between identity and hitbox).
ETL_CATEGORIES = {
    "security", "gameplay", "teams", "voting", "maps", "progress",
    "logging", "downloads", "bots", "system",
}


# ---------------------------------------------------------------------------
# Catalogue hygiene — runs over every entry, old and new
# ---------------------------------------------------------------------------
class TestCatalogueHygiene:
    @pytest.mark.parametrize("name", list(m.CVARS))
    def test_entry_is_complete(self, name: str) -> None:
        meta = m.CVARS[name]
        assert meta["type"] in {"bool", "int", "float", "string", "enum", "bitmask"}
        assert "default" in meta and meta["default"] is not None
        # A short explanation is the point of the catalogue: the GUI
        # shows it next to the field and the manual is built from it.
        assert meta["description"].strip(), f"{name} has no description"
        assert meta["category"] in {c for c, _ in m.CATEGORIES}

    @pytest.mark.parametrize("name", list(m.CVARS))
    def test_default_is_valid_for_its_own_type(self, name: str) -> None:
        # The validator is the single judge: a catalogue default it
        # rejects would make a freshly started GUI show an error.
        meta = m.CVARS[name]
        issues = validate({name: meta["default"]}, {name: meta}, rules=[],
                          not_configurable={})
        # Requirement warnings cannot fire (prerequisite cvars are not
        # in this one-cvar table), so any issue is a type/range error.
        assert issues == [], f"{name}: default {meta['default']!r} -> {issues}"

    @pytest.mark.parametrize("name", list(m.CVARS))
    def test_default_counts_as_default(self, name: str) -> None:
        # only_changed must drop a cvar that sits at its default,
        # whatever Python type the value arrives in (IntVar int,
        # StringVar str, parsed float).
        meta = m.CVARS[name]
        assert is_default(meta["default"], meta)
        assert is_default(str(meta["default"]), meta)

    def test_enum_defaults_are_options(self) -> None:
        for name, meta in m.CVARS.items():
            if meta["type"] == "enum":
                assert meta["default"] in meta["range"], name

    def test_bitmask_defaults_fit_their_flags(self) -> None:
        for name, meta in m.CVARS.items():
            if meta["type"] == "bitmask":
                mask = sum(f["value"] for f in meta["flags"])
                assert meta["default"] & ~mask == 0, name
                assert meta["range"] == (0, mask), name

    def test_every_new_tab_has_cvars(self) -> None:
        used = {meta["category"] for meta in m.CVARS.values()}
        assert ETL_CATEGORIES <= used

    def test_no_client_only_cvars(self) -> None:
        # The builder writes *server* configs; cg_/ui_/r_/s_/in_ cvars
        # belong to the player's own config and must not be offered.
        prefixes = ("cg_", "ui_", "r_", "s_", "in_", "cl_")
        offenders = [n for n in m.CVARS if n.lower().startswith(prefixes)]
        assert offenders == []

    def test_not_configurable_is_disjoint_from_cvars(self) -> None:
        assert set(m.NOT_CONFIGURABLE).isdisjoint(m.CVARS)
        assert all(reason.strip() for reason in m.NOT_CONFIGURABLE.values())


class TestSourceDefaults:
    """Spot checks against the VanguardMod / ETLegacy 2.83.2 source.

    The GUI only writes values that differ from the catalogue default,
    so a wrong default silently drops a setting from the cfg. These are
    the values the source registers (comments: file of origin).
    """

    @pytest.mark.parametrize(("name", "expected"), [
        ("sv_hostname", "ETLHost"),            # sv_init.c
        ("sv_maxclients", 20),                 # sv_init.c / g_cvars.c
        ("sv_fps", 20),                        # q_shared.h DEFAULT_SV_FPS
        ("g_warmup", 60),                      # g_cvars.c
        ("g_password", "none"),                # g_cvars.c
        ("g_gametype", "4"),                   # campaign
        # Registered by the engine (6) before the game module (0); the
        # first registration's default wins (Cvar_Get).
        ("g_complaintlimit", 6),
        ("match_minplayers", 4),               # bg_public.h MATCH_MINPLAYERS
        ("sv_pure", 1),
        ("sv_dlRate", 100),
        ("g_etltv_flags", 3),
        ("omnibot_path", "legacy/omni-bot"),   # MODNAME "/omni-bot"
        ("com_zoneMegs", 24),                  # dedicated build
        ("net_enabled", 1),                    # dedicated build: IPv4 only
        ("vote_allow_referee", 0),
        ("vote_allow_timelimit", 0),
        ("vote_allow_map", 1),
        ("vanguard_hitbox_mode", 1),           # g_vanguard.c
        ("vanguard_dmg_head", 2.0),
        ("vg_fun_throwknives_speed", 1500),
        ("wg_announce", "1"),
        ("wg_appeal_url", "https://vanguardmod.com/bans/"),
        ("vg_link_enable", 1),                 # g_cvars.c (vanguard#42)
    ])
    def test_default_matches_source(self, name: str, expected: object) -> None:
        assert m.CVARS[name]["default"] == expected

    @pytest.mark.parametrize("name", [
        "gamename", "mod_version", "g_needpass", "wg_integrity", "sv_cheats",
        "dedicated", "fs_game", "g_userAim", "wg_telemetry_salt", "vg_link",
    ])
    def test_rom_init_cheat_cvars_are_not_configurable(self, name: str) -> None:
        assert name in m.NOT_CONFIGURABLE
        assert name not in m.CVARS


# ---------------------------------------------------------------------------
# Bitmask cvars
# ---------------------------------------------------------------------------
class TestBitmask:
    def test_doublejump_classes_became_a_bitmask(self) -> None:
        meta = m.CVARS["vg_fun_doublejump_classes"]
        assert meta["type"] == "bitmask"
        assert [f["value"] for f in meta["flags"]] == [1, 2, 4, 8, 16]
        assert meta["zero_label"] == "all classes"

    def test_kick_has_the_armed_dynamite_bit(self) -> None:
        # Mod v0.13.0 QA fix: armed dynamite got its own opt-in bit 64 in
        # vg_fun_kick (16 = unarmed only), so 127 is valid, 63 does not
        # include armed dynamite, and 128 is unknown.
        meta = m.CVARS["vg_fun_kick"]
        assert [f["value"] for f in meta["flags"]] == [1, 2, 4, 8, 16, 32, 64]
        assert "Armed dynamite" in meta["flags"][-1]["label"]
        assert m.validate({"vg_fun": 1, "vg_fun_kick": 127}) == []
        issues = m.validate({"vg_fun": 1, "vg_fun_kick": 128})
        assert any("unknown bit(s) 128" in i for i in issues)

    @pytest.mark.parametrize("value", [0, 1, 3, 7, "5"])
    def test_known_bits_are_valid(self, value: object) -> None:
        # sv_protect knows 1, 2, 4.
        assert m.validate({"sv_protect": value}) == []

    @pytest.mark.parametrize(("value", "fragment"), [
        (8, "unknown bit(s) 8"),
        (-1, "must not be negative"),
        ("abc", "not an integer bitmask"),
    ])
    def test_bad_values_are_errors(self, value: object, fragment: str) -> None:
        issues = m.validate({"sv_protect": value})
        assert len(issues) == 1
        assert fragment in issues[0]
        assert issues[0].severity == "error"

    def test_tooltip_lists_the_flags(self) -> None:
        text = format_cvar_tooltip("g_voting", m.CVARS["g_voting"])
        assert "Flags (add up the values):" in text
        assert "  4 = Show who called the vote" in text

    def test_tooltip_shows_zero_label(self) -> None:
        text = format_cvar_tooltip(
            "vg_fun_throwknives_classes", m.CVARS["vg_fun_throwknives_classes"],
        )
        assert "  0 = all classes" in text


class TestBitmaskSchema:
    """Loader rejections for malformed bitmask entries."""

    @staticmethod
    def _load(tmp_path: Path, body: str) -> None:
        path = tmp_path / "cvars.yaml"
        path.write_text(textwrap.dedent("""\
            schema_version: 1
            categories:
              - { id: c, label: C, order: 1 }
            cvars:
            """) + textwrap.indent(textwrap.dedent(body), "  "), encoding="utf-8")
        load_cvar_database(path)

    def test_valid_bitmask_loads(self, tmp_path: Path) -> None:
        self._load(tmp_path, """\
            x:
              type: bitmask
              default: 5
              flags: [{ value: 1, label: a }, { value: 4, label: b }]
              category: c
              description: d
            """)

    @pytest.mark.parametrize(("flags", "default", "match"), [
        ("[{ value: 3, label: a }]", 0, "not a power of two"),
        ("[{ value: 1, label: a }, { value: 1, label: b }]", 0, "duplicate flag"),
        ("[{ value: 1, label: a }]", 2, "outside the declared flags"),
        ("[]", 0, "at least one flag"),
    ])
    def test_bad_bitmask_is_rejected(
        self, tmp_path: Path, flags: str, default: int, match: str,
    ) -> None:
        with pytest.raises(CvarDatabaseError, match=match):
            self._load(tmp_path, f"""\
                x:
                  type: bitmask
                  default: {default}
                  flags: {flags}
                  category: c
                  description: d
                """)

    def test_not_configurable_overlap_is_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "cvars.yaml"
        path.write_text(textwrap.dedent("""\
            schema_version: 1
            categories:
              - { id: c, label: C, order: 1 }
            cvars:
              x: { type: bool, default: 0, category: c, description: d }
            not_configurable:
              x: "read-only"
            """), encoding="utf-8")
        with pytest.raises(CvarDatabaseError, match="both `cvars` and `not_configurable`"):
            load_cvar_database(path)

    def test_bundled_bitmasks_are_typed(self) -> None:
        db = load_cvar_database(default_database_path())
        assert isinstance(db["g_misc"], BitmaskCvar)
        assert db["omnibot_flags"].mask == 127


# ---------------------------------------------------------------------------
# Percentage team limits
# ---------------------------------------------------------------------------
class TestAllowPercent:
    @pytest.mark.parametrize("value", ["25%", "25%-", "100%", 3, "3", -1])
    def test_numbers_and_percentages_are_valid(self, value: object) -> None:
        # g_customConfig "": keep the 0.10.1 defaultpublic warning out.
        assert m.validate({"team_maxMortars": value, "g_customConfig": ""}) == []

    def test_percentage_above_100_is_an_error(self) -> None:
        issues = m.validate({"team_maxRockets": "150%"})
        assert [i.severity for i in issues] == ["error"]
        assert "above 100%" in issues[0]

    def test_garbage_mentions_percentages(self) -> None:
        issues = m.validate({"team_maxSoldiers": "lots"})
        assert "or a percentage like 25%" in issues[0]

    def test_plain_int_cvar_rejects_percent(self) -> None:
        # Only cvars that opt in accept "N%".
        issues = m.validate({"sv_maxclients": "50%"})
        assert issues and issues[0].severity == "error"


# ---------------------------------------------------------------------------
# not_configurable warnings
# ---------------------------------------------------------------------------
class TestNotConfigurable:
    def test_rom_cvar_gets_specific_warning(self) -> None:
        issues = m.validate({"mod_version": "x"})
        assert len(issues) == 1
        assert issues[0].severity == "warning"
        assert issues[0].startswith("mod_version cannot be set from a cfg: read-only")

    def test_lookup_is_case_insensitive(self) -> None:
        issues = m.validate({"G_NeedPass": "1"})
        assert issues[0].startswith("G_NeedPass cannot be set from a cfg")

    def test_empty_table_falls_back_to_unknown(self) -> None:
        issues = validate({"mod_version": "x"}, m.CVARS, rules=[], not_configurable={})
        assert issues == ["unknown cvar: mod_version"]


# ---------------------------------------------------------------------------
# Parser: case-insensitive names
# ---------------------------------------------------------------------------
class TestCaseInsensitiveImport:
    def test_names_are_mapped_to_catalogue_spelling(self) -> None:
        parsed = m.parse_cfg(
            'seta sv_maxClients "24"\nset G_ALLIEDMAXLIVES 3\nset rconPassword "x"\n'
        )
        assert parsed == {"sv_maxclients": 24, "g_alliedmaxlives": 3, "rconpassword": "x"}

    def test_unknown_names_keep_their_spelling(self) -> None:
        assert m.parse_cfg("set My_Custom 1") == {"My_Custom": "1"}

    def test_bitmask_is_coerced_to_int(self) -> None:
        assert m.parse_cfg("set g_misc 1") == {"g_misc": 1}


# ---------------------------------------------------------------------------
# only_changed generation + import/export round trip
# ---------------------------------------------------------------------------
class TestOnlyChanged:
    @staticmethod
    def _all_defaults() -> dict[str, object]:
        return {name: meta["default"] for name, meta in m.CVARS.items()}

    def test_all_defaults_render_no_cvar_lines(self) -> None:
        text = m.generate_cfg(self._all_defaults(), with_header=False, only_changed=True)
        assert text.strip() == ""

    def test_changed_values_and_unknown_cvars_are_written(self) -> None:
        values = self._all_defaults()
        values.update({"sv_hostname": "My Server", "g_misc": 1,
                       "team_maxMortars": "25%", "timelimit": "30"})
        values["custom_thing"] = "x"
        text = m.generate_cfg(values, with_header=False, only_changed=True)
        lines = text.strip().splitlines()
        assert 'seta sv_hostname "My Server"' in lines
        assert 'set g_misc "1"' in lines
        assert 'set team_maxMortars "25%"' in lines
        assert 'set timelimit "30"' in lines
        assert 'set custom_thing "x"' in lines
        # Nothing else: 4 changed cvars + 1 unknown (2 lines: comment + set).
        assert len(lines) == 6

    def test_string_and_float_spellings_of_the_default_are_dropped(self) -> None:
        # StringVar values arrive as text; "20" for sv_fps and "1.0"
        # for a float default must still count as unchanged.
        text = m.generate_cfg(
            {"sv_fps": "20", "vanguard_dmg_default": "1.0", "g_gametype": "4"},
            with_header=False, only_changed=True,
        )
        assert text.strip() == ""

    def test_write_all_keeps_the_old_behaviour(self) -> None:
        values = self._all_defaults()
        text = m.generate_cfg(values, with_header=False)
        # 0.8: except the cvars release builds lack or ignore, which are
        # never written at their default (core/cfg_generator.py).
        dead = {n for n, meta in m.CVARS.items()
                if (meta.get("release") or {}).get("status") in ("unavailable", "no_effect")}
        assert len(text.strip().splitlines()) == len(m.CVARS) - len(dead)

    def test_full_round_trip_write_all(self) -> None:
        # Every catalogue default survives export -> import unchanged
        # (the "write all" path): types, quoting, MOTD colour codes.
        values = self._all_defaults()
        text = m.generate_cfg(values, with_header=False)
        parsed = m.parse_cfg(text)
        # 0.8: unavailable / no-effect cvars are left out at their default.
        dead = {n for n, meta in m.CVARS.items()
                if (meta.get("release") or {}).get("status") in ("unavailable", "no_effect")}
        assert set(parsed) == set(values) - dead
        for name, value in parsed.items():
            meta = m.CVARS[name]
            assert is_default(parsed[name], meta), (name, value, parsed[name])

    def test_round_trip_of_an_imported_cfg(self) -> None:
        # A typical hand-written server.cfg: mixed case, seta/set,
        # bitmasks, percentages, a value at its default and an unknown
        # line. Import -> export (only changed) -> import must keep
        # every non-default value and drop the default one.
        cfg = textwrap.dedent("""\
            // my server
            seta sv_hostname "^1Vanguard ^7Pub"
            set sv_maxClients 24
            set g_misc 1
            set sv_protect 3
            set team_maxMortars "25%-"
            set vote_allow_kick 0
            set g_gametype 6
            set sv_fps 20
            set my_lua_setting "on"
            """)
        imported = m.parse_cfg(cfg)
        exported = m.generate_cfg(imported, with_header=False, only_changed=True)
        reimported = m.parse_cfg(exported)
        expected = {k: v for k, v in imported.items() if k != "sv_fps"}
        assert reimported == expected
        # And the export is stable from here on.
        assert m.generate_cfg(reimported, with_header=False, only_changed=True) == exported

    def test_core_generator_only_changed_skips_defaults(self) -> None:
        cvars = {"a": {"type": "int", "default": 5, "archive": False}}
        assert generate_cfg({"a": 5}, cvars, "x", with_header=False,
                            only_changed=True).strip() == ""
        assert generate_cfg({"a": 6}, cvars, "x", with_header=False,
                            only_changed=True).strip() == 'set a "6"'

    def test_parse_cfg_core_without_table_still_raw(self) -> None:
        assert parse_cfg("set A 1") == {"A": "1"}
