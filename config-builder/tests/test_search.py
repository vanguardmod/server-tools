# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for core/search.py, the matcher behind "Find cvar" (0.9.1).

Regression for the owner report "vg_fun_tyranny 1 was not in the config
editor": the cvar was on the 199-cvar Fun page, just impossible to find
by scrolling. These tests pin down that the search finds it (by name,
English and German text) and that *every* catalogue cvar is reachable:
it has a category that the editor lists, and searching its own name
lists it first.
"""

from __future__ import annotations

from vanguard_config_builder import CATEGORIES, CVARS
from vanguard_config_builder.core.search import search_cvars, searchable_texts
from vanguard_config_builder.i18n import load_catalogue

DE = load_catalogue("de")


def test_tyranny_by_name_is_first() -> None:
    hits = search_cvars("tyranny", CVARS, DE, CATEGORIES)
    assert hits[0] == "vg_fun_tyranny"
    # All eight vg_fun_tyranny* cvars show up.
    assert sum(1 for h in hits if h.startswith("vg_fun_tyranny")) == 8


def test_exact_name_beats_prefix() -> None:
    hits = search_cvars("vg_fun", CVARS, DE, CATEGORIES)
    assert hits[0] == "vg_fun"


def test_english_description() -> None:
    # "!slap" only occurs in descriptions, never in a cvar name.
    hits = search_cvars("!slap", CVARS, DE, CATEGORIES)
    assert "vg_fun_tyranny" in hits


def test_german_description_whatever_the_ui_language() -> None:
    german = DE[CVARS["vg_fun_tyranny"]["description"]]
    # Pick a word only the German text has.
    word = next(w for w in german.split() if len(w) > 6 and w.casefold()
                not in CVARS["vg_fun_tyranny"]["description"].casefold())
    assert "vg_fun_tyranny" in search_cvars(word, CVARS, DE, CATEGORIES)


def test_terms_are_anded_and_case_insensitive() -> None:
    hits = search_cvars("TYRANNY slap", CVARS, DE, CATEGORIES)
    assert hits and all("slap" in " ".join(searchable_texts(h, CVARS[h], DE)).casefold()
                        for h in hits)
    assert "vg_fun_tyranny_all" not in hits


def test_flag_labels_are_searchable() -> None:
    flagged = next(n for n, m in CVARS.items() if m.get("flags"))
    label = CVARS[flagged]["flags"][0]["label"]
    assert flagged in search_cvars(label, CVARS, DE, CATEGORIES)


def test_blank_query_finds_nothing() -> None:
    assert search_cvars("   ", CVARS, DE, CATEGORIES) == []


def test_every_cvar_is_discoverable() -> None:
    """No cvar may be orphaned: its category is listed, its name finds it."""
    listed = {cat_id for cat_id, _label in CATEGORIES}
    for name, meta in CVARS.items():
        assert meta["category"] in listed, f"{name}: category not in the editor"
        assert search_cvars(name, CVARS, DE, CATEGORIES)[0] == name, name
