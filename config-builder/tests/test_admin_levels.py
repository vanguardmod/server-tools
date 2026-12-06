# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Admin system support (0.7): levels file model, admin cvars, CLI.

The expectations come from the mod's own code and docs, not from this
tool's implementation: permission table and default levels from
``vg_admin_perms[]`` / ``vg_AdminDB_DefaultLevels`` in
``src/game/g_vg_admin_core.c`` and docs/ADMIN.md, cvar defaults from
``src/game/g_cvars.c``. If the mod changes one of them, these tests
are the place that has to change with it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder import cli
from vanguard_config_builder.core.admin_levels import (
    PERMISSION_LABELS,
    PERMISSION_NAMES,
    PERMISSIONS,
    VERSION_LINE,
    AdminLevel,
    canonical_flags,
    check_file,
    db_file_name,
    default_levels,
    duration_seconds,
    format_greeting,
    history_duration_ok,
    letters_of,
    parse_levels,
    resolve_permissions,
    safe_file_name,
    validate_levels,
    write_levels,
)
from vanguard_config_builder.core.issues import errors_only, warnings_only
from vanguard_config_builder.gui.admin_levels_page import levels_file_name

# What "*" grants: everything but immune and (mod v0.16.0) leveledit.
ALL_BUT_IMMUNE = set(PERMISSION_NAMES) - {"immune", "leveledit"}


# ---------------------------------------------------------------------------
# Permission table
# ---------------------------------------------------------------------------
def test_permission_table_matches_the_mod() -> None:
    # docs/ADMIN.md "Permission names and letters", in vg_admin_perms order;
    # finger/seen/adminchat/report are admin phase 2 (vanguard#54).
    assert PERMISSIONS == (
        ("help", "h"), ("admintest", "a"), ("time", "t"), ("listplayers", "i"),
        ("kick", "k"), ("ban", "b"), ("permban", "P"), ("unban", "u"),
        ("showbans", "B"), ("mute", "m"), ("warn", "w"), ("put", "p"),
        ("spec999", "S"), ("setlevel", "s"), ("levlist", "l"), ("readconfig", "G"),
        ("lock", "K"), ("shuffle", "f"), ("swap", "W"), ("restart", "r"),
        ("map", "M"), ("nextmap", "n"), ("cancelvote", "c"), ("passvote", "V"),
        ("rename", "R"), ("finger", "F"), ("seen", "E"), ("adminchat", "A"),
        ("report", "T"),
        # mod v0.13.0 fun commands
        ("slap", "x"), ("fling", "y"), ("launch", "L"), ("throw", "o"),
        ("pip", "j"), ("pop", "O"), ("burn", "U"), ("lol", "D"),
        # mod v0.14.0 weapon wars / insanity (vanguard#92) and
        # Omni-bot control (vanguard#90), in g_vg_admin_core.c order
        ("war", "X"), ("insanity", "N"),
        ("bot", "I"),
        # mod v0.16.0 server banners and level editor
        ("banner", "d"), ("leveledit", "C"),
        ("immune", "!"),
    )
    letters = [letter for _n, letter in PERMISSIONS]
    assert len(set(letters)) == len(letters)
    assert set(PERMISSION_LABELS) == set(PERMISSION_NAMES)


@pytest.mark.parametrize(("letters", "flags", "expected"), [
    ("ahtik", "", {"admintest", "help", "time", "listplayers", "kick"}),
    # Letters are case-sensitive: b = ban, B = showbans.
    ("bB", "", {"ban", "showbans"}),
    # '*' never includes immune; '-' removes the following letters.
    ("*", "", ALL_BUT_IMMUNE),
    ("*-sG", "", ALL_BUT_IMMUNE - {"setlevel", "readconfig"}),
    ("", "* -setlevel", ALL_BUT_IMMUNE - {"setlevel"}),
    ("", "* immune", set(PERMISSION_NAMES) - {"leveledit"}),
    ("", "* immune leveledit", set(PERMISSION_NAMES)),
    # Names are case-insensitive, commas separate like blanks.
    ("", "KICK,Mute  warn", {"kick", "mute", "warn"}),
    # flags are applied after letters, so they can remove a letter's grant.
    ("k", "-kick ban", {"ban"}),
])
def test_resolve_permissions(letters: str, flags: str, expected: set[str]) -> None:
    perms, unknown = resolve_permissions(letters, flags)
    assert perms == expected
    assert unknown == []


def test_bot_permission_v014() -> None:
    """vanguard#90: "bot" / letter I is known (no "unknown token bot")."""
    assert resolve_permissions("I", "") == ({"bot"}, [])
    assert resolve_permissions("", "bot") == ({"bot"}, [])
    # Granted by "*" (levels 4 and 5 of the defaults) ...
    assert "bot" in resolve_permissions("*", "")[0]
    # ... and by no lower default level.
    for lvl in default_levels():
        if "*" not in lvl.letters and "*" not in lvl.flags:
            assert "bot" not in lvl.permissions(), lvl.level


def test_war_insanity_permissions_v014() -> None:
    """vanguard#92: "war" / X and "insanity" / N, "*" only by default."""
    from vanguard_config_builder.core.admin_levels import PERMISSIONS
    for name, letter in (("war", "X"), ("insanity", "N")):
        assert resolve_permissions(letter, "") == ({name}, [])
        assert resolve_permissions("", name) == ({name}, [])
        assert name in resolve_permissions("*", "")[0]
        for lvl in default_levels():
            if "*" not in lvl.letters and "*" not in lvl.flags:
                assert name not in lvl.permissions(), lvl.level
    # Same order as the mod's table (g_vg_admin_core.c).
    assert [n for n, _l in PERMISSIONS[-6:]] == ["war", "insanity", "bot", "banner", "leveledit", "immune"]


def test_banner_leveledit_permissions_v016() -> None:
    """Mod v0.16.0: "banner" / d is part of "*", "leveledit" / C is not."""
    assert resolve_permissions("d", "") == ({"banner"}, [])
    assert resolve_permissions("C", "") == ({"leveledit"}, [])
    assert resolve_permissions("", "banner leveledit") == ({"banner", "leveledit"}, [])
    assert "banner" in resolve_permissions("*", "")[0]
    assert "leveledit" not in resolve_permissions("*", "")[0]
    assert "leveledit" not in resolve_permissions("", "*")[0]
    # Only the owner level of the defaults may edit levels.
    owners = [lv.level for lv in default_levels() if "leveledit" in lv.permissions()]
    assert owners == [5]


def test_unknown_tokens_are_reported() -> None:
    # "kik" is the misspelt name the docs warn about: as a flag it is
    # unknown, not "kick + listplayers".
    # (Q is an unused letter; x became "slap" in mod v0.13.0.)
    perms, unknown = resolve_permissions("kQ", "kik - map")
    assert perms == {"kick", "map"}
    assert unknown == ["Q", "kik", "-"]


def test_canonical_flags_round_trip() -> None:
    for perms in (set(), {"help"}, ALL_BUT_IMMUNE, set(PERMISSION_NAMES),
                  {"kick", "immune"}):
        assert resolve_permissions("", canonical_flags(perms))[0] == perms
    assert canonical_flags(ALL_BUT_IMMUNE) == "*"
    assert canonical_flags(set(PERMISSION_NAMES)) == "* leveledit immune"
    assert canonical_flags(set(PERMISSION_NAMES) - {"leveledit"}) == "* immune"
    assert canonical_flags(ALL_BUT_IMMUNE | {"leveledit"}) == "* leveledit"
    # Table order, independent of set order.
    assert canonical_flags({"time", "help"}) == "help time"
    assert letters_of({"time", "help", "permban"}) == "htP"


def test_set_permissions_clears_letters() -> None:
    lvl = AdminLevel(2, "Mod", letters="k", flags="mute")
    lvl.set_permissions({"warn"})
    assert (lvl.letters, lvl.flags) == ("", "warn")


# ---------------------------------------------------------------------------
# Default levels
# ---------------------------------------------------------------------------
def test_default_levels_match_the_mod() -> None:
    levels = {lv.level: lv for lv in default_levels()}
    assert [lv.name for lv in default_levels()] == [
        "Guest", "Regular", "Moderator", "Admin", "Senior Admin", "Server Owner",
    ]
    # Phase 2 template (vg_AdminDB_DefaultLevels on feat/admin-phase2):
    # Guest +report, Regular +seen, Moderator +finger +adminchat.
    base = {"help", "admintest", "time", "report"}
    regular = base | {"listplayers", "seen"}
    moderator = regular | {"kick", "mute", "warn", "put", "spec999", "showbans",
                           "finger", "adminchat"}
    assert levels[0].permissions() == base
    assert levels[1].permissions() == regular
    assert levels[2].permissions() == moderator
    assert levels[3].permissions() == moderator | {
        "ban", "unban", "lock", "shuffle", "swap", "restart", "map", "nextmap",
        "cancelvote", "passvote", "rename", "levlist",
    }
    assert levels[4].permissions() == ALL_BUT_IMMUNE
    assert levels[5].permissions() == set(PERMISSION_NAMES)
    assert levels[2].greeting == "^3Moderator ^7[n] ^3has connected"
    assert levels[0].greeting == ""
    assert validate_levels(default_levels()) == []


def test_default_level_flags_are_the_mods_strings() -> None:
    # Token for token as vg_admin_defLevel() writes them (C string
    # literals concatenated), so a file written by the builder is
    # byte-identical to the one the server writes on first start.
    assert [lv.flags for lv in default_levels()] == [
        "help admintest time report",
        "help admintest time report listplayers seen",
        "help admintest time report listplayers seen kick mute warn put spec999 showbans "
        "finger adminchat",
        "help admintest time report listplayers seen kick mute warn put spec999 showbans "
        "finger adminchat "
        "ban unban lock shuffle swap restart map nextmap cancelvote passvote rename levlist",
        "*",
        "* immune leveledit",
    ]


@pytest.mark.parametrize(("letters", "flags", "expected"), [
    # Phase 2 rights by letter (case-sensitive: F finger vs f shuffle,
    # A adminchat vs a admintest, T report vs t time) ...
    ("FEAT", "", {"finger", "seen", "adminchat", "report"}),
    ("fat", "", {"shuffle", "admintest", "time"}),
    # ... and by name, case-insensitive like the mod.
    ("", "Finger SEEN adminchat report", {"finger", "seen", "adminchat", "report"}),
    # '*' includes them (they are not immune), '-' removes them.
    ("*-A", "", ALL_BUT_IMMUNE - {"adminchat"}),
    ("", "* -report -seen", ALL_BUT_IMMUNE - {"report", "seen"}),
])
def test_phase2_permissions(letters: str, flags: str, expected: set[str]) -> None:
    perms, unknown = resolve_permissions(letters, flags)
    assert perms == expected
    assert unknown == []
    assert {"finger", "seen", "adminchat", "report"} <= ALL_BUT_IMMUNE


def test_phase2_permissions_validate_and_round_trip() -> None:
    lvl = AdminLevel(1, "Regular", flags="help report seen")
    assert validate_levels([AdminLevel(0, "Guest"), lvl]) == []
    lvl.set_permissions({"report", "finger", "adminchat"})
    # Canonical order is the mod's table order: finger before adminchat
    # before report.
    assert lvl.flags == "finger adminchat report"
    assert letters_of({"finger", "seen", "adminchat", "report"}) == "FEAT"
    text = write_levels([lvl])
    levels, issues = check_file(text)
    assert errors_only(issues) == []
    assert levels[0].permissions() == {"report", "finger", "adminchat"}


def test_format_greeting() -> None:
    assert format_greeting("^3[l] ^7[n] is here [x]", "Bob", "Admin") == "^3Admin ^7Bob is here [x]"


# ---------------------------------------------------------------------------
# File format
# ---------------------------------------------------------------------------
def test_write_then_parse_round_trip() -> None:
    text = write_levels(default_levels())
    assert text.splitlines()[0] == VERSION_LINE
    levels, issues = check_file(text)
    assert issues == []
    assert levels == default_levels()
    # Writing is stable (sorted by level number).
    assert write_levels(list(reversed(levels))) == text


def test_parse_like_the_mod() -> None:
    text = "\n".join([
        VERSION_LINE,
        "# comment",
        "[Level]",               # section names are case-insensitive
        "  LEVEL = 7  ",         # keys too; values are trimmed
        "name = Clan # Leader",  # no inline comments: '#' is part of the name
        "letters = kb",
        "flags = mute",
        "colour = red",          # unknown key: skipped
        "[future]",              # unknown section: skipped quietly
        "foo = bar",
        "[level]",
        "name = no number",      # dropped: no valid level
        "[level]",
        "level = x",
    ])
    result = parse_levels(text)
    assert result.has_version_line
    assert [(lv.level, lv.name) for lv in result.levels] == [(7, "Clan # Leader")]
    assert result.levels[0].permissions() == {"kick", "ban", "mute"}
    msgs = [str(i) for i in result.issues]
    assert any("unknown key 'colour'" in s for s in msgs)
    assert any("unknown section [future]" in s for s in msgs)
    assert sum("without a valid 'level ='" in s for s in msgs) == 2
    assert any("invalid level number 'x'" in s for s in msgs)


def test_database_sections_in_levels_file_warn() -> None:
    _levels, issues = check_file(VERSION_LINE + "\n[ban]\nnum = 1\n")
    assert any("vg_admin.db" in str(i) for i in warnings_only(issues))


def test_missing_version_line_warns() -> None:
    _levels, issues = check_file("[level]\nlevel = 0\nname = Guest\nflags = help\n")
    assert [str(i) for i in issues] == [
        f"first line is not '{VERSION_LINE}' (the server still loads the file)",
    ]


def test_validation_errors() -> None:
    levels = [
        AdminLevel(1, "A", flags="help kik"),
        AdminLevel(1, "B"),
        AdminLevel(2, "x" * 40),
        AdminLevel(3, 'Say "hi"; bye'),
    ]
    issues = validate_levels(levels)
    errors = [str(i) for i in errors_only(issues)]
    warnings = [str(i) for i in warnings_only(issues)]
    assert any("unknown permission(s): kik" in e for e in errors)
    assert any("used twice" in e for e in errors)
    assert any("name is longer than 39" in e for e in errors)
    assert any("characters the server replaces" in w for w in warnings)
    assert any("no level 0" in w for w in warnings)


def test_too_many_levels() -> None:
    levels = [AdminLevel(i, f"L{i}") for i in range(33)]
    assert any("at most 32" in str(i) for i in errors_only(validate_levels(levels)))


# ---------------------------------------------------------------------------
# Cvar value formats
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("value", "seconds"), [
    ("1d", 86400), ("1h30m", 5400), ("2W", 1209600), ("30s", 30),
    ("perm", 0), ("Permanent", 0), ("0", 0),
    ("7", None), ("m", None), ("0m", None), ("1x", None), ("", None),
    ("1d 2h", None), ("522w", None),  # above the 10-year cap (521w is just below)
])
def test_duration_seconds(value: str, seconds: int | None) -> None:
    assert duration_seconds(value) == seconds


@pytest.mark.parametrize(("value", "ok"), [
    # Everything the plain duration accepts ...
    ("90d", True), ("1h30m", True), ("perm", True), ("Permanent", True), ("0", True),
    # ... plus "off" in any case, but only as the whole value (the mod
    # compares the raw string, no trimming).
    ("off", True), ("Off", True), ("OFF", True),
    (" off", False), ("off1d", False), ("7", False), ("", False), ("522w", False),
])
def test_history_duration_ok(value: str, ok: bool) -> None:
    assert history_duration_ok(value) is ok


@pytest.mark.parametrize(("name", "ok"), [
    ("vg_adminlevels.cfg", True), ("admin/levels.cfg", True), ("vg_admin.db", True),
    ("", False), ("/etc/passwd", False), (".hidden", False), ("a/../b", False),
    ("dir/", False), ("my file.cfg", False), ("qagame.so", False), ("x.PK3", False),
    ("a" * 64, False),
])
def test_safe_file_name(name: str, ok: bool) -> None:
    assert safe_file_name(name) is ok


# vg_progressdb (mod v0.15.0, G_DB_ValidFileName in src/game/g_db.c):
# a plain name ending in .db; stricter than safe_file_name (no "/").
@pytest.mark.parametrize(("name", "ok"), [
    ("vg_progress.db", True), ("server-2.db", True), ("X.DB", True), ("a.db", True),
    ("", False), (".db", False), ("sub/x.db", False), ("../etl.db", False), (".hidden.db", False),
    ("x.sqlite", False), ("my file.db", False), ("a..b.db", False),
    ("a" * 60 + ".db", True), ("a" * 61 + ".db", False),
])
def test_db_file_name(name: str, ok: bool) -> None:
    assert db_file_name(name) is ok


def test_levels_file_name_falls_back_like_the_mod() -> None:
    assert levels_file_name("admin/levels.cfg") == "admin/levels.cfg"
    assert levels_file_name("../evil.cfg") == "vg_adminlevels.cfg"
    assert levels_file_name(None) == "vg_adminlevels.cfg"


# ---------------------------------------------------------------------------
# Admin cvars in the catalogue
# ---------------------------------------------------------------------------
def test_admin_cvars_match_the_mod() -> None:
    expected = {
        "vg_admin": ("bool", 1),
        "vg_adminlevels": ("string", "vg_adminlevels.cfg"),
        "vg_admindb": ("string", "vg_admin.db"),
        "vg_adminlog": ("string", "vg_admin.log"),
        "vg_admin_warnexpire": ("string", "1d"),
        "vg_admin_warnlimit": ("int", 0),
    }
    for name, (typ, default) in expected.items():
        meta = m.CVARS[name]
        assert (meta["type"], meta["default"]) == (typ, default), name
        assert meta["category"] == "admin"
        assert meta["since_version"] == "v0.10.0"
    # Admin phase 2 (vanguard#54, g_cvars.c): "90d", duration or off.
    # Shipped in mod v0.11.0.
    meta = m.CVARS["vg_admin_historyexpire"]
    assert (meta["type"], meta["default"], meta["format"]) == ("string", "90d", "duration_or_off")
    assert meta["category"] == "admin"
    assert meta["since_version"] == "v0.11.0"
    assert ("admin", "Server Admin") in m.CATEGORIES


@pytest.mark.parametrize(("cvar", "value", "ok"), [
    ("vg_admin_warnexpire", "12h", True),
    ("vg_admin_warnexpire", "perm", True),
    ("vg_admin_warnexpire", "7", False),
    # "off" is only legal for the history (vg_Admin_HistoryOn), not for
    # warnings: there the mod would treat it as an invalid duration.
    ("vg_admin_warnexpire", "off", False),
    ("vg_admin_historyexpire", "90d", True),
    ("vg_admin_historyexpire", "12w", True),
    ("vg_admin_historyexpire", "perm", True),
    ("vg_admin_historyexpire", "0", True),
    ("vg_admin_historyexpire", "off", True),
    ("vg_admin_historyexpire", "OFF", True),      # Q_stricmp: case-insensitive
    ("vg_admin_historyexpire", "90", False),      # no unit
    ("vg_admin_historyexpire", "never", False),
    ("vg_admin_historyexpire", "", False),
    ("vg_adminlog", "", True),            # empty = log off
    ("vg_adminlevels", "", False),        # empty is not allowed here
    ("vg_admindb", "../shared.db", False),
    ("vg_admindb", "server2/vg_admin.db", True),
    # vg_progressdb (mod v0.15.0, no vg_admin dependency; the helper
    # adds vg_admin 1 anyway, harmless): plain .db name or empty.
    ("vg_progressdb", "vg_progress.db", True),
    ("vg_progressdb", "", True),               # empty = DB off (legal)
    ("vg_progressdb", "server2/x.db", False),  # no paths, unlike vg_admindb
    ("vg_progressdb", "progress.sqlite", False),
    ("vg_admin_warnlimit", 3, True),
    ("vg_admin_warnlimit", 101, False),
])
def test_admin_cvar_validation(cvar: str, value: object, ok: bool) -> None:
    values = {cvar: value}
    if cvar != "vg_admin":
        values["vg_admin"] = 1
    assert (errors_only(m.validate(values)) == []) is ok


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def test_cli_generate_defaults(tmp_path: Path) -> None:
    out = tmp_path / "sub" / "vg_adminlevels.cfg"
    assert cli.main(["admin-levels", "generate", "-o", str(out)]) == cli.EXIT_SUCCESS
    assert out.read_text(encoding="utf-8") == write_levels(default_levels())


def test_cli_refuses_database(tmp_path: Path) -> None:
    out = tmp_path / "vg_admin.db"
    assert cli.main(["admin-levels", "generate", "-o", str(out)]) == cli.EXIT_IO
    assert not out.exists()


def test_cli_generate_from_rewrites(tmp_path: Path) -> None:
    src = tmp_path / "in.cfg"
    src.write_text(VERSION_LINE + "\n[level]\nlevel=3\nname=Op\nletters=kb\n"
                   "[level]\nlevel=0\nname=Guest\nflags=help\n", encoding="utf-8")
    out = tmp_path / "out.cfg"
    assert cli.main(["admin-levels", "generate", "--from", str(src), "-o", str(out)]) == 0
    levels, issues = check_file(out.read_text(encoding="utf-8"))
    assert issues == []
    assert [lv.level for lv in levels] == [0, 3]
    assert levels[1].letters == "kb"   # the author's notation is kept


def test_cli_generate_from_broken_fails(tmp_path: Path) -> None:
    src = tmp_path / "in.cfg"
    src.write_text(VERSION_LINE + "\n[level]\nlevel=0\nflags=kik\n", encoding="utf-8")
    out = tmp_path / "out.cfg"
    assert cli.main(["admin-levels", "generate", "--from", str(src), "-o", str(out)]) == 2
    assert not out.exists()


def test_cli_validate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.cfg"
    good.write_text(write_levels(default_levels()), encoding="utf-8")
    assert cli.main(["admin-levels", "validate", str(good)]) == 0
    assert "OK (6 levels)" in capsys.readouterr().out

    bad = tmp_path / "bad.cfg"
    bad.write_text(VERSION_LINE + "\n[level]\nlevel=0\nname=G\nflags=hepl\n", encoding="utf-8")
    assert cli.main(["admin-levels", "validate", str(bad), "--format", "json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["valid"] is False
    assert report["level_count"] == 1
    assert report["issues"][0]["severity"] == "error"

    warn = tmp_path / "warn.cfg"
    warn.write_text("[level]\nlevel=0\nname=G\nflags=help\n", encoding="utf-8")
    assert cli.main(["admin-levels", "validate", str(warn)]) == 0
    assert cli.main(["admin-levels", "validate", str(warn), "--warnings-as-errors"]) == 2
