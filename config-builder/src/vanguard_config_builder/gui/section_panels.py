# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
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

0.6 layout fix (owner feedback on the first ETLegacy build): every
field shows its explanation again, as a wrapped grey line under the
input (the old third grid column was pushed out of view by the
narrower form pane). The form fills the pane width, entries stretch,
bitmask labels wrap, and the form scrolls with the mouse wheel on
every platform. Secret string cvars whose default is the ETLegacy
"no password" sentinel ``none`` show an empty field instead of four
stars (see ``display_value`` / ``stored_value``).

0.6.1 performance fix: the description / flag labels are re-wrapped
only when the page width really changed, and during a window drag only
once the drag pauses (``WRAP_DELAY_MS``), instead of on every
``<Configure>`` event. Pages are built lazily by the main window
(``gui/lazy.LazyPages``).

TODO Phase 3: highlight row red when value is out of range.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from ..core.rules import format_requirement, release_note_text

# Every visible text goes through ``_()`` (see i18n.py): literal labels
# and the catalogue texts from cvars.yaml (description, flag labels,
# zero_label). The page is rebuilt on a language switch, so translating
# once at build time is enough.
from ..i18n import _
from .color_preview import ColorPreview
from .lazy import Debouncer
from .tooltip import Tooltip, format_cvar_tooltip

# Colours of the requirement hint label: neutral grey while the
# prerequisite is met, warning orange while the field is being ignored.
HINT_COLOR_MET = "#666"
HINT_COLOR_UNMET = "#c05000"
# Name colour + badge colour for ``deprecated: true`` cvars.
DEPRECATED_COLOR = "#b00020"
# 0.8: name colour of cvars VanguardMod release builds lack or ignore
# (greyed: present in the catalogue, but usually without effect) and
# colour of their warning line (same orange as an unmet requirement).
RELEASE_NAME_COLOR = "#888"
RELEASE_HINT_COLOR = "#c05000"
# 0.9.1: name colour while a ``requires`` prerequisite is unmet (e.g.
# vg_fun_tyranny while vg_fun is 0). The row stays visible and editable
# — hiding it is exactly what made the owner think the cvar was missing
# — but the grey name plus the orange "needs vg_fun=1" line say "this
# does nothing right now".
DEPENDENT_NAME_COLOR = "#999"


def base_name_color(meta: dict[str, Any]) -> str:
    """Normal colour of a cvar's name label ("" = theme default).

    Shared by the row builder and the main window, which switches the
    name to ``DEPENDENT_NAME_COLOR`` while a requirement is unmet and
    back to this colour once it is met again.
    """
    if meta.get("deprecated"):
        # Overstrike + red is the conventional "don't use this" look.
        return DEPRECATED_COLOR
    if release_note_text(meta.get("release")):
        # Grey = not (everywhere) available in release builds (0.8).
        return RELEASE_NAME_COLOR
    return ""


# ETLegacy's "no password" value: g_password, refereePassword and
# shoutcastPassword default to it, and the game treats "none" and an
# empty string the same (g_client.c, g_referee.c, g_cvars.c).
NO_PASSWORD = "none"

# Space reserved left of a description line, so it reads as belonging
# to the field above rather than as the next field.
DESC_INDENT = 16
# Smallest wrap width used while the window is still being laid out
# (the canvas reports width 1 before it is mapped).
MIN_WRAP = 160
# Quiet time after the last width change before the labels re-wrap.
# Re-setting ``wraplength`` on every label re-lays-out the whole page;
# a window drag sends dozens of <Configure> events per second, and
# re-wrapping on each one made resizing crawl (especially on Windows,
# where every label is a native window). The first wrap of a page runs
# at once so it never shows the placeholder width.
WRAP_DELAY_MS = 60


def uses_password_sentinel(meta: dict[str, Any]) -> bool:
    """True for secret string cvars whose default is ``none``.

    Those are the cvars where the masked entry would otherwise show
    "****" on a fresh start although no password is set.
    """
    return (
        meta.get("type") == "string"
        and bool(meta.get("secret"))
        and str(meta.get("default", "")).lower() == NO_PASSWORD
    )


def display_value(meta: dict[str, Any], value: Any) -> Any:
    """Value as the input widget shows it (``none`` -> empty field)."""
    if uses_password_sentinel(meta) and str(value).strip().lower() == NO_PASSWORD:
        return ""
    return value


def stored_value(meta: dict[str, Any], value: Any) -> Any:
    """Value as the cfg gets it (empty field -> ``none``).

    The inverse of ``display_value``: an empty password field means
    "no password", which the source default spells ``none``, so a cvar
    the admin did not touch stays at its default and is left out of the
    "only changed" cfg.
    """
    if uses_password_sentinel(meta) and str(value).strip() == "":
        return meta["default"]
    return value


def wheel_steps(event: Any) -> int:
    """Scroll steps (+ = down) of a mouse-wheel event on any platform.

    X11 sends Button-4 (up) / Button-5 (down) without a delta. Windows
    sends <MouseWheel> with delta in multiples of 120, macOS with small
    deltas (often 1-3), so a non-zero delta below 120 still scrolls one
    step.
    """
    num = getattr(event, "num", None)
    if num == 4:
        return -1
    if num == 5:
        return 1
    delta = int(getattr(event, "delta", 0) or 0)
    if delta == 0:
        return 0
    steps = -delta // 120 if abs(delta) >= 120 else (-1 if delta > 0 else 1)
    return int(steps)


def build_category_tab(
    parent: tk.Widget,
    cat_id: str,
    cvars: dict[str, dict[str, Any]],
    variables: dict[str, tk.Variable],
    hint_labels: dict[str, ttk.Label] | None = None,
    name_labels: dict[str, ttk.Label] | None = None,
) -> ttk.Frame:
    """Build a scrollable form for every cvar in *cat_id*.

    Args:
        parent: The container holding the page (the main window's
            content frame; one page per category, raised on select).
        cat_id: The category identifier (e.g. ``"network"``); only
            cvars whose ``meta["category"]`` matches end up in the
            page.
        cvars: The flat cvar metadata dict (the v0.1.0 ``CVARS``
            shape).
        variables: Pre-built ``tk.Variable`` instances keyed by cvar
            name. The main window owns these so the same variable
            backs both the GUI input and the live preview's read.
        hint_labels: Optional out-parameter. When given, the
            requirement hint label of every cvar that declares
            ``requires`` is stored here by cvar name, so the caller
            can recolour it as values change.
        name_labels: Optional out-parameter (0.9.1). The bold name
            label of every cvar row, by cvar name. The main window
            greys the name while a ``requires`` prerequisite is unmet
            and uses the label as the jump target of "Find cvar"
            (Ctrl+F): its parent chain is name cell -> form frame ->
            canvas, which is all it needs to scroll the row into view.

    Returns:
        The outer frame (canvas + scrollbar).
    """
    outer = ttk.Frame(parent)

    canvas = tk.Canvas(outer, highlightthickness=0)
    scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    inner = ttk.Frame(canvas, padding=(4, 4, 8, 8))
    window = canvas.create_window((0, 0), window=inner, anchor=tk.NW)
    # Column 1 (the input) takes the spare width, so entries and the
    # wrapped bitmask labels use the whole pane instead of a fixed 30
    # characters.
    inner.columnconfigure(1, weight=1)
    inner.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )

    # Labels whose wraplength follows the pane width:
    # (label, offset) with offset = what to subtract from the canvas
    # width; None as offset means "subtract the name column too"
    # (bitmask flag labels live in column 1).
    wrapped: list[tuple[ttk.Label, int | None]] = []

    # Canvas width the labels were last wrapped for; 0 = never wrapped.
    wrapped_width = [0]

    def rewrap() -> None:
        """Fit every wrapped label to the current canvas width."""
        try:
            if not canvas.winfo_exists():
                return  # page destroyed (rebuild) before the timer fired
            canvas_w = canvas.winfo_width()
        except tk.TclError:
            return  # whole window already gone
        if canvas_w <= 1 or canvas_w == wrapped_width[0]:
            return
        wrapped_width[0] = canvas_w
        bbox = inner.grid_bbox(0, 0)
        name_w = bbox[2] if bbox else 150
        for label, offset in wrapped:
            if offset is None:
                width = canvas_w - name_w - 60
            else:
                width = canvas_w - offset
            label.configure(wraplength=max(MIN_WRAP, width))

    rewrap_later = Debouncer(canvas.after, canvas.after_cancel, WRAP_DELAY_MS, rewrap)
    # Width the form frame was last stretched to.
    form_width = [0]

    def on_canvas_resize(event: Any) -> None:
        # Height-only changes (and repeats of the same width) need no
        # work at all: neither the form width nor the wrapping depends
        # on the height.
        if event.width == form_width[0]:
            return
        form_width[0] = event.width
        # Make the form exactly as wide as the visible canvas: without
        # this the inner frame keeps its requested width and either
        # gets cut off or leaves the stretchable column unused. Cheap,
        # so it follows the drag live.
        canvas.itemconfigure(window, width=event.width)
        if wrapped_width[0] == 0:
            rewrap()  # first layout of the page: wrap right away
        else:
            rewrap_later.schedule()

    canvas.bind("<Configure>", on_canvas_resize)

    # Mouse wheel: bound globally only while the pointer is over this
    # page, so the preview text and the other (hidden) pages keep their
    # own scrolling. Scrolls only when the form is taller than the view.
    def on_wheel(event: Any) -> None:
        if canvas.yview() == (0.0, 1.0):
            return
        steps = wheel_steps(event)
        if steps:
            canvas.yview_scroll(steps, "units")

    def bind_wheel(_event: Any) -> None:
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind_all(seq, on_wheel)

    def unbind_wheel(_event: Any) -> None:
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.unbind_all(seq)

    outer.bind("<Enter>", bind_wheel)
    outer.bind("<Leave>", unbind_wheel)

    row = 0
    for cvar_name, meta in cvars.items():
        if meta["category"] != cat_id:
            continue
        hint = build_cvar_row(
            inner, row, cvar_name, meta, variables[cvar_name], wrapped,
            name_labels,
        )
        if hint is not None and hint_labels is not None:
            hint_labels[cvar_name] = hint
        # Each cvar uses two grid rows: input row + description row.
        row += 2

    # 0.10.1 (owner: "when my mouse is over an input field I can't
    # scroll anymore"): ttk.Spinbox and ttk.Combobox have class bindings
    # for the wheel that step the value / the selection — the wheel over
    # a number field silently changed it (sv_fps 20 -> 19, netcode
    # profile public -> custom) instead of only scrolling the form. A
    # binding on the widget itself runs before the class binding;
    # scrolling the page there and returning "break" skips the class
    # binding (and the global one, which would scroll a second time).
    # Plain entries get the same binding so every field behaves alike.
    def wheel_scrolls_page(event: Any) -> str:
        on_wheel(event)
        return "break"

    for field in _descendants(inner):
        if isinstance(field, (ttk.Spinbox, ttk.Combobox, ttk.Entry)):
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                field.bind(seq, wheel_scrolls_page)

    return outer


def _descendants(widget: tk.Misc) -> list[tk.Misc]:
    """All widgets below *widget* (bitmask blocks nest their inputs)."""
    out: list[tk.Misc] = []
    for child in widget.winfo_children():
        out.append(child)
        out.extend(_descendants(child))
    return out


def build_cvar_row(
    parent: ttk.Frame,
    row: int,
    cvar: str,
    meta: dict[str, Any],
    var: tk.Variable,
    wrapped: list[tuple[ttk.Label, int | None]] | None = None,
    name_labels: dict[str, ttk.Label] | None = None,
) -> ttk.Label | None:
    """Render one cvar in *parent* at grid rows *row* and *row* + 1.

    Row *row*: bold name (with badges) and the typed input widget.
    Row *row* + 1: optional requirement hint and the description, a
    wrapped grey line across the full width, so every field carries its
    explanation (owner requirement). Every part gets the same tooltip
    with the full text, default and range/flags.

    Args:
        wrapped: Out-parameter of ``build_category_tab``: labels that
            must re-wrap when the pane width changes.
        name_labels: Optional out-parameter (0.9.1, see
            ``build_category_tab``): receives this row's name label.

    Returns:
        The "needs X=V" hint label when the cvar declares ``requires``
        (so the main window can recolour it), otherwise ``None``.
    """
    if wrapped is None:
        wrapped = []
    # Column 0: bold name plus optional badges in one frame, so the
    # badges stay glued to the name instead of forming a new column.
    name_cell = ttk.Frame(parent)
    name_cell.grid(row=row, column=0, sticky=tk.NW, padx=4, pady=(6, 0))
    deprecated = bool(meta.get("deprecated"))
    release_note = release_note_text(meta.get("release"))
    name_label = ttk.Label(
        name_cell,
        text=cvar,
        # Colour rules live in base_name_color (deprecated red, release
        # grey); the main window may grey it further (unmet requirement).
        font=("TkDefaultFont", 9, "bold overstrike" if deprecated else "bold"),
        foreground=base_name_color(meta),
    )
    name_label.pack(side=tk.LEFT)
    if name_labels is not None:
        name_labels[cvar] = name_label
    badges: list[ttk.Label] = []
    if deprecated:
        badges.append(ttk.Label(
            name_cell, text=_("deprecated"),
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
    # (the individual checkboxes and labels of a bitmask).
    extra_anchors: list[tk.Widget] = []
    # Narrow widgets (checkbox, spinbox, combobox) stay at their natural
    # size on the left; text entries and the bitmask block stretch.
    sticky = tk.W
    if meta["type"] == "bool":
        widget: tk.Widget = ttk.Checkbutton(
            parent, variable=var, onvalue=1, offvalue=0,
        )
    elif meta["type"] == "bitmask":
        widget, extra_anchors = build_bitmask_widget(parent, meta, var, wrapped)
        sticky = tk.EW
    elif meta["type"] == "int":
        rng = meta["range"]
        if meta.get("allow_percent"):
            # "25%" / "25%-" are legal next to numbers, which a Spinbox
            # (and the IntVar behind it) cannot hold; the main window
            # backs these cvars with a StringVar for the same reason.
            widget = ttk.Entry(parent, textvariable=var, width=12)
        elif rng:
            # allow_zero (0.8, vg_fun_gravity): the spinbox must reach 0
            # = off; values in the gap 1..lo-1 are left to the validator,
            # which reports them in the live status line.
            widget = ttk.Spinbox(
                parent, from_=0 if meta.get("allow_zero") else rng[0], to=rng[1],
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
        sticky = tk.EW

    widget.grid(row=row, column=1, sticky=sticky, padx=4, pady=(6, 0))

    # Description row: hint first (the more urgent fact), then the
    # explanation, both wrapped to the pane width.
    info = ttk.Frame(parent)
    info.grid(row=row + 1, column=0, columnspan=2, sticky=tk.EW,
              padx=(4 + DESC_INDENT, 4), pady=(1, 4))

    # 0.10.2: ET colour preview for values the game shows with ^ codes;
    # follows every change of the variable (typing, profile, cfg import).
    if meta["type"] == "string" and meta.get("color_codes") and not meta.get("secret"):
        preview = ColorPreview(info)
        preview.pack(side=tk.TOP, anchor=tk.W, fill=tk.X, pady=(0, 2))
        preview.set(str(var.get()))
        var.trace_add("write", lambda *_a, p=preview, v=var: p.set(str(v.get())))

    # 0.8: release-build note first: when the server does not even know
    # the cvar, that matters more than any requirement or description.
    release_label: ttk.Label | None = None
    if release_note:
        release_label = ttk.Label(
            info, text=release_note,
            font=("TkDefaultFont", 8, "bold italic"),
            foreground=RELEASE_HINT_COLOR,
        )
        release_label.pack(side=tk.TOP, anchor=tk.W)

    hint: ttk.Label | None = None
    reqs = meta.get("requires") or []
    if reqs:
        hint = ttk.Label(
            info,
            text=_("needs {requirements}").format(
                requirements=", ".join(format_requirement(r) for r in reqs),
            ),
            font=("TkDefaultFont", 8, "italic"),
            foreground=HINT_COLOR_MET,
        )
        hint.pack(side=tk.TOP, anchor=tk.W)

    desc_label = ttk.Label(
        info,
        text=_(meta["description"]),
        font=("TkDefaultFont", 8),
        foreground="#555",
        justify=tk.LEFT,
        wraplength=400,  # replaced on the first canvas resize
    )
    desc_label.pack(side=tk.TOP, anchor=tk.W, fill=tk.X)
    wrapped.append((desc_label, DESC_INDENT + 40))

    # One text for every part of the row: full description, default,
    # range/flags, since_version.
    tip_text = format_cvar_tooltip(cvar, meta)
    for anchor in (name_label, widget, desc_label, hint, release_label, *badges, *extra_anchors):
        if anchor is not None:
            Tooltip(anchor, tip_text)

    return hint


def build_bitmask_widget(
    parent: ttk.Frame,
    meta: dict[str, Any],
    var: tk.Variable,
    wrapped: list[tuple[ttk.Label, int | None]] | None = None,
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

    Each flag is a text-less checkbutton plus a separate label, because
    ttk checkbuttons cannot wrap their text; the labels go into
    *wrapped* so they re-wrap with the pane, and clicking a label
    toggles its box like a normal checkbutton caption.

    Returns:
        ``(frame, widgets)`` — the frame goes into the grid, the
        checkbuttons and labels get the row's tooltip too.
    """
    if wrapped is None:
        wrapped = []
    frame = ttk.Frame(parent)
    frame.columnconfigure(1, weight=1)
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
        button = ttk.Checkbutton(frame, variable=bv)
        button.grid(row=index, column=0, sticky=tk.NW)
        label = ttk.Label(
            frame, text=f"{flag['value']}: {_(flag['label'])}",
            justify=tk.LEFT, wraplength=300,
        )
        label.grid(row=index, column=1, sticky=tk.W)
        # Default argument binds this flag's variable, not the loop's last.
        label.bind("<Button-1>", lambda _e, b=bv: b.set(not b.get()))
        wrapped.append((label, None))
        buttons.extend((button, label))

    zero_label = meta.get("zero_label")
    if zero_label:
        # E.g. "0 = all classes": without it an admin would read "no
        # box ticked" as "nobody".
        ttk.Label(
            frame, text=_("(none ticked = {label})").format(label=_(zero_label)),
            font=("TkDefaultFont", 8, "italic"), foreground=HINT_COLOR_MET,
        ).grid(row=len(flags), column=0, columnspan=2, sticky=tk.W)

    var.trace_add("write", var_to_boxes)
    # Keep the BooleanVars reachable from the widget tree as well, so
    # they live exactly as long as the frame (the closures above would
    # keep them alive too; this just makes the ownership explicit).
    frame.flag_vars = flag_vars  # type: ignore[attr-defined]
    return frame, buttons
