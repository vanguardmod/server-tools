# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
""""Find cvar" window (0.9.1, Ctrl+F).

Owner report against 0.9.0: "vg_fun_tyranny was not in the config
editor". It was — on the 199-cvar "Fun Mode" page, a dozen screen
heights down — but without a search nobody finds one row among ~600.
This small non-modal window searches every category at once (name,
English *and* German description, option/flag labels, category label;
matching rules in ``core/search.py``) and jumps to the row the admin
picks: the main window selects the category, scrolls the row into view
and flashes the cvar name.

Non-modal on purpose: the admin can keep the window open, try several
hits and edit the field in between, like a browser's find bar.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import ttk
from typing import Any

from ..core.search import search_cvars
from ..i18n import _, load_catalogue

# How many hits the list shows at most. A one-letter query matches
# hundreds of cvars; listing them all is slow to fill and useless to
# read, the admin just types one more letter.
MAX_RESULTS = 200
# Window size; small enough to sit over the preview pane only.
DIALOG_W = 560
DIALOG_H = 420


def show_find_dialog(
    root: tk.Misc,
    cvars: Mapping[str, Mapping[str, Any]],
    categories: list[tuple[str, str]],
    on_pick: Callable[[str], None],
) -> tk.Toplevel:
    """Open the find window and return it.

    Args:
        root: Parent window (the dialog is transient for it).
        cvars: The cvar table (``CVARS``).
        categories: ``CATEGORIES`` (id, English label).
        on_pick: Called with the cvar name when the admin activates a
            hit (Enter / double-click / "Go to").
    """
    win = tk.Toplevel(root)
    win.title(_("Find cvar"))
    win.transient(root)
    # Over the right-hand side of the main window (the cfg preview),
    # not on top of the form: the row we jump to must stay visible.
    root.update_idletasks()
    x = root.winfo_rootx() + max(0, root.winfo_width() - DIALOG_W - 20)
    y = root.winfo_rooty() + 60
    win.geometry(f"{DIALOG_W}x{DIALOG_H}+{x}+{y}")

    # German catalogue always, whatever the UI language: the search
    # covers both languages (see core/search.py). A broken catalogue
    # must not break the search — it then simply searches English.
    try:
        catalogue = load_catalogue("de")
    except Exception:  # noqa: BLE001 — degrade to English-only search
        catalogue = {}
    cat_label = dict(categories)

    query = tk.StringVar()
    ttk.Label(
        win, text=_("Name, description or label (English or German):"),
    ).pack(side=tk.TOP, anchor=tk.W, padx=8, pady=(8, 2))
    entry = ttk.Entry(win, textvariable=query)
    entry.pack(side=tk.TOP, fill=tk.X, padx=8)

    status = ttk.Label(win, text="", foreground="#666")
    status.pack(side=tk.BOTTOM, anchor=tk.W, padx=8, pady=(0, 8))

    buttons = ttk.Frame(win)
    buttons.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=4)

    frame = ttk.Frame(win)
    frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8, pady=6)
    listbox = tk.Listbox(frame, activestyle="dotbox", exportselection=False)
    scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=listbox.yview)
    listbox.configure(yscrollcommand=scroll.set)
    listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scroll.pack(side=tk.RIGHT, fill=tk.Y)

    # Cvar name of every listbox line, same index.
    shown: list[str] = []

    def refresh(*_args: Any) -> None:
        """Re-run the search for the current text (on every keystroke).

        Fast enough without a debounce: ~600 cvars, plain substring
        tests, measured well under 10 ms.
        """
        names = search_cvars(query.get(), cvars, catalogue, categories)
        shown.clear()
        listbox.delete(0, tk.END)
        for name in names[:MAX_RESULTS]:
            meta = cvars[name]
            # "name — description  [Category]" in the UI language, so
            # the admin sees *why* a row matched and on which page.
            line = f"{name} — {_(str(meta.get('description', '')))}  " \
                   f"[{_(cat_label.get(str(meta.get('category')), ''))}]"
            listbox.insert(tk.END, line)
            shown.append(name)
        if names:
            listbox.selection_set(0)
            listbox.activate(0)
        if not query.get().strip():
            status.configure(text="")
        elif len(names) > MAX_RESULTS:
            status.configure(text=_("{count} matches, showing the first {shown}").format(
                count=len(names), shown=MAX_RESULTS))
        else:
            status.configure(text=_("{count} matches").format(count=len(names)))

    def pick(*_args: Any) -> None:
        """Jump to the selected (or else the first) hit."""
        selection = listbox.curselection()
        index = selection[0] if selection else 0
        if index < len(shown):
            on_pick(shown[index])

    def move(delta: int) -> str:
        """Arrow keys in the entry move the list selection."""
        if shown:
            selection = listbox.curselection()
            index = (selection[0] if selection else -1) + delta
            index = max(0, min(len(shown) - 1, index))
            listbox.selection_clear(0, tk.END)
            listbox.selection_set(index)
            listbox.activate(index)
            listbox.see(index)
        return "break"  # keep the cursor in the entry

    ttk.Button(buttons, text=_("Go to"), command=pick).pack(side=tk.LEFT)
    ttk.Button(buttons, text=_("Close"), command=win.destroy).pack(side=tk.RIGHT)

    query.trace_add("write", refresh)
    entry.bind("<Return>", pick)
    entry.bind("<Down>", lambda _e: move(1))
    entry.bind("<Up>", lambda _e: move(-1))
    listbox.bind("<Double-Button-1>", pick)
    listbox.bind("<Return>", pick)
    win.bind("<Escape>", lambda _e: win.destroy())
    entry.focus_set()
    return win
