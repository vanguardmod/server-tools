# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke <info@wahke.lu> (https://wahke.lu)
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Per-category tab + per-cvar row factory functions.

Pure factories — they take a parent widget, a cvar metadata dict, and
the corresponding ``tk.Variable``, and return / mutate the widget
tree. No app state, no dependencies on the package's CVARS dict.

M9 split-out from the v0.1.0 single-file ``main.py``. Phase 3 may
introduce per-type panel classes (BoolPanel, IntPanel, ...) so custom
widgets (map-rotation editor, RCON test button, ...) can be plugged
in; the current functions stay as the simple base.

Phase 3: every row carries a hover/focus tooltip (``gui/tooltip.py``)
with the full description, default, range/options and since_version.
Rows of cvars with a ``requires`` declaration also get a small
"needs X=V" hint label that the main window recolours live. The name
column shows the VanguardMod ``since_version`` as a small grey badge
and marks ``deprecated`` cvars in red with a "deprecated" badge.

0.6 (ETLegacy cvar import): ``bitmask`` cvars render as one checkbox
per flag, kept in sync with the cvar's integer variable in both
directions (ticking boxes updates the value; loading a profile or
importing a cfg updates the boxes). ``int`` cvars with
``allow_percent`` (team limits like "25%") get a free-text entry
instead of a spinbox.

TODO Phase 3: highlight row red when value is out of range.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from ..core.rules import format_requirement
from .tooltip import Tooltip, format_cvar_tooltip

# Colours of the requirement hint label: neutral grey while the
# prerequisite is met, warning orange while the field is being ignored.
HINT_COLOR_MET = "#666"
HINT_COLOR_UNMET = "#c05000"
# Name colour + badge colour for ``deprecated: true`` cvars.
DEPRECATED_COLOR = "#b00020"


def build_category_tab(
    parent: ttk.Notebook,
    cat_id: str,
    cvars: dict[str, dict[str, Any]],
    variables: dict[str, tk.Variable],
    hint_labels: dict[str, ttk.Label] | None = None,
) -> ttk.Frame:
    """Build a scrollable form for every cvar in *cat_id*.

    Args:
        parent: The notebook holding the tab.
        cat_id: The category identifier (e.g. ``"network"``); only
            cvars whose ``meta["category"]`` matches end up in the
            tab.
        cvars: The flat cvar metadata dict (the v0.1.0 ``CVARS``
            shape).
        variables: Pre-built ``tk.Variable`` instances keyed by cvar
            name. The main window owns these so the same variable
            backs both the GUI input and the live preview's read.
        hint_labels: Optional out-parameter. When given, the
            requirement hint label of every cvar that declares
            ``requires`` is stored here by cvar name, so the caller
            can recolour it as values change.

    Returns:
        The outer frame the notebook adds as a tab.
    """
    outer = ttk.Frame(parent)

    canvas = tk.Canvas(outer, highlightthickness=0)
    scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    inner = ttk.Frame(canvas)
    canvas.create_window((0, 0), window=inner, anchor=tk.NW)
    inner.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )

    row = 0
    for cvar_name, meta in cvars.items():
        if meta["category"] != cat_id:
            continue
        hint = build_cvar_row(inner, row, cvar_name, meta, variables[cvar_name])
        if hint is not None and hint_labels is not None:
            hint_labels[cvar_name] = hint
        row += 1

    return outer


def build_cvar_row(
    parent: ttk.Frame,
    row: int,
    cvar: str,
    meta: dict[str, Any],
    var: tk.Variable,
) -> ttk.Label | None:
    """Render a single cvar input row in *parent* at grid *row*.

    The row is three grid cells: bold name label, typed input widget,
    grey one-line description. All three get the same tooltip so the
    full doc appears wherever the pointer (or keyboard focus) lands.

    Returns:
        The "needs X=V" hint label when the cvar declares ``requires``
        (so the main window can recolour it), otherwise ``None``.
    """
    # Column 0: bold name plus optional badges in one frame, so the
    # badges stay glued to the name instead of forming a new column.
    name_cell = ttk.Frame(parent)
    name_cell.grid(row=row, column=0, sticky=tk.W, padx=4, pady=2)
    deprecated = bool(meta.get("deprecated"))
    name_label = ttk.Label(
        name_cell,
        text=cvar,
        # Overstrike + red is the conventional "don't use this" look.
        font=("TkDefaultFont", 9, "bold overstrike" if deprecated else "bold"),
        foreground=DEPRECATED_COLOR if deprecated else "",
    )
    name_label.pack(side=tk.LEFT)
    badges: list[ttk.Label] = []
    if deprecated:
        badges.append(ttk.Label(
            name_cell, text="deprecated",
            font=("TkDefaultFont", 7, "bold"), foreground=DEPRECATED_COLOR,
        ))
    since = meta.get("since_version")
    if since:
        # Tells admins which mod release the server needs for this cvar.
        badges.append(ttk.Label(
            name_cell, text=since,
            font=("TkDefaultFont", 7), foreground="#888",
        ))
    for badge in badges:
        badge.pack(side=tk.LEFT, padx=(4, 0))

    # Extra widgets that should carry the tooltip besides the main one
    # (the individual checkboxes of a bitmask).
    extra_anchors: list[tk.Widget] = []
    if meta["type"] == "bool":
        widget: tk.Widget = ttk.Checkbutton(
            parent, variable=var, onvalue=1, offvalue=0,
        )
    elif meta["type"] == "bitmask":
        widget, extra_anchors = build_bitmask_widget(parent, meta, var)
    elif meta["type"] == "int":
        rng = meta["range"]
        if meta.get("allow_percent"):
            # "25%" / "25%-" are legal next to numbers, which a Spinbox
            # (and the IntVar behind it) cannot hold; the main window
            # backs these cvars with a StringVar for the same reason.
            widget = ttk.Entry(parent, textvariable=var, width=12)
        elif rng:
            widget = ttk.Spinbox(
                parent, from_=rng[0], to=rng[1],
                textvariable=var, width=10,
            )
        else:
            widget = ttk.Entry(parent, textvariable=var, width=12)
    elif meta["type"] == "float":
        rng = meta["range"]
        if rng:
            widget = ttk.Spinbox(
                parent, from_=rng[0], to=rng[1], increment=0.05,
                textvariable=var, width=10,
            )
        else:
            widget = ttk.Entry(parent, textvariable=var, width=12)
    elif meta["type"] == "enum":
        widget = ttk.Combobox(
            parent, textvariable=var,
            values=meta["range"], state="readonly", width=14,
        )
    else:  # string
        show = "*" if meta.get("secret") else ""
        widget = ttk.Entry(parent, textvariable=var, show=show, width=30)

    # ``sticky=W`` keeps a tall bitmask frame aligned to the top-left of
    # its cell like the one-line widgets.
    widget.grid(row=row, column=1, sticky=tk.W, padx=4, pady=2)

    # Column 2 holds an optional requirement hint followed by the
    # description. The hint goes FIRST because the description is often
    # cut off by the pane width and the hint is the more urgent fact.
    info = ttk.Frame(parent)
    info.grid(row=row, column=2, sticky=tk.W, padx=4, pady=2)

    hint: ttk.Label | None = None
    reqs = meta.get("requires") or []
    if reqs:
        hint = ttk.Label(
            info,
            text="needs " + ", ".join(format_requirement(r) for r in reqs),
            font=("TkDefaultFont", 8, "italic"),
            foreground=HINT_COLOR_MET,
        )
        hint.pack(side=tk.LEFT, padx=(0, 6))

    desc_label = ttk.Label(
        info,
        text=meta["description"],
        font=("TkDefaultFont", 8),
        foreground="#666",
    )
    desc_label.pack(side=tk.LEFT)

    # One text, three anchors: the description column is often cut off
    # by the pane width, so the tooltip is the place to read it in full.
    tip_text = format_cvar_tooltip(cvar, meta)
    for anchor in (name_label, widget, desc_label, hint, *badges, *extra_anchors):
        if anchor is not None:
            Tooltip(anchor, tip_text)

    return hint


def build_bitmask_widget(
    parent: ttk.Frame,
    meta: dict[str, Any],
    var: tk.Variable,
) -> tuple[ttk.Frame, list[tk.Widget]]:
    """One checkbox per flag of a bitmask cvar, synced with *var*.

    *var* (an ``IntVar`` owned by the main window) stays the single
    source of truth — it is what the preview, validator and export
    read. Each checkbox gets its own ``BooleanVar``; two traces keep
    them consistent:

    * ticking a box writes the sum of the ticked flags into *var*;
    * a write to *var* from elsewhere (profile load, cfg import,
      reload) re-ticks the boxes from its bits.

    A re-entrancy guard stops the two traces from triggering each
    other. Bits of an imported value that no flag declares are not
    shown (the validator reports them as an error) and are dropped as
    soon as the admin ticks a box, which is the fix anyway.

    Returns:
        ``(frame, checkbuttons)`` — the frame goes into the grid, the
        checkbuttons get the row's tooltip too.
    """
    frame = ttk.Frame(parent)
    flags = meta.get("flags") or []
    flag_vars: list[tk.BooleanVar] = []
    buttons: list[tk.Widget] = []
    # Both lists always have the same length (one BooleanVar per flag),
    # hence zip(strict=True) below.
    # List instead of a plain bool so the nested functions can rebind
    # it without ``nonlocal`` gymnastics in two closures.
    syncing = [False]

    def current() -> int:
        """*var* as an int; 0 while the value is unreadable mid-edit."""
        try:
            return int(var.get())
        except (tk.TclError, TypeError, ValueError):
            return 0

    def boxes_to_var(*_args: object) -> None:
        if syncing[0]:
            return
        total = sum(f["value"] for f, bv in zip(flags, flag_vars, strict=True) if bv.get())
        syncing[0] = True
        try:
            var.set(total)
        finally:
            syncing[0] = False

    def var_to_boxes(*_args: object) -> None:
        if syncing[0]:
            return
        value = current()
        syncing[0] = True
        try:
            for flag, bv in zip(flags, flag_vars, strict=True):
                bv.set(bool(value & flag["value"]))
        finally:
            syncing[0] = False

    for index, flag in enumerate(flags):
        bv = tk.BooleanVar(value=bool(current() & flag["value"]))
        bv.trace_add("write", boxes_to_var)
        flag_vars.append(bv)
        # The numeric value is part of the label so admins can map the
        # boxes to the number they see in the preview / an old cfg.
        button = ttk.Checkbutton(
            frame, text=f"{flag['value']}: {flag['label']}", variable=bv,
        )
        button.grid(row=index, column=0, sticky=tk.W)
        buttons.append(button)

    zero_label = meta.get("zero_label")
    if zero_label:
        # E.g. "0 = all classes": without it an admin would read "no
        # box ticked" as "nobody".
        ttk.Label(
            frame, text=f"(none ticked = {zero_label})",
            font=("TkDefaultFont", 8, "italic"), foreground=HINT_COLOR_MET,
        ).grid(row=len(flags), column=0, sticky=tk.W)

    var.trace_add("write", var_to_boxes)
    # Keep the BooleanVars reachable from the widget tree as well, so
    # they live exactly as long as the frame (the closures above would
    # keep them alive too; this just makes the ownership explicit).
    frame.flag_vars = flag_vars  # type: ignore[attr-defined]
    return frame, buttons
