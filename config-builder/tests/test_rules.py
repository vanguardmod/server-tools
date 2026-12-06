# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for the cross-cvar rule engine (top-level ``rules:``, Phase 3).

Covers the loader contract for ``rules``, the evaluation of the two
rule kinds (``conflict``, ``increasing``) in ``core.rules``, the two
bundled rules, and the validator / CLI wiring.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder import cli
from vanguard_config_builder.core.cvar_database import (
    ConflictRule,
    CvarDatabaseError,
    IncreasingRule,
    default_database_path,
    load_cvar_database,
)
from vanguard_config_builder.core.rules import check_rules, condition_holds
from vanguard_config_builder.core.validator import validate

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
# Small database with one cvar per relevant type; ``{rules}`` is filled
# per test with a YAML ``rules:`` block.
_TEMPLATE = """\
schema_version: 1
categories:
  - {{ id: c, label: "C", order: 1 }}
cvars:
  fps:   {{ type: int, default: 20, range: [20, 125], category: c, description: "fps" }}
  lag:   {{ type: bool, default: 1, category: c, description: "lag" }}
  name:  {{ type: string, default: "", category: c, description: "name" }}
  lo:    {{ type: float, default: 1.0, category: c, description: "lo" }}
  hi:    {{ type: float, default: 2.0, category: c, description: "hi" }}
{rules}
"""


def _load(tmp_path: Path, rules_block: str):
    """Write the template with *rules_block* and load it."""
    path = tmp_path / "cvars.yaml"
    path.write_text(
        _TEMPLATE.format(rules=textwrap.dedent(rules_block)), encoding="utf-8",
    )
    return load_cvar_database(path)


# Minimal legacy-shaped table for the evaluation tests.
_CVARS = {
    "fps": {"type": "int", "default": 20},
    "lag": {"type": "bool", "default": 1},
    "lo": {"type": "float", "default": 1.0},
    "mid": {"type": "float", "default": 2.0},
    "hi": {"type": "float", "default": 3.0},
}
_CONFLICT = {
    "kind": "conflict", "id": "c1",
    "when": [{"cvar": "fps", "op": ">=", "value": 40},
             {"cvar": "lag", "op": "==", "value": 0}],
    "message": "fps {fps} without lag ({lag})",
}
_INCREASING = {"kind": "increasing", "id": "i1",
               "cvars": ["lo", "mid", "hi"], "message": None}


# ---------------------------------------------------------------------------
# Loader contract
# ---------------------------------------------------------------------------
class TestRulesSchema:
    def test_rules_key_is_optional(self, tmp_path: Path) -> None:
        assert _load(tmp_path, "").rules == []

    def test_both_kinds_load(self, tmp_path: Path) -> None:
        db = _load(tmp_path, """
            rules:
              - id: a
                kind: conflict
                when: [{ cvar: fps, op: ">=", value: 40 }]
                message: "fps is {fps}"
              - id: b
                kind: increasing
                cvars: [lo, hi]
        """)
        assert isinstance(db.rules[0], ConflictRule)
        assert isinstance(db.rules[1], IncreasingRule)
        # Plain-dict export for the validator.
        assert db.as_legacy_rules()[1]["cvars"] == ["lo", "hi"]

    @pytest.mark.parametrize(("block", "match"), [
        # unknown cvar in a condition / in an increasing list
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: x, op: "==", value: 1 }], message: m }]
         """, "unknown cvar 'x'"),
        ("""
         rules: [{ id: a, kind: increasing, cvars: [lo, x] }]
         """, "unknown cvar 'x'"),
        # ordering operator on a string cvar
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: name, op: "<", value: "a" }], message: m }]
         """, "needs a numeric cvar"),
        # value that doesn't fit the cvar (bool 2, out of range)
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: lag, op: "==", value: 2 }], message: m }]
         """, "bool value must be 0 or 1"),
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: fps, op: ">", value: 999 }], message: m }]
         """, "outside range"),
        # unsupported operator / unknown kind / empty when
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: fps, op: "=~", value: 1 }], message: m }]
         """, "schema validation"),
        ("""
         rules: [{ id: a, kind: bogus }]
         """, "schema validation"),
        ("""
         rules: [{ id: a, kind: conflict, when: [], message: m }]
         """, "schema validation"),
        # placeholder typo in a message
        ("""
         rules: [{ id: a, kind: conflict, when: [{ cvar: fps, op: "==", value: 40 }], message: "{lag}" }]
         """, "bad message template"),
        ("""
         rules: [{ id: a, kind: increasing, cvars: [lo, hi], message: "{nope}" }]
         """, "bad message template"),
        # increasing: non-numeric cvar, duplicates, single cvar
        ("""
         rules: [{ id: a, kind: increasing, cvars: [lo, lag] }]
         """, "need int or float"),
        ("""
         rules: [{ id: a, kind: increasing, cvars: [lo, lo] }]
         """, "duplicates"),
        ("""
         rules: [{ id: a, kind: increasing, cvars: [lo] }]
         """, "schema validation"),
        # duplicate ids
        ("""
         rules:
           - { id: a, kind: increasing, cvars: [lo, hi] }
           - { id: a, kind: increasing, cvars: [lo, hi] }
         """, "duplicate rule id 'a'"),
    ])
    def test_rejections(self, tmp_path: Path, block: str, match: str) -> None:
        with pytest.raises(CvarDatabaseError, match=match):
            _load(tmp_path, block)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
class TestConflictRule:
    def test_fires_when_all_conditions_hold(self) -> None:
        assert check_rules({"fps": 40, "lag": "0"}, _CVARS, [_CONFLICT]) == [
            "fps 40 without lag (0)",
        ]

    def test_silent_when_one_condition_fails(self) -> None:
        assert check_rules({"fps": 39, "lag": 0}, _CVARS, [_CONFLICT]) == []
        assert check_rules({"fps": 40, "lag": 1}, _CVARS, [_CONFLICT]) == []

    def test_missing_cvar_means_silent(self) -> None:
        # v0.1.0 behaviour: g_antilag absent -> no warning.
        assert check_rules({"fps": 125}, _CVARS, [_CONFLICT]) == []

    def test_garbage_value_does_not_crash(self) -> None:
        # v0.1.0 crashed on int("abc") here; now the condition just
        # doesn't hold (the type check reports the bad value).
        assert check_rules({"fps": "abc", "lag": 0}, _CVARS, [_CONFLICT]) == []

    @pytest.mark.parametrize(("op", "value", "expected"), [
        ("==", 40, True), ("!=", 40, False), ("<", 41, True),
        ("<=", 40, True), (">", 40, False), (">=", 40, True),
    ])
    def test_operators(self, op: str, value: int, expected: bool) -> None:
        cond = {"cvar": "fps", "op": op, "value": value}
        assert condition_holds(cond, {"fps": "40"}, _CVARS) is expected


class TestIncreasingRule:
    def test_ordered_values_are_clean(self) -> None:
        values = {"lo": 1.0, "mid": "2.5", "hi": 3}
        assert check_rules(values, _CVARS, [_INCREASING]) == []

    def test_each_bad_pair_reported_once(self) -> None:
        values = {"lo": 5.0, "mid": 2.0, "hi": 1.0}
        assert check_rules(values, _CVARS, [_INCREASING]) == [
            "mid (2.0) must be greater than lo (5.0)",
            "hi (1.0) must be greater than mid (2.0)",
        ]

    def test_equal_values_violate_strict_order(self) -> None:
        assert len(check_rules({"lo": 2, "mid": 2}, _CVARS, [_INCREASING])) == 1

    def test_missing_cvar_compares_neighbours(self) -> None:
        # "mid" absent: lo is compared with hi directly.
        assert check_rules({"lo": 9, "hi": 3}, _CVARS, [_INCREASING]) == [
            "hi (3) must be greater than lo (9)",
        ]

    def test_garbage_value_is_skipped(self) -> None:
        assert check_rules({"lo": 1, "mid": "x", "hi": 3}, _CVARS, [_INCREASING]) == []


# ---------------------------------------------------------------------------
# Bundled rules + validator / CLI wiring
# ---------------------------------------------------------------------------
class TestBundledRules:
    def test_bundled_rule_ids(self) -> None:
        db = load_cvar_database(default_database_path())
        assert [r.id for r in db.rules] == [
            "high-fps-without-antilag", "vg-fun-falldmg-delta-order",
            "cup-without-cvarrules", "cup-without-wh-active",
        ]

    def test_fps_rule_message_unchanged_from_v010(self) -> None:
        # g_customConfig "": keep the 0.10.1 defaultpublic warning out.
        assert m.validate({"sv_fps": 40, "g_antilag": 0, "g_customConfig": ""}) == [
            "sv_fps>=40 without g_antilag=1 is unusual for high-tickrate play",
        ]

    def test_bundled_falldmg_defaults_are_ordered(self) -> None:
        values = {n: meta["default"] for n, meta in m.CVARS.items()
                  if n.startswith("vg_fun_falldmg_delta_")}
        values["vg_fun"] = 1
        assert m.validate(values) == []

    def test_falldmg_order_violation(self) -> None:
        issues = m.validate({
            "vg_fun": 1,
            "vg_fun_falldmg_delta_15": 48.0,
            "vg_fun_falldmg_delta_25": 40.0,
        })
        assert issues == [
            "falldamage thresholds out of order: vg_fun_falldmg_delta_25 (40.0) "
            "must be greater than vg_fun_falldmg_delta_15 (48.0); "
            "keep short < 10 < 15 < 25 < 50 < die",
        ]

    def test_validator_defaults_to_bundled_rules(self) -> None:
        # Two-argument call (v0.2.0 signature) still applies the rules.
        assert validate({"sv_fps": 40, "g_antilag": 0}, m.CVARS) != []

    def test_empty_rule_list_disables_rules(self) -> None:
        assert validate({"sv_fps": 40, "g_antilag": 0, "g_customConfig": ""}, m.CVARS, []) == []

    def test_cli_validate_reports_rule(self, tmp_path: Path, capsys) -> None:
        cfg = tmp_path / "server.cfg"
        cfg.write_text(
            'seta vg_fun "1"\n'
            'seta vg_fun_falldmg_delta_short "50"\n'
            'seta vg_fun_falldmg_delta_10 "38.75"\n',
            encoding="utf-8",
        )
        assert cli.main(["validate", str(cfg)]) == cli.EXIT_VALIDATION
        assert "falldamage thresholds out of order" in capsys.readouterr().out
