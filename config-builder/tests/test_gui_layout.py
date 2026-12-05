# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""0.6 GUI fixes that can be tested without a display.

conftest.py stubs tkinter, so these tests cover the pure helpers behind
the fixes, not the widgets:

* a fresh editor (every cvar at its default) validates with no errors
  and no warnings — the first 0.6 build warned "g_warmup is set but
  g_doWarmup=0" on start;
* password fields: ETLegacy's "no password" value ``none`` is shown as
  an empty field and an empty field is written back as ``none``;
* mouse-wheel steps on X11, Windows and macOS;
* the profiles set a VanguardMod placeholder host name.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import vanguard_config_builder as m
from vanguard_config_builder.gui.section_panels import (
    display_value,
    stored_value,
    uses_password_sentinel,
    wheel_steps,
)


def test_all_defaults_validate_clean() -> None:
    # Exactly what the GUI validates right after start.
    defaults = {name: meta["default"] for name, meta in m.CVARS.items()}
    assert m.validate(defaults) == []


@pytest.mark.parametrize("profile", sorted(m.PROFILES))
def test_profiles_on_top_of_defaults_validate_clean(profile: str) -> None:
    # Loading a Quick Profile in the GUI keeps all other fields at their
    # defaults; that combination must not warn either.
    values = {name: meta["default"] for name, meta in m.CVARS.items()}
    values.update(m.PROFILES[profile])
    assert m.validate(values) == []


@pytest.mark.parametrize("name", ["g_password", "refereePassword", "shoutcastPassword"])
def test_password_sentinel_round_trip(name: str) -> None:
    meta = m.CVARS[name]
    assert uses_password_sentinel(meta)
    assert display_value(meta, "none") == ""
    assert display_value(meta, "NONE") == ""
    assert stored_value(meta, "") == "none"
    # A real password passes through unchanged in both directions.
    assert display_value(meta, "s3cret") == "s3cret"
    assert stored_value(meta, "s3cret") == "s3cret"


@pytest.mark.parametrize("name", ["rconpassword", "sv_privatePassword", "sv_hostname"])
def test_no_sentinel_for_other_strings(name: str) -> None:
    # Defaults are "" (passwords) or not secret: nothing to map.
    meta = m.CVARS[name]
    assert not uses_password_sentinel(meta)
    assert display_value(meta, "none") == "none"
    assert stored_value(meta, "") == ""


def test_empty_password_field_is_default_and_left_out() -> None:
    # The "only changed" cfg must not contain g_password when the field
    # was left empty.
    values = {"g_password": stored_value(m.CVARS["g_password"], "")}
    assert "g_password" not in m.generate_cfg(values, only_changed=True)


@pytest.mark.parametrize(("event", "steps"), [
    (SimpleNamespace(num=4, delta=0), -1),      # X11 wheel up
    (SimpleNamespace(num=5, delta=0), 1),       # X11 wheel down
    (SimpleNamespace(num=None, delta=120), -1),  # Windows up
    (SimpleNamespace(num=None, delta=-240), 2),  # Windows down, 2 notches
    (SimpleNamespace(num=None, delta=2), -1),    # macOS small delta up
    (SimpleNamespace(num=None, delta=-1), 1),    # macOS small delta down
    (SimpleNamespace(num=None, delta=0), 0),
])
def test_wheel_steps(event: SimpleNamespace, steps: int) -> None:
    assert wheel_steps(event) == steps


@pytest.mark.parametrize("profile", sorted(m.PROFILES))
def test_profiles_set_placeholder_hostname(profile: str) -> None:
    assert m.PROFILES[profile]["sv_hostname"] == "VanguardMod Server"
