# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Dark strip that shows a value in the game's colours (0.10.2).

Used under string fields with ``color_codes: true`` (sv_hostname,
g_motd, server_motd0-5, server messages) and for the admin level
greeting. Dark background because the ET palette (white, yellow, light
grey) is made for the console/scoreboard and is unreadable on the light
Tk theme. Parsing: ``core.etcolor`` (engine rules, unit-tested).
"""

from __future__ import annotations

import tkinter as tk

from ..core.etcolor import parse
from ..i18n import _

BACKGROUND = "#14161a"   # same as the Go GUI
CAPTION = "#9aa0a8"


class ColorPreview(tk.Text):
    """One-line read-only Text widget; ``set(value)`` redraws it."""

    def __init__(self, parent: tk.Misc, width: int = 40, wrap: bool = False) -> None:
        # wrap=True (admin greeting, narrow column): wrap at word
        # boundaries and grow to the number of display lines; the cvar
        # rows stay one line (the field above shows the full value).
        super().__init__(
            parent, height=1, width=width, background=BACKGROUND,
            borderwidth=0, highlightthickness=0, padx=6, pady=3,
            wrap=tk.WORD if wrap else tk.NONE, cursor="arrow", takefocus=0,
        )
        self._wrap = wrap
        if wrap:
            # Before the widget has its real width Tk wraps at ~1 px and
            # reports one display line per character; refit whenever the
            # width changes (converges: only the height changes then).
            self.bind("<Configure>", lambda _e: self._fit_height(), add="+")
        self.tag_configure("caption", foreground=CAPTION)
        self.configure(state=tk.DISABLED)

    def set(self, value: str) -> None:
        """Show ``value`` (raw, with ^ codes) after an "In game:" caption."""
        self.configure(state=tk.NORMAL)
        self.delete("1.0", tk.END)
        self.insert(tk.END, _("In game:") + " ", ("caption",))
        for piece, color in parse(value):
            tag = "c" + color[1:]
            self.tag_configure(tag, foreground=color)
            self.insert(tk.END, piece, (tag,))
        self.configure(state=tk.DISABLED)
        if self._wrap:
            # Display lines are only known once Tk has laid the text out.
            self.after_idle(self._fit_height)

    def _fit_height(self) -> None:
        """Grow/shrink to the wrapped text (wrap=True only)."""
        # count() returns the number of display-line *breaks* between the
        # indices (None/0 for one line; a 1-tuple on some Tk versions).
        breaks = self.count("1.0", "end-1c", "displaylines")
        if isinstance(breaks, tuple):
            breaks = breaks[0]
        height = (breaks or 0) + 1
        if self.winfo_width() <= 1:
            height = 1  # not laid out yet: <Configure> fits it later
        if int(self.cget("height")) != height:
            self.configure(height=height)
