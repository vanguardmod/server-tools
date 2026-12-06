# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for issue severities (``error`` / ``warning``).

Covers the ``Issue`` type and helpers (``core.issues``), the severity
each validator check assigns, per-rule ``severity:`` in cvars.yaml
(defaults per kind + override + schema rejection), the CLI exit codes
and output of ``validate`` / ``generate`` incl. ``--warnings-as-errors``
and the JSON report, and the GUI status renderer.
"""
from __future__ import annotations

import copy
import json
import pickle
import textwrap
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder import cli
from vanguard_config_builder.core.cvar_database import (
    DEFAULT_RULE_SEVERITY,
    CvarDatabaseError,
    load_cvar_database,
)
from vanguard_config_builder.core.issues import (
    Issue,
    errors_only,
    is_failure,
    severity_of,
    sort_by_severity,
    summarize,
    warnings_only,
)
from vanguard_config_builder.core.rules import check_rules, rule_severity
from vanguard_config_builder.core.validator import validate

# A cfg whose only problem is a warning: g_warmup is set although its
# prerequisite g_doWarmup is 0 (unmet ``requires``).
_WARNING_ONLY_CFG = 'seta g_doWarmup "0"\nseta g_warmup "30"\n'
# A cfg with an error (out of range) and a warning (unknown cvar).
# g_customConfig "": keep the 0.10.1 defaultpublic warning out of the mix.
_MIXED_CFG = 'seta sv_fps "9999"\nseta totally_unknown "1"\nset g_customConfig ""\n'


def _severities(issues: list[str]) -> list[str]:
    """Severity of every issue, in order — compact assertions."""
    return [severity_of(i) for i in issues]


# ---------------------------------------------------------------------------
# Issue type + helpers
# ---------------------------------------------------------------------------
class TestIssueType:
    def test_issue_is_its_message(self) -> None:
        # Backward compatibility: pre-severity callers compare, search
        # and join issues as plain strings.
        issue = Issue("boom", "warning")
        assert issue == "boom"
        assert "oo" in issue
        assert "\n".join([issue, Issue("x")]) == "boom\nx"
        assert issue.message == "boom" and type(issue.message) is str

    def test_default_severity_is_error(self) -> None:
        # Fail loud: an unclassified issue must not slip through CI.
        assert Issue("x").severity == "error"
        assert Issue("x").is_error

    def test_unknown_severity_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown severity"):
            Issue("x", "fatal")  # type: ignore[arg-type]

    def test_copy_and_pickle_keep_severity(self) -> None:
        issue = Issue("x", "warning")
        assert copy.copy(issue).severity == "warning"
        assert copy.deepcopy(issue).severity == "warning"
        assert pickle.loads(pickle.dumps(issue)).severity == "warning"

    def test_repr_and_dict(self) -> None:
        issue = Issue("x", "warning")
        assert repr(issue) == "Issue('x', 'warning')"
        assert issue.to_dict() == {"severity": "warning", "message": "x"}

    def test_plain_strings_count_as_errors(self) -> None:
        assert severity_of("legacy") == "error"
        assert is_failure(["legacy"])

    def test_filters_sort_and_summary(self) -> None:
        w1, e1, w2 = Issue("w1", "warning"), Issue("e1"), Issue("w2", "warning")
        issues = [w1, e1, w2]
        assert errors_only(issues) == [e1]
        assert warnings_only(issues) == [w1, w2]
        # Errors first, stable within a group.
        assert sort_by_severity(issues) == [e1, w1, w2]
        assert summarize(issues) == "1 error, 2 warnings"
        assert summarize([]) == "0 errors, 0 warnings"
        assert summarize([w1]) == "0 errors, 1 warning"

    def test_is_failure(self) -> None:
        warn = [Issue("w", "warning")]
        assert not is_failure([])
        assert not is_failure(warn)
        assert is_failure(warn, warnings_as_errors=True)
        assert is_failure([Issue("e")])


# ---------------------------------------------------------------------------
# Which check produces which severity
# ---------------------------------------------------------------------------
class TestValidatorSeverities:
    @pytest.mark.parametrize("values", [
        {"sv_fps": 9999},              # int out of range
        {"sv_fps": "abc"},             # not an integer
        {"g_antilag": 2},              # bool not 0/1
        {"vg_fun_falldmg_delta_10": "x"},  # float unparseable
    ])
    def test_type_and_range_problems_are_errors(self, values) -> None:
        # g_customConfig "": keep the 0.10.1 defaultpublic warning out.
        issues = validate({**values, "g_customConfig": ""}, m.CVARS, [])
        assert issues and _severities(issues) == ["error"] * len(issues)

    def test_enum_option_violation_is_error(self) -> None:
        enum_name = next(
            n for n, meta in m.CVARS.items() if meta["type"] == "enum"
        )
        issues = validate({enum_name: "no-such-option"}, m.CVARS, [])
        assert _severities(issues) == ["error"]

    def test_unknown_cvar_is_warning(self) -> None:
        issues = validate({"totally_unknown": 1}, m.CVARS, [])
        assert issues == ["unknown cvar: totally_unknown"]
        assert _severities(issues) == ["warning"]

    def test_unmet_requirement_is_warning(self) -> None:
        issues = validate({"g_doWarmup": 0, "g_warmup": 30}, m.CVARS, [])
        assert issues and _severities(issues) == ["warning"]

    def test_deprecated_cvar_is_warning(self) -> None:
        cvars = {"old": {"type": "int", "default": 0, "range": None,
                         "deprecated": True}}
        issues = validate({"old": 5}, cvars, [])
        assert _severities(issues) == ["warning"]

    def test_bundled_conflict_rule_is_warning(self) -> None:
        issues = validate({"sv_fps": 40, "g_antilag": 0, "g_customConfig": ""}, m.CVARS)
        assert _severities(issues) == ["warning"]

    def test_bundled_increasing_rule_is_error(self) -> None:
        # Out-of-order falldamage thresholds make a damage band
        # unreachable — broken game behaviour, hence error.
        issues = validate(
            {"vg_fun": 1, "vg_fun_falldmg_delta_short": 50,
             "vg_fun_falldmg_delta_10": 38.75},
            m.CVARS,
        )
        assert issues and _severities(issues) == ["error"]


# ---------------------------------------------------------------------------
# Rule severity: defaults, override, schema
# ---------------------------------------------------------------------------
_DB = """\
schema_version: 1
categories:
  - {{ id: c, label: "C", order: 1 }}
cvars:
  fps: {{ type: int, default: 20, range: [20, 125], category: c, description: "fps" }}
  lo:  {{ type: float, default: 1.0, category: c, description: "lo" }}
  hi:  {{ type: float, default: 2.0, category: c, description: "hi" }}
{rules}
"""


def _load(tmp_path: Path, rules_block: str):
    """Load a tiny database with *rules_block* as its ``rules:``."""
    path = tmp_path / "cvars.yaml"
    path.write_text(_DB.format(rules=textwrap.dedent(rules_block)),
                    encoding="utf-8")
    return load_cvar_database(path)


class TestRuleSeverity:
    def test_defaults_per_kind(self, tmp_path: Path) -> None:
        db = _load(tmp_path, """
            rules:
              - { id: a, kind: conflict, when: [{ cvar: fps, op: ">=", value: 40 }], message: "m" }
              - { id: b, kind: increasing, cvars: [lo, hi] }
        """)
        assert [r.severity for r in db.rules] == ["warning", "error"]
        assert DEFAULT_RULE_SEVERITY == {"conflict": "warning",
                                         "increasing": "error"}

    def test_override_per_rule(self, tmp_path: Path) -> None:
        db = _load(tmp_path, """
            rules:
              - { id: a, kind: conflict, severity: error, when: [{ cvar: fps, op: ">=", value: 40 }], message: "fps {fps}" }
              - { id: b, kind: increasing, severity: warning, cvars: [lo, hi] }
        """)
        issues = check_rules({"fps": 50, "lo": 3.0, "hi": 1.0},
                             db.as_legacy_dict(), db.as_legacy_rules())
        assert issues == ["fps 50", "hi (1.0) must be greater than lo (3.0)"]
        assert _severities(issues) == ["error", "warning"]

    def test_invalid_severity_rejected(self, tmp_path: Path) -> None:
        with pytest.raises(CvarDatabaseError, match="severity"):
            _load(tmp_path, """
                rules:
                  - { id: b, kind: increasing, severity: fatal, cvars: [lo, hi] }
            """)

    def test_hand_built_dicts_fall_back_to_kind_default(self) -> None:
        # Scripts/tests build rule dicts without ``severity`` (or None).
        assert rule_severity({"kind": "conflict"}) == "warning"
        assert rule_severity({"kind": "increasing", "severity": None}) == "error"
        assert rule_severity({"kind": "conflict", "severity": "error"}) == "error"

    def test_bundled_rules_have_expected_severity(self) -> None:
        by_id = {r["id"]: r["severity"] for r in m.RULES}
        assert by_id["high-fps-without-antilag"] == "warning"
        assert by_id["vg-fun-falldmg-delta-order"] == "error"
        assert by_id["cup-without-cvarrules"] == "warning"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
class TestCliValidate:
    def _write(self, tmp_path: Path, text: str) -> Path:
        cfg = tmp_path / "server.cfg"
        cfg.write_text(text, encoding="utf-8")
        return cfg

    def test_warnings_only_exits_zero_and_prints(self, tmp_path, capsys) -> None:
        cfg = self._write(tmp_path, _WARNING_ONLY_CFG)
        assert cli.main(["validate", str(cfg)]) == cli.EXIT_SUCCESS
        out = capsys.readouterr().out
        assert "OK with warnings" in out
        assert "0 errors, 1 warning" in out
        assert "  - [warning] " in out

    def test_warnings_as_errors_fails(self, tmp_path, capsys) -> None:
        cfg = self._write(tmp_path, _WARNING_ONLY_CFG)
        rc = cli.main(["validate", str(cfg), "--warnings-as-errors"])
        assert rc == cli.EXIT_VALIDATION
        assert "FAILED" in capsys.readouterr().out

    def test_errors_fail_and_are_listed_first(self, tmp_path, capsys) -> None:
        # The warning comes first in the cfg; the text output must
        # still list the error first.
        cfg = self._write(tmp_path,
                          'seta totally_unknown "1"\nseta sv_fps "9999"\n')
        assert cli.main(["validate", str(cfg)]) == cli.EXIT_VALIDATION
        lines = [ln for ln in capsys.readouterr().out.splitlines()
                 if ln.startswith("  - ")]
        assert lines[0].startswith("  - [error] sv_fps")
        assert lines[1] == "  - [warning] unknown cvar: totally_unknown"

    def test_json_report(self, tmp_path, capsys) -> None:
        cfg = self._write(tmp_path, _MIXED_CFG)
        rc = cli.main(["validate", str(cfg), "--format", "json"])
        report = json.loads(capsys.readouterr().out)
        assert rc == cli.EXIT_VALIDATION
        assert report["valid"] is False
        assert report["error_count"] == 1
        assert report["warning_count"] == 1
        assert report["warnings_as_errors"] is False
        # Config order is kept in JSON (no sorting).
        assert [i["severity"] for i in report["issues"]] == ["error", "warning"]
        assert report["issues"][1] == {
            "severity": "warning", "message": "unknown cvar: totally_unknown",
        }

    def test_json_valid_mirrors_exit_code(self, tmp_path, capsys) -> None:
        cfg = self._write(tmp_path, _WARNING_ONLY_CFG)
        assert cli.main(["validate", str(cfg), "--format", "json"]) == 0
        assert json.loads(capsys.readouterr().out)["valid"] is True
        assert cli.main(["validate", str(cfg), "--format", "json",
                         "--warnings-as-errors"]) == cli.EXIT_VALIDATION
        report = json.loads(capsys.readouterr().out)
        assert report["valid"] is False
        assert report["warnings_as_errors"] is True


class TestCliGenerate:
    """``generate`` resolves bundled profiles; inject issues via a profile.

    The bundled profiles are clean, so the tests patch ``cli.validate``
    to return a chosen issue list — the point is the exit-code policy,
    not the validator (covered above).
    """

    @pytest.fixture
    def fake_issues(self, monkeypatch):
        """Make ``cli.validate`` return whatever the test assigns."""
        box: dict[str, list[Issue]] = {"issues": []}
        monkeypatch.setattr(cli, "validate", lambda *a, **k: box["issues"])
        return box

    def test_warnings_do_not_block_write(self, tmp_path, capsys, fake_issues) -> None:
        fake_issues["issues"] = [Issue("just a hint", "warning")]
        out = tmp_path / "server.cfg"
        rc = cli.main(["generate", "--profile", "cup", "-o", str(out)])
        assert rc == cli.EXIT_SUCCESS
        assert out.is_file()
        err = capsys.readouterr().err
        assert "  - [warning] just a hint" in err

    def test_warnings_as_errors_blocks_write(self, tmp_path, capsys, fake_issues) -> None:
        fake_issues["issues"] = [Issue("just a hint", "warning")]
        out = tmp_path / "server.cfg"
        rc = cli.main(["generate", "--profile", "cup", "-o", str(out),
                       "--warnings-as-errors"])
        assert rc == cli.EXIT_VALIDATION
        assert not out.exists()

    def test_errors_block_write(self, tmp_path, capsys, fake_issues) -> None:
        fake_issues["issues"] = [Issue("broken")]
        out = tmp_path / "server.cfg"
        rc = cli.main(["generate", "--profile", "cup", "-o", str(out)])
        assert rc == cli.EXIT_VALIDATION
        assert not out.exists()
        assert "  - [error] broken" in capsys.readouterr().err

    def test_no_strict_writes_despite_errors(self, tmp_path, fake_issues) -> None:
        fake_issues["issues"] = [Issue("broken")]
        out = tmp_path / "server.cfg"
        rc = cli.main(["generate", "--profile", "cup", "-o", str(out),
                       "--no-strict"])
        assert rc == cli.EXIT_SUCCESS
        assert out.is_file()


# ---------------------------------------------------------------------------
# GUI status panel (pure formatter; widgets are not needed)
# ---------------------------------------------------------------------------
class TestGuiStatus:
    def test_clean(self) -> None:
        from vanguard_config_builder.gui.cfg_preview import format_status
        assert format_status([]) == ("Validation", [("✓ No issues found", "ok")])

    def test_counts_order_and_tags(self) -> None:
        from vanguard_config_builder.gui.cfg_preview import format_status
        title, lines = format_status(
            [Issue("hint", "warning"), Issue("broken"), Issue("hint2", "warning")],
        )
        assert title == "Validation — 1 error, 2 warnings"
        assert lines == [
            ("• error: broken", "error"),
            ("• warning: hint", "warning"),
            ("• warning: hint2", "warning"),
        ]

    def test_colours_reuse_existing_palette(self) -> None:
        from vanguard_config_builder.gui.cfg_preview import SEVERITY_COLORS
        from vanguard_config_builder.gui.section_panels import (
            DEPRECATED_COLOR,
            HINT_COLOR_UNMET,
        )
        assert SEVERITY_COLORS == {"error": DEPRECATED_COLOR,
                                   "warning": HINT_COLOR_UNMET}
