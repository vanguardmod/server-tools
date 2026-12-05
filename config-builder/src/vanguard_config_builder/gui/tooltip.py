# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Hover / focus tooltips for the cvar editor — plain tkinter, no deps.

Two parts, deliberately separated:

* ``format_cvar_tooltip()`` — a pure function that turns a cvar's
  metadata dict into the tooltip text. It touches no tkinter API, so
  the headless test suite (which stubs tkinter out, see
  ``tests/conftest.py``) can pin its output down.
* ``Tooltip`` — a tiny widget helper that shows that text in a
  borderless ``Toplevel`` next to the widget. It is written against
  stock tkinter on purpose: customtkinter / Pmw / tkinter-tooltip would
  each add a runtime dependency, and switching the GUI toolkit is an
  open owner decision.

The tooltip opens on mouse hover *and* on keyboard focus, so admins who
tab through the form (or who drive the GUI without a mouse) get the
same information.
"""

from __future__ import annotations

import tkinter as tk
from typing import Any

from ..core.rules import format_requirement, release_note_text

# Tooltip texts are built when a page is (re)built, so a language switch
# (which rebuilds the editor) picks up the new language. Each line is
# one template ("Default: {value}") so German can keep its own label
# width and word order.
from ..i18n import _

# Delay before a tooltip appears, in milliseconds. Long enough that
# sweeping the mouse across the form doesn't flash a dozen popups,
# short enough to feel responsive when the pointer rests on a field.
_SHOW_DELAY_MS = 450

# Tooltip text wraps at this pixel width so long descriptions (the
# vg_fun threshold texts are ~120 chars) stay readable.
_WRAP_PX = 420


def _fmt_value(value: Any) -> str:
    """Render a default / range bound for humans.

    Floats use ``:g`` so ``1000.0`` reads as ``1000`` and ``38.75``
    stays ``38.75``; empty strings get an explicit marker because a
    blank after "Default:" looks like a rendering bug.
    """
    if isinstance(value, float):
        return f"{value:g}"
    if value == "":
        return _("(empty)")
    return str(value)


def format_cvar_tooltip(name: str, meta: dict[str, Any]) -> str:
    """Build the multi-line tooltip text for one cvar.

    Args:
        name: The cvar name (shown as the tooltip's first line so the
            popup is self-describing even when it covers the label).
        meta: The cvar's legacy-shaped metadata dict (see
            ``CvarDatabase.as_legacy_dict``). Optional keys such as
            ``options`` or ``since_version`` are read with ``.get`` so
            hand-built test tables without them still work.

    Returns:
        Plain text with one fact per line: header, full description,
        default, range / options, prerequisites (``requires``) and
        the VanguardMod version that introduced the cvar (when known).
    """
    lines: list[str] = [f"{name}  ({meta['type']})", _(meta["description"]), ""]

    # Deprecation goes right under the description: it is the most
    # important fact about such a cvar, more than its default.
    if meta.get("deprecated"):
        lines[2:2] = [_("DEPRECATED — scheduled for removal; avoid in new configs.")]
    # 0.8: release-build availability, equally important; the build
    # switch behind it is for admins who compile the mod themselves.
    note = release_note_text(meta.get("release"))
    if note:
        reason = (meta.get("release") or {}).get("reason")
        extra = [note] + ([_("Build detail: {reason}").format(reason=reason)] if reason else [])
        lines[2:2] = extra

    # Secret cvars (rcon / join passwords) default to "" anyway, but
    # never echo a default for them: the tooltip must not become a
    # place where a real password could ever be displayed.
    if meta.get("secret"):
        lines.append(_("Default: (secret — not shown)"))
    else:
        lines.append(_("Default: {value}").format(value=_fmt_value(meta["default"])))

    cvar_type = meta["type"]
    if cvar_type == "bool":
        # Bools are 0/1 in the engine; spell that out so admins know
        # "true"/"yes" are not accepted.
        lines.append(_("Values:  0 = off, 1 = on"))
    elif cvar_type in ("int", "float"):
        rng = meta.get("range")
        if rng and meta.get("allow_zero"):
            # 0.8 (vg_fun_gravity): 0 = off is legal outside the range.
            lines.append(_("Range:   0 (off) or {low} .. {high}").format(
                low=_fmt_value(rng[0]), high=_fmt_value(rng[1]),
            ))
        elif rng:
            lines.append(_("Range:   {low} .. {high}").format(
                low=_fmt_value(rng[0]), high=_fmt_value(rng[1]),
            ))
        else:
            lines.append(_("Range:   unbounded"))
        if meta.get("allow_percent"):
            # Team limits: ETLegacy also takes a share of the team.
            lines.append(_("Also:    N% of the team (rounded up), N%- (rounded down)"))
    elif cvar_type == "bitmask":
        # Bitmasks: list every flag so the tooltip explains the number
        # a cfg contains ("g_misc 1" = which switch?).
        lines.append(_("Flags (add up the values):"))
        lines.extend(f"  {flag['value']} = {_(flag['label'])}" for flag in meta.get("flags") or [])
        if meta.get("zero_label"):
            lines.append(f"  0 = {_(meta['zero_label'])}")
    elif cvar_type == "enum":
        # Prefer the labelled options (value + human label); fall back
        # to the flat value list that the legacy ``range`` key holds.
        options = meta.get("options")
        if options:
            lines.append(_("Options:"))
            # An empty option value (vg_fun_weaponwar's "off") is shown
            # as "" — a bare "  = Off" line would look like a typo, and
            # "" is also how the admin writes it in a cfg.
            for opt in options:
                shown = opt["value"] or '""'
                lines.append(f"  {shown} = {_(opt['label'])}")
        else:
            lines.append(_("Options: {values}").format(values=", ".join(meta.get("range") or [])))

    # Prerequisites from cvars.yaml ``requires``: without them the
    # value is silently ignored by the mod, so say so explicitly.
    reqs = meta.get("requires") or []
    if reqs:
        needs = ", ".join(format_requirement(r) for r in reqs)
        lines.append(_("Requires: {requirements} (ignored otherwise)").format(requirements=needs))

    since = meta.get("since_version")
    if since:
        lines.append(_("Since:   VanguardMod {version}").format(version=since))

    return "\n".join(lines)


class Tooltip:
    """Attach a delayed popup with *text* to *widget*.

    The popup is a borderless ``Toplevel`` (``overrideredirect``) placed
    just below-right of the widget. It is created lazily on show and
    destroyed on hide, so idle tooltips cost no X resources.
    """

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget = widget
        self.text = text
        # Pending ``after()`` id while the show delay is running; None
        # when no show is scheduled.
        self._after_id: str | None = None
        # The live popup window, or None while hidden.
        self._tip: tk.Toplevel | None = None

        # Tk's keyboard traversal (tk::FocusOK) treats a widget whose
        # ``takefocus`` is "" as focusable as soon as it has <Key> or
        # <Focus> bindings — which the bindings below would add. Plain
        # labels would then swallow Tab presses. Pin "" to 0 so the
        # tooltip never changes which widgets take keyboard focus.
        if str(widget.cget("takefocus")) == "":
            widget.configure(takefocus=0)

        # ``add="+"`` keeps any bindings other code already put on the
        # widget (e.g. Spinbox key handling) instead of replacing them.
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<FocusIn>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<FocusOut>", self._hide, add="+")
        # Hide as soon as the user interacts, so the popup never sits
        # on top of a Combobox dropdown or a Spinbox being edited.
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<KeyPress>", self._hide, add="+")

    def _schedule(self, _event: object = None) -> None:
        """Start (or restart) the show delay."""
        self._cancel()
        self._after_id = self.widget.after(_SHOW_DELAY_MS, self._show)

    def _cancel(self) -> None:
        """Abort a pending show, if any."""
        if self._after_id is not None:
            self.widget.after_cancel(self._after_id)
            self._after_id = None

    def _show(self) -> None:
        """Create the popup window next to the widget."""
        self._after_id = None
        if self._tip is not None:
            return
        # Position relative to the widget's on-screen location (works
        # for both mouse hover and keyboard focus, unlike event x/y).
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)  # no title bar / WM decorations
        tip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            tip,
            text=self.text,
            justify=tk.LEFT,
            background="#ffffe0",  # classic pale-yellow tooltip colour
            foreground="#000000",
            relief=tk.SOLID,
            borderwidth=1,
            wraplength=_WRAP_PX,
            font=("TkDefaultFont", 9),
            padx=6,
            pady=4,
        ).pack()
        self._tip = tip

    def _hide(self, _event: object = None) -> None:
        """Cancel a pending show and destroy a visible popup."""
        self._cancel()
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
