# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Help → About dialog: logo, version, project links, credits.

Replaces the former plain ``messagebox.showinfo`` (text only, Tk
feather icon, URL not clickable) with a small modal ``Toplevel`` that
carries the VanguardMod emblem and clickable links.

Split like ``tooltip.py``:

* Module-level constants and ``version_line()`` — the *content* of the
  dialog (links, credits, license). Pure data, no Tk calls, so the
  headless test suite (tkinter is stubbed, see ``tests/conftest.py``)
  can pin the URLs and the exact credit wording down.
* ``show_about_dialog()`` — builds the window. Needs a display; checked
  manually / via the headless smoke screenshot described in the PR.

Stock tkinter/ttk only (no customtkinter, no Pillow) so the dialog adds
no dependency and follows the active ttk theme like the rest of the GUI.
"""

from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import __version__

# i18n: texts are marked with N_ here and translated with _() when the
# dialog is built, so it always opens in the current UI language.
from ..i18n import N_, _
from .branding import ABOUT_LOGO, load_photo

# Product name: a brand, identical in every language (not translated).
APP_NAME = "VanguardMod Config Builder"
DESCRIPTION = N_("Generates and validates server.cfg files for VanguardMod.")

# (label, link text, URL) in display order. The link text is shorter
# than the URL where the URL itself is noise (the manual's
# /releases/latest path), otherwise it is the URL without the scheme so
# admins can still read where a click takes them.
ABOUT_LINKS: tuple[tuple[str, str, str], ...] = (
    # Label and link text are N_-marked; URLs and host names are not
    # translated (they are what the click opens).
    (N_("Website"), "vanguardmod.com", "https://vanguardmod.com"),
    (N_("Mod"), "github.com/vanguardmod/vanguard", "https://github.com/vanguardmod/vanguard"),
    (
        N_("Server tools"),
        "github.com/vanguardmod/server-tools",
        "https://github.com/vanguardmod/server-tools",
    ),
    (N_("Manual"), N_("Latest release"), "https://github.com/vanguardmod/docs/releases/latest"),
)

# Credits. The author name is deliberately all lowercase — that is how
# it is written (owner decision); do not "fix" the capitalisation.
AUTHOR = "wahke"
# Owner decision: the credit line is shown exactly like this in every
# language — it is deliberately NOT passed through _() and has no German
# catalogue entry. Do not translate it.
CREDIT_LINE = f"Created by {AUTHOR}"

# VanguardMod (and this tool's cvar knowledge) builds on ET: Legacy;
# the line links to the upstream project as a courtesy credit.
BASE_PROJECT = "ET: Legacy"
BASE_PROJECT_URL = "https://www.etlegacy.com"

# SPDX id of this repo's license (LICENSE + pyproject.toml say
# GPL-3.0-or-later). test_about.py checks it against pyproject.toml so
# the dialog cannot drift from the real license.
LICENSE_ID = "GPL-3.0-or-later"
# English reference text (pinned by test_about.py); the dialog shows the
# translated form from ``license_line()``.
LICENSE_TEMPLATE = N_("Licensed under {license}")
LICENSE_LINE = LICENSE_TEMPLATE.format(license=LICENSE_ID)

# Link styling: the usual "this is a hyperlink" cues (blue, underlined,
# hand cursor). A fixed mid-blue reads fine on the light clam theme the
# GUI forces in run_gui().
LINK_COLOR = "#1a5fb4"

# Outer padding of the dialog content, in pixels.
_PAD = 16


def version_line() -> str:
    """``"Version X.Y.Z"`` from the package's single ``__version__``.

    Not hardcoded here so a release bump (VERSION / pyproject /
    ``__init__.__version__``) automatically shows up in the dialog.
    """
    return _("Version {version}").format(version=__version__)


def license_line() -> str:
    """``"Licensed under <SPDX id>"`` in the current UI language."""
    return _(LICENSE_TEMPLATE).format(license=LICENSE_ID)


def _make_link(parent: tk.Misc, text: str, url: str, font: object) -> ttk.Label:
    """A ttk.Label that looks and acts like a hyperlink to *url*.

    ``webbrowser.open`` hands the URL to the system browser on every
    platform without extra dependencies. Bound to the mouse (Button-1)
    and, for keyboard users, to Space on the focused label — Return is
    taken by "close dialog". ``takefocus`` puts the links in Tab order.
    """
    label = ttk.Label(
        parent, text=text, foreground=LINK_COLOR, cursor="hand2", font=font, takefocus=True,
    )
    label.bind("<Button-1>", lambda _e: webbrowser.open(url))
    label.bind("<space>", lambda _e: webbrowser.open(url))
    return label


def _center_on(window: tk.Toplevel, parent: tk.Misc) -> None:
    """Place *window* centred over *parent* (clamped to the screen).

    ``update_idletasks`` first so the requested size reflects the laid
    out widgets; without it ``winfo_reqwidth`` is still 1x1 and the
    dialog would land with its top-left corner in the centre.
    """
    window.update_idletasks()
    w, h = window.winfo_reqwidth(), window.winfo_reqheight()
    px, py = parent.winfo_rootx(), parent.winfo_rooty()
    pw, ph = parent.winfo_width(), parent.winfo_height()
    x = max(0, px + (pw - w) // 2)
    y = max(0, py + (ph - h) // 2)
    window.geometry(f"+{x}+{y}")


def show_about_dialog(parent: tk.Misc) -> tk.Toplevel:
    """Build and show the modal About window over *parent*.

    Modal = ``transient`` (stays on top of / minimises with the main
    window) + ``grab_set`` (main window ignores input meanwhile). OK,
    Escape, Return and the window manager's close button all close it.
    The window icon is inherited from the root (``apply_window_icon``
    with ``default=True`` in ``run_gui``), so nothing to set here.

    Returns the Toplevel without waiting for it to close, so a smoke
    test can screenshot and destroy it; interactive use is still modal
    via the grab.
    """
    # Imported here, not at module level: tests/conftest.py stubs only
    # the tkinter submodules the GUI imports at import time, and this
    # module must stay importable there for the content tests.
    import tkinter.font as tkfont

    win = tk.Toplevel(parent)
    win.withdraw()  # build hidden, show once centred — no flicker at 0,0
    win.title(_("About {app}").format(app=APP_NAME))
    win.resizable(False, False)
    win.transient(parent)

    body = ttk.Frame(win, padding=_PAD)
    body.pack(fill=tk.BOTH, expand=True)

    # Fonts derived from the platform default so the dialog matches the
    # rest of the GUI (and the user's DPI / font settings).
    base = tkfont.nametofont("TkDefaultFont")
    title_font = base.copy()
    title_font.configure(size=base.cget("size") + 4, weight="bold")
    link_font = base.copy()
    link_font.configure(underline=True)
    # Keep the font objects alive with the window (same GC issue as
    # PhotoImage: a collected named font reverts the labels to default).
    win._vg_fonts = (title_font, link_font)  # type: ignore[attr-defined]

    # --- header: logo, name, version, one-line description ------------
    logo = load_photo(win, ABOUT_LOGO)
    if logo is not None:
        ttk.Label(body, image=logo).pack(pady=(0, 8))
        win._vg_logo = logo  # type: ignore[attr-defined]  # keep alive
    ttk.Label(body, text=APP_NAME, font=title_font).pack()
    ttk.Label(body, text=version_line()).pack(pady=(2, 0))
    ttk.Label(body, text=_(DESCRIPTION), wraplength=360, justify=tk.CENTER).pack(pady=(8, 0))

    ttk.Separator(body, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=12)

    # --- links: two-column grid "Label:  link" -------------------------
    links = ttk.Frame(body)
    links.pack()
    for row, (label, text, url) in enumerate(ABOUT_LINKS):
        ttk.Label(links, text=f"{_(label)}:").grid(row=row, column=0, sticky=tk.E, padx=(0, 8), pady=1)
        _make_link(links, _(text), url, link_font).grid(row=row, column=1, sticky=tk.W, pady=1)

    ttk.Separator(body, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=12)

    # --- credits --------------------------------------------------------
    ttk.Label(body, text=CREDIT_LINE).pack()
    built_on = ttk.Frame(body)
    built_on.pack(pady=(2, 0))
    ttk.Label(built_on, text=_("Built on")).pack(side=tk.LEFT)
    _make_link(built_on, BASE_PROJECT, BASE_PROJECT_URL, link_font).pack(side=tk.LEFT, padx=(4, 0))
    ttk.Label(body, text=license_line()).pack(pady=(2, 0))

    # --- OK button + key bindings ----------------------------------------
    def close(_event: object = None) -> None:
        # Release the grab explicitly before destroying so the main
        # window gets input back immediately on every platform.
        win.grab_release()
        win.destroy()

    ok = ttk.Button(body, text=_("OK"), command=close, default=tk.ACTIVE)
    ok.pack(pady=(16, 0))
    win.bind("<Escape>", close)
    win.bind("<Return>", close)
    win.protocol("WM_DELETE_WINDOW", close)

    _center_on(win, parent)
    win.deiconify()
    ok.focus_set()
    # grab_set needs the window to be viewable; wait_visibility avoids a
    # "grab failed: window not viewable" TclError on X11.
    win.wait_visibility()
    win.grab_set()
    return win
