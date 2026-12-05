# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""VanguardMod logo for the GUI: window icon + images, plain Tk only.

Why this module exists:

* Without it every window shows Tk's default feather icon, which makes
  the tool look unfinished next to the rest of the VanguardMod brand.
* The logo files are PNGs. Tk 8.6 (the version every supported Python
  ships) reads PNG natively via ``tk.PhotoImage``, so no Pillow — the
  project deliberately has no imaging dependency.

Design rules:

* **Never fatal.** A missing asset (broken bundle, odd distro package)
  or a Tk build without PNG support must not stop the config editor
  from opening. Every failure is logged at DEBUG and the caller simply
  gets ``None`` / keeps the default icon.
* **Keep image references alive.** Tk drops a ``PhotoImage``'s pixels
  as soon as the Python object is garbage-collected, leaving an empty
  icon / blank label. The helpers therefore park the images on the
  widget they belong to (``_vg_icon_images``) or return them so the
  caller stores them.
"""

from __future__ import annotations

import logging
import sys
import tkinter as tk

from .._resources import asset_path

log = logging.getLogger(__name__)

# Logo shown at the top of the About dialog (128 px — big enough to be
# recognisable, small enough not to dominate a ~400 px wide dialog).
ABOUT_LOGO = "emblem-128.png"

# PNG sizes handed to ``iconphoto``, largest first: the window manager
# picks the best match per place (title bar ~16-32 px, task switcher /
# dock ~48-64 px). favicon-32 is the shield-only crop that stays legible
# at title-bar size; the full emblem would be an unreadable smudge there.
ICON_PNGS: tuple[str, ...] = ("emblem-64.png", "favicon-32.png")

# Multi-size .ico for Windows. Windows renders iconbitmap() icons
# crisper in the title bar / taskbar than a scaled iconphoto(), so it is
# preferred there when present; other platforms cannot use .ico files.
WINDOWS_ICO = "favicon.ico"


def load_photo(master: tk.Misc, name: str) -> tk.PhotoImage | None:
    """Load the bundled PNG *name* as a ``PhotoImage``, or ``None``.

    Args:
        master: Widget the image belongs to (ties it to that Tk
            interpreter; matters if a test spins up several roots).
        name: File name inside ``assets/``, e.g. ``"emblem-128.png"``.

    Returns:
        The image, or ``None`` if the file is missing or Tk cannot read
        it. The caller must keep a reference (see module docstring).
    """
    path = asset_path(name)
    if not path.is_file():
        log.debug("brand asset %s not found at %s", name, path)
        return None
    try:
        return tk.PhotoImage(master=master, file=str(path))
    except tk.TclError as exc:
        # e.g. a Tk build without PNG support (pre-8.6) — no logo then.
        log.debug("could not load brand asset %s: %s", path, exc)
        return None


def apply_window_icon(window: tk.Misc, *, default: bool = True) -> None:
    """Replace the Tk feather with the VanguardMod logo on *window*.

    Call it once on the root window with ``default=True`` (the default):
    Tk then also uses the icon for every Toplevel created later — the
    About dialog, file dialogs and messageboxes on X11 — so dialogs need
    no extra call. Silent no-op on any failure (see module docstring).

    Args:
        window: The ``Tk`` root or a ``Toplevel``.
        default: Passed to ``iconphoto`` / ``iconbitmap`` as the
            "apply to future toplevels too" flag.
    """
    images = [img for img in (load_photo(window, n) for n in ICON_PNGS) if img is not None]
    if images:
        try:
            window.iconphoto(default, *images)
            # Keep the images alive for as long as the window lives;
            # otherwise the icon turns blank after garbage collection.
            window._vg_icon_images = images  # type: ignore[attr-defined]
        except tk.TclError as exc:
            log.debug("iconphoto failed: %s", exc)

    # Windows: additionally set the native .ico (overrides iconphoto
    # there, which is the point — sharper at 16 px). Done after
    # iconphoto so a failure here still leaves the PNG icon in place.
    if sys.platform == "win32":
        ico = asset_path(WINDOWS_ICO)
        if ico.is_file():
            try:
                if default:
                    window.iconbitmap(default=str(ico))
                else:
                    window.iconbitmap(str(ico))
            except tk.TclError as exc:
                log.debug("iconbitmap(%s) failed: %s", ico, exc)
