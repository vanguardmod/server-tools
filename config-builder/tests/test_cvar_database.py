# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Unit tests for ``core.cvar_database``.

Two test surfaces:

1. The bundled ``data/cvars.yaml`` file loads and validates against the
   schema. This is the contract that lets non-coders edit the database
   without breaking the tool: if their YAML is malformed, they see a
   clear error at startup, not a crash deep in the GUI.

2. Schema-level rejections — pinned-down examples for each kind of bad
   input (missing required fields, unknown fields, default outside
   range, etc.). These are the contract for *what counts as a valid
   cvars.yaml*.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from vanguard_config_builder.core.cvar_database import (
    CvarDatabase,
    CvarDatabaseError,
    EnumCvar,
    IntCvar,
    default_database_path,
    load_cvar_database,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _write_yaml(tmp_path: Path, content: str) -> Path:
    """Drop *content* into a temp cvars.yaml and return the path."""
    target = tmp_path / "cvars.yaml"
    target.write_text(textwrap.dedent(content), encoding="utf-8")
    return target


_MINIMAL = """\
schema_version: 1
categories:
  - { id: net, label: "Net", order: 1 }
cvars:
  sv_fps:
    type: int
    default: 20
    range: [20, 125]
    category: net
    description: "tick rate"
    archive: true
    secret: false
"""


# ---------------------------------------------------------------------------
# The bundled file is the reference customers see
# ---------------------------------------------------------------------------
class TestBundledDatabase:
    def test_default_path_resolves(self) -> None:
        path = default_database_path()
        assert path.is_file(), f"bundled cvars.yaml missing at {path}"

    def test_bundled_database_loads(self) -> None:
        db = load_cvar_database(default_database_path())
        assert isinstance(db, CvarDatabase)
        # The 24 v0.1.0 cvars, vanguard_cup_cvarrules (VanguardMod
        # v0.8.1), the 21 vg_fun cvars and the 2 WolfGuard phase-1 cvars
        # (wg_telemetry, wg_checks) = 48, plus the 0.6 import: 234
        # ETLegacy server cvars and 25 VanguardMod cvars (hitbox mode +
        # 10 dmg multipliers, 2 diagnostics, 6 throwing-knife cvars,
        # 5 WolfGuard v0.9.0 cvars, vg_link_enable) = 307, plus the 18
        # cvars of the mod's fun-mode feature pack (vanguard#44) = 325,
        # plus the 6 admin system cvars (0.7, mod v0.10.0) = 331, plus
        # vg_admin_historyexpire (admin phase 2, vanguard#54) and
        # vg_fun_mapsettings + vg_fun_gravity (vanguard#58) = 334 (0.8),
        # plus the 35 fun-mode group-C cvars (mod v0.13.0) = 369, plus
        # the 31 fun group D cvars (play dead, poison, dog tags, hurt
        # speed; mod v0.13.0) = 400, plus the 43 fun group B cvars
        # (kick, party/medpack panzer, rockets, shootable projectiles,
        # dynamite; mod v0.13.0) = 443, plus the 8 vg_fun_tyranny* cvars of
        # the admin fun commands (mod v0.13.0) = 451, plus the 35 fun
        # group A cvars (drop, pickany, packthrow, adrenshare, classsteal,
        # livesteal; mod v0.13.0) = 486, plus the 4 weapon-war sub-cvars
        # (charge, pliers damage/rate, smoke damage) and the 3 fun camera
        # cvars (missile cam, killer cam + time) of mod v0.14.0 = 493,
        # plus the 12 Venom rotary gun cvars of mod v0.14.0 = 505, plus the
        # 11 trip mine cvars of mod v0.15.0 = 516, plus vg_progressdb (mod
        # v0.15.0, the mod's own SQLite file) and g_luaModuleList (admin-set
        # Lua file list, was not_configurable) = 518, plus the 29 Hide 'n
        # Seek cvars of mod v0.16.0 (vg_fun_hns*) = 547, plus the 4 server
        # banner cvars of mod v0.16.0 (vg_banners*) = 551.
        # Pinned on purpose: a lost entry must fail loudly.
        assert len(db) == 551

    def test_bundled_database_categories(self) -> None:
        # The seven original ids (still used by scripts via
        # `list-cvars --category`) plus the ten ETLegacy tabs of 0.6
        # and the admin system tab of 0.7.
        db = load_cvar_database(default_database_path())
        cat_ids = {c.id for c in db.categories}
        assert cat_ids == {
            "identity", "network", "match", "hitbox", "anticheat", "fun",
            "wolfguard",
            "security", "gameplay", "teams", "voting", "maps", "progress",
            "logging", "downloads", "bots", "system",
            "admin",
        }

    def test_vg_fun_subcvars_default_to_engine_values(self) -> None:
        # The mod ignores every vg_fun_* cvar while vg_fun=0 and uses its
        # engine constants instead; the database defaults must match them
        # so that a "default" config is byte-identical to cup behaviour.
        db = load_cvar_database(default_database_path())
        expected = {
            "vg_fun": 0,
            "vg_fun_falldmg_dmg_10": 10, "vg_fun_falldmg_dmg_15": 15,
            "vg_fun_falldmg_dmg_25": 25, "vg_fun_falldmg_dmg_50": 50,
            "vg_fun_falldmg_gib_health": -175,
            "vg_fun_falldmg_delta_short": 7.0, "vg_fun_falldmg_delta_10": 38.75,
            "vg_fun_falldmg_delta_15": 48.0, "vg_fun_falldmg_delta_25": 58.0,
            "vg_fun_falldmg_delta_50": 67.0, "vg_fun_falldmg_delta_die": 77.0,
            "vg_fun_falldmg_kb_10": 1000, "vg_fun_falldmg_kb_15": 1000,
            "vg_fun_falldmg_kb_25": 250, "vg_fun_falldmg_kb_50": 1000,
            "vg_fun_doublejump": 0, "vg_fun_doublejump_height": 270,
            "vg_fun_doublejump_classes": 0, "vg_fun_doublejump_stamina": 0,
            "vg_fun_fastreload_multiplier": 1.0,
        }
        for name, value in expected.items():
            assert db[name].default == value, name
            assert db[name].category == "fun", name

    def test_bundled_categories_are_ordered(self) -> None:
        db = load_cvar_database(default_database_path())
        orders = [c.order for c in db.categories]
        assert orders == sorted(orders), "categories accessor is not order-sorted"

    def test_legacy_dict_shape(self) -> None:
        db = load_cvar_database(default_database_path())
        legacy = db.as_legacy_dict()
        # Spot-check the shape — full cross-validation against the live
        # CVARS happens in the M5 wiring tests.
        assert "sv_fps" in legacy
        assert legacy["sv_fps"]["type"] == "int"
        assert legacy["sv_fps"]["range"] == (20, 125)
        assert legacy["vanguard_netcode_profile"]["type"] == "enum"
        assert legacy["vanguard_netcode_profile"]["range"] == \
            ["cup", "public", "custom"]
        assert legacy["sv_hostname"]["range"] is None


# ---------------------------------------------------------------------------
# Schema rejection contract
# ---------------------------------------------------------------------------
class TestSchemaRejections:
    def test_minimal_valid_loads(self, tmp_path: Path) -> None:
        # Sanity: the minimal-valid fixture below must actually be valid,
        # otherwise the negative tests below are meaningless.
        path = _write_yaml(tmp_path, _MINIMAL)
        db = load_cvar_database(path)
        assert "sv_fps" in db

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(CvarDatabaseError, match="not found"):
            load_cvar_database(tmp_path / "does-not-exist.yaml")

    def test_invalid_yaml_syntax(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, "schema_version: 1\n  : invalid : :\n")
        with pytest.raises(CvarDatabaseError, match="not valid YAML"):
            load_cvar_database(path)

    def test_root_must_be_mapping(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, "- just\n- a\n- list\n")
        with pytest.raises(CvarDatabaseError, match="must be a mapping"):
            load_cvar_database(path)

    def test_wrong_schema_version(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, _MINIMAL.replace(
            "schema_version: 1", "schema_version: 2",
        ))
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_unknown_top_level_field(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, _MINIMAL + "rogue_field: 1\n")
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_cvar_references_unknown_category(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, _MINIMAL.replace(
            "category: net", "category: nonexistent",
        ))
        with pytest.raises(CvarDatabaseError, match="unknown category"):
            load_cvar_database(path)

    def test_int_default_outside_range(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, _MINIMAL.replace(
            "default: 20", "default: 9999",
        ))
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_int_inverted_range(self, tmp_path: Path) -> None:
        path = _write_yaml(tmp_path, _MINIMAL.replace(
            "range: [20, 125]", "range: [125, 20]",
        ))
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_float_default_outside_range(self, tmp_path: Path) -> None:
        yaml_text = """\
        schema_version: 1
        categories:
          - { id: net, label: "Net", order: 1 }
        cvars:
          mult:
            type: float
            default: 1.5
            range: [0.1, 1.0]
            category: net
            description: "mult"
            archive: true
            secret: false
        """
        path = _write_yaml(tmp_path, yaml_text)
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_enum_default_not_in_options(self, tmp_path: Path) -> None:
        yaml_text = """\
        schema_version: 1
        categories:
          - { id: net, label: "Net", order: 1 }
        cvars:
          mode:
            type: enum
            default: missing
            options:
              - { value: a, label: "A" }
              - { value: b, label: "B" }
            category: net
            description: "mode"
            archive: true
            secret: false
        """
        path = _write_yaml(tmp_path, yaml_text)
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)

    def test_bool_default_not_zero_or_one(self, tmp_path: Path) -> None:
        yaml_text = """\
        schema_version: 1
        categories:
          - { id: net, label: "Net", order: 1 }
        cvars:
          flag:
            type: bool
            default: 7
            category: net
            description: "flag"
            archive: true
            secret: false
        """
        path = _write_yaml(tmp_path, yaml_text)
        with pytest.raises(CvarDatabaseError, match="schema validation"):
            load_cvar_database(path)


# ---------------------------------------------------------------------------
# Discriminated-union dispatch
# ---------------------------------------------------------------------------
class TestDiscriminatedUnion:
    def test_int_cvar_typed_as_intcvar(self) -> None:
        db = load_cvar_database(default_database_path())
        assert isinstance(db["sv_fps"], IntCvar)

    def test_enum_cvar_typed_as_enumcvar(self) -> None:
        db = load_cvar_database(default_database_path())
        cvar = db["vanguard_netcode_profile"]
        assert isinstance(cvar, EnumCvar)
        assert {o.value for o in cvar.options} == {"cup", "public", "custom"}
