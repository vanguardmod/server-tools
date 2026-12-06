# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""English/German translations: completeness, consistency, behaviour.

The completeness tests are the safety net that keeps the tool
bilingual: **every user-visible string needs EN + DE**. They fail when

* a ``_("...")`` / ``N_("...")`` literal anywhere in the package has no
  entry in ``data/locale/de.yaml``;
* a text in ``cvars.yaml`` (category label, cvar description, enum
  option / bitmask flag / zero label, ``requires`` or rule message,
  not-configurable reason) or in a profile YAML (name, description) has
  no German entry — so a new cvar (e.g. the next Fun-mode batch) cannot
  be merged English-only;
* an English text was edited but the German entry still has the old
  key (shows up as "missing" + "stale");
* the German text drops or renames a ``{placeholder}``;
* a GUI widget gets a bare string literal as ``text=`` / ``label=`` /
  ``title=`` instead of going through ``_()``.

The fix for a failure is always: add/update the entry in
``src/vanguard_config_builder/data/locale/de.yaml`` (English text as
key, German text as value).
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
import yaml

import vanguard_config_builder as m
from vanguard_config_builder import cli, i18n
from vanguard_config_builder.core.issues import Issue, summarize
from vanguard_config_builder.gui.cfg_preview import format_status
from vanguard_config_builder.gui.tooltip import format_cvar_tooltip

PKG = Path(m.__file__).resolve().parent
DATA = PKG / "data"

# Placeholders like {cvar} / {higher_value}; "{{" escapes are not used.
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")

# GUI keyword arguments that put text on screen.
_TEXT_KWARGS = {"text", "label", "title"}


# ---------------------------------------------------------------------------
# Collectors (shared by the tests below)
# ---------------------------------------------------------------------------
def code_strings() -> dict[str, str]:
    """Every literal passed to ``_()`` / ``N_()`` in the package.

    Returns:
        text -> "file:line" of its first use (for error messages).
    """
    found: dict[str, str] = {}
    for path in sorted(PKG.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ("_", "N_")
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                found.setdefault(node.args[0].value, f"{path.relative_to(PKG)}:{node.lineno}")
    return found


# Go port (0.10): config-builder/**/*.go next to the Python package. Its
# translated literals share data/locale/de.yaml with the Python code, so
# they take part in the completeness *and* the stale check: a Go-only
# string needs a German entry, and an entry only Go uses is not stale.
GO_ROOT = PKG.parent.parent  # config-builder/ (src/vanguard_config_builder -> ..)
# A call i18n.T(...) / i18n.N(...) or a package-local tr(...) helper whose
# first argument is one string literal or literals joined with "+"
# (interpreted "..." or raw `...`), across line breaks.
_GO_LIT = r'(?:"(?:[^"\\\n]|\\.)*"|`[^`]*`)'
_GO_CALL = re.compile(
    r"(?<![\w.])(?:i18n\.T|i18n\.N|tr)\(\s*(" + _GO_LIT + r"(?:\s*\+\s*" + _GO_LIT + r")*)\s*[,)]",
)
_GO_PIECE = re.compile(_GO_LIT)


def _go_literal(piece: str) -> str:
    """Value of one Go string literal (raw or interpreted)."""
    if piece.startswith("`"):
        return piece[1:-1]
    # Go's interpreted-string escapes used here (\n, \t, \", \\, \uXXXX)
    # mean the same in a Python string literal.
    return ast.literal_eval(piece)


def go_strings() -> dict[str, str]:
    """Every literal the Go port passes to i18n.T / i18n.N / tr.

    Test files are skipped: they may pass English on purpose.
    """
    found: dict[str, str] = {}
    for path in sorted(GO_ROOT.rglob("*.go")):
        if path.name.endswith("_test.go"):
            continue
        # Blank out full-line comments (doc comments quote example calls
        # like i18n.T("...")); keeping the line breaks keeps line numbers.
        text = re.sub(r"(?m)^[ \t]*//.*$", "", path.read_text(encoding="utf-8"))
        for match in _GO_CALL.finditer(text):
            value = "".join(_go_literal(p) for p in _GO_PIECE.findall(match.group(1)))
            line = text.count("\n", 0, match.start()) + 1
            found.setdefault(value, f"{path.relative_to(GO_ROOT)}:{line}")
    return found


def test_go_scanner_finds_go_strings() -> None:
    # Guard against the regex silently matching nothing (it would turn
    # both Go checks into no-ops): the Go CLI translates these.
    found = go_strings()
    assert "error: {message}" in found
    assert "{n} warnings" in found
    # A "+"-joined literal is collected as one text.
    assert ("Language of messages and help: en or de (default: VGM_LANG, "
            "the saved GUI choice, then the OS locale)") in found


def test_every_go_string_has_german() -> None:
    de = german()
    missing = {t: w for t, w in go_strings().items() if t not in de}
    assert not missing, (
        "Go strings without German translation (add them to data/locale/de.yaml):\n"
        + "\n".join(f"  {w}: {t!r}" for t, w in missing.items())
    )


def catalogue_strings() -> dict[str, str]:
    """Every user-visible text in cvars.yaml and the profile YAMLs.

    Read from the raw YAML (not the pydantic model) so the collector
    does not depend on how the loader reshapes things.

    Returns:
        text -> where it comes from (for error messages).
    """
    found: dict[str, str] = {}

    def add(text: str | None, where: str) -> None:
        if text:
            found.setdefault(text, where)

    db = yaml.safe_load((DATA / "cvars.yaml").read_text(encoding="utf-8"))
    for cat in db["categories"]:
        add(cat["label"], f"category {cat['id']}")
    for name, cvar in db["cvars"].items():
        add(cvar["description"], f"cvar {name} description")
        for opt in cvar.get("options") or []:
            add(opt["label"], f"cvar {name} option {opt['value']}")
        for flag in cvar.get("flags") or []:
            add(flag["label"], f"cvar {name} flag {flag['value']}")
        add(cvar.get("zero_label"), f"cvar {name} zero_label")
        for req in cvar.get("requires") or []:
            add(req.get("message"), f"cvar {name} requires message")
    for rule in db.get("rules") or []:
        add(rule.get("message"), f"rule {rule['id']} message")
    for name, reason in (db.get("not_configurable") or {}).items():
        add(reason, f"not_configurable {name}")
    for path in sorted((DATA / "profiles").glob("*.yaml")):
        prof = yaml.safe_load(path.read_text(encoding="utf-8"))
        add(prof.get("profile_name"), f"profile {path.name} name")
        add(prof.get("description"), f"profile {path.name} description")
    return found


def german() -> dict[str, str]:
    """The German catalogue as loaded by the app."""
    i18n.load_catalogue.cache_clear()
    return i18n.load_catalogue("de")


# ---------------------------------------------------------------------------
# Completeness / consistency
# ---------------------------------------------------------------------------
def test_every_ui_string_has_german() -> None:
    de = german()
    missing = {t: w for t, w in code_strings().items() if t not in de}
    assert not missing, (
        "UI strings without German translation (add them to data/locale/de.yaml):\n"
        + "\n".join(f"  {w}: {t!r}" for t, w in missing.items())
    )


def test_every_catalogue_text_has_german() -> None:
    de = german()
    missing = {t: w for t, w in catalogue_strings().items() if t not in de}
    assert not missing, (
        "cvars.yaml / profile texts without German translation "
        "(add them to data/locale/de.yaml):\n"
        + "\n".join(f"  {w}: {t!r}" for t, w in missing.items())
    )


def test_no_stale_german_entries() -> None:
    # An entry nobody uses any more is usually an English text that was
    # edited (the German then hangs on the old key). Removing it keeps
    # the catalogue honest.
    used = set(code_strings()) | set(catalogue_strings()) | set(go_strings())
    stale = sorted(set(german()) - used)
    assert not stale, "unused entries in data/locale/de.yaml:\n" + "\n".join(
        f"  {t!r}" for t in stale
    )


def test_german_placeholders_match() -> None:
    bad = {
        en: de for en, de in german().items()
        if sorted(_PLACEHOLDER.findall(en)) != sorted(_PLACEHOLDER.findall(de))
    }
    assert not bad, "placeholder mismatch:\n" + "\n".join(
        f"  {en!r}\n    -> {de!r}" for en, de in bad.items()
    )


def test_german_entries_not_empty() -> None:
    assert all(v.strip() for v in german().values())


def test_credit_line_is_never_translated() -> None:
    # Owner decision: "Created by wahke" is shown verbatim in every
    # language (lowercase handle).
    from vanguard_config_builder.gui import about

    assert "Created by wahke" not in german()
    i18n.set_language("de")
    assert about.CREDIT_LINE == "Created by wahke"


def test_gui_has_no_untranslated_literals() -> None:
    """Widget texts must go through _() (or be a named constant)."""
    offenders: list[str] = []
    for path in sorted((PKG / "gui").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if (
                    kw.arg in _TEXT_KWARGS
                    and isinstance(kw.value, ast.Constant)
                    and isinstance(kw.value.value, str)
                    and re.search(r"[A-Za-z]", kw.value.value)
                ):
                    offenders.append(f"{path.name}:{node.lineno} {kw.arg}={kw.value.value!r}")
    assert not offenders, "wrap these in _():\n" + "\n".join(offenders)


# ---------------------------------------------------------------------------
# Lookup behaviour
# ---------------------------------------------------------------------------
def test_default_language_is_english() -> None:
    assert i18n.get_language() == "en"
    assert i18n._("Quick Profile") == "Quick Profile"


def test_german_lookup_and_fallback() -> None:
    i18n.set_language("de")
    assert i18n._("Quick Profile") == "Schnellprofil"
    # Unknown text (e.g. from a user-edited cvars.yaml) falls back.
    assert i18n._("no such text 123") == "no such text 123"
    assert i18n._("") == ""


def test_set_language_normalises() -> None:
    assert i18n.set_language("de_DE.UTF-8") == "de"
    assert i18n.set_language("fr") == "en"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("de", "de"), ("DE", "de"), ("de_AT.UTF-8", "de"), ("de-CH", "de"),
        ("German_Germany", "de"), ("en_US", "en"), ("English_United States", "en"),
        ("fr_FR", None), ("C", None), ("", None), (None, None),
    ],
)
def test_normalize_language(value: str | None, expected: str | None) -> None:
    assert i18n.normalize_language(value) == expected


def test_detect_os_language_from_env() -> None:
    assert i18n.detect_os_language({"LANG": "de_DE.UTF-8"}) == "de"
    assert i18n.detect_os_language({"LANGUAGE": "de:en", "LANG": "en_US"}) == "de"
    assert i18n.detect_os_language({"LC_ALL": "en_GB.UTF-8", "LANG": "de_DE"}) == "en"
    # Any other set locale means English, not "keep looking".
    assert i18n.detect_os_language({"LANG": "fr_FR.UTF-8"}) == "en"


def test_resolve_language_priority() -> None:
    env = {"LANG": "de_DE.UTF-8"}
    # OS locale only.
    assert i18n.resolve_language(None, env, {}) == "de"
    # Saved choice beats the OS.
    assert i18n.resolve_language(None, env, {"language": "en"}) == "en"
    # VGM_LANG beats the saved choice.
    assert i18n.resolve_language(None, {**env, "VGM_LANG": "de"}, {"language": "en"}) == "de"
    # --lang beats everything.
    assert i18n.resolve_language("en", {**env, "VGM_LANG": "de"}, {"language": "de"}) == "en"
    # Garbage in VGM_LANG / settings is ignored.
    assert i18n.resolve_language(None, {"VGM_LANG": "xx", "LANG": "C"}, {"language": 5}) == "en"


def test_settings_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "settings.json"
    assert i18n.load_settings(path) == {}
    path.parent.mkdir()
    path.write_text(json.dumps({"other": 1}), encoding="utf-8")
    assert i18n.save_language("de", path) is True
    # Other keys survive.
    assert i18n.load_settings(path) == {"other": 1, "language": "de"}
    # Corrupt file -> treated as empty, never raises.
    path.write_text("{not json", encoding="utf-8")
    assert i18n.load_settings(path) == {}


def test_settings_path_follows_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    path = i18n.settings_path({"XDG_CONFIG_HOME": str(tmp_path)})
    assert path == tmp_path / "vanguard-config-builder" / "settings.json"


# ---------------------------------------------------------------------------
# Translated output of the real code paths
# ---------------------------------------------------------------------------
def test_validator_messages_in_german() -> None:
    i18n.set_language("de")
    issues = m.validate({"sv_fps": 9999, "nonsense_cvar": 1})
    text = "\n".join(issues)
    assert "sv_fps" in text and "außerhalb des Bereichs" in text
    assert "unbekannte Cvar: nonsense_cvar" in text


def test_summary_in_german() -> None:
    i18n.set_language("de")
    issues = [Issue("a", "error"), Issue("b", "warning"), Issue("c", "warning")]
    assert summarize(issues) == "1 Fehler, 2 Warnungen"
    title, lines = format_status(issues)
    assert title.startswith("Validierung")
    assert lines[0][0].startswith("• Fehler:")


def test_tooltip_in_german() -> None:
    i18n.set_language("de")
    tip = format_cvar_tooltip("sv_hostname", m.CVARS["sv_hostname"])
    assert "Standard: ETLHost" in tip
    assert "Serverbrowser" in tip


def test_cfg_output_stays_english() -> None:
    # Server files are shared across communities: the generated cfg
    # (incl. its comments) never changes with the UI language.
    values = {"sv_hostname": "x"}
    english = m.generate_cfg(values)
    i18n.set_language("de")
    assert m.generate_cfg(values) == english


def test_cli_lang_flag(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    cfg = tmp_path / "server.cfg"
    cfg.write_text('set sv_fps "20"\n', encoding="utf-8")
    assert cli.main(["--lang", "de", "validate", str(cfg)]) == 0
    assert "OK (1 Cvars)" in capsys.readouterr().out
    # --lang also works after the subcommand.
    assert cli.main(["validate", str(cfg), "--lang", "en"]) == 0
    assert "OK (1 cvars)" in capsys.readouterr().out


def test_cli_env_var(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = tmp_path / "server.cfg"
    cfg.write_text('set sv_fps "20"\n', encoding="utf-8")
    monkeypatch.setenv("VGM_LANG", "de")
    assert cli.main(["validate", str(cfg)]) == 0
    assert "OK (1 Cvars)" in capsys.readouterr().out


def test_cli_help_in_german(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--lang", "de", "--help"])
    assert "Ohne Unterbefehl" in capsys.readouterr().out
