# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""ET colour-code parser (0.10.2): same cases as internal/etcolor."""

from vanguard_config_builder.core.etcolor import DEFAULT, PALETTE, color_index, parse, strip


def p(*pairs):
    return [(t, PALETTE[i]) for t, i in pairs]


def test_engine_rules():
    assert parse("") == []
    assert parse("plain") == p(("plain", 7))
    assert parse("^3Moderator ^7Player ^3has connected") == p(
        ("Moderator ", 3), ("Player ", 7), ("has connected", 3))
    assert parse("^Aa^ab^Nc") == p(("ab", 17), ("c", 30))
    # ^q == ^1; ^$ (COLOR_BLUE) folds onto slot 20 (D, light blue).
    assert parse("^qx^$y") == p(("x", 1), ("y", 20))
    assert parse("^^1x") == p(("^", 7), ("x", 1))
    assert parse("a^ b^") == p(("a^ b^", 7))
    assert parse("^1red^*white") == p(("red", 1), ("white", 7))
    assert parse("^7a^7b") == p(("ab", 7))
    assert parse(" ^NEnemy Territory ^7MOTD ") == p((" ", 7), ("Enemy Territory ", 30), ("MOTD ", 7))
    assert parse("^ä x ü") == [(" x ü", PALETTE[color_index(0xC3)])]


def test_palette_index_strip():
    assert [color_index(ord(c)) for c in "09AaO$"] == [0, 9, 17, 17, 31, 20]
    assert PALETTE[8] == "#ff8000" and PALETTE[17] == "#ff991a" and DEFAULT == "#ffffff"
    assert strip("^1Vanguard^7Mod ^^ok") == "VanguardMod ^k"


def test_catalogue_marks_colour_cvars():
    from vanguard_config_builder import CVARS
    marked = {n for n, m in CVARS.items() if m["color_codes"]}
    assert {"sv_hostname", "g_motd", "server_motd0", "server_motd5"} <= marked
    assert all(CVARS[n]["type"] == "string" and not CVARS[n]["secret"] for n in marked)
