# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Editor page for the admin levels file (``vg_adminlevels.cfg``, 0.7).

The VanguardMod admin system reads its level definitions (number, name,
greeting, permissions) from a text file next to the server config (mod
``docs/ADMIN.md``, "GUI plan" b). This page edits that file: a list of
levels on the left, the selected level's fields and one checkbox per
permission on the right, validation messages and import/export below.

Design notes:

* The levels live in ``AdminLevelsState`` (owned by the main window),
  not in the widgets. The page is built lazily and destroyed on every
  language switch or data reload (``gui/lazy.LazyPages``, main window
  ``_rebuild_editor``); keeping the state outside means no edit is lost
  when that happens.
* Ticking a checkbox rewrites the level's permissions as a canonical
  ``flags`` line (``AdminLevel.set_permissions``). A level imported with
  ``letters`` keeps that notation until a box of it is changed.
* All parsing, checking and writing is in ``core/admin_levels.py``, so
  the CLI's ``admin-levels`` subcommand and this page agree exactly.
* The admin **database** ``vg_admin.db`` is never written here: the
  server owns it (admins, bans, mutes, warnings).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..core.admin_levels import (
    DEFAULT_FILENAME,
    PERMISSION_LABELS,
    PERMISSIONS,
    AdminLevel,
    check_file,
    default_levels,
    format_greeting,
    letters_of,
    safe_file_name,
    validate_levels,
    write_levels,
)
from ..core.issues import errors_only, sort_by_severity, summarize
from ..i18n import _
from .color_preview import ColorPreview
from .tooltip import Tooltip

# Nav-list id of this page. The leading "__" cannot occur in a
# cvars.yaml category id, so it never collides with a category page.
PAGE_ID = "__adminlevels"
# Colours of the validation line (same meaning as in the preview pane).
COLOR_OK = "#2e7d32"
COLOR_WARNING = "#c05000"
COLOR_ERROR = "#b00020"
# Player name used in the greeting preview.
SAMPLE_PLAYER = "Player"
# Columns of the permission checkbox grid. Three short "name (letter)"
# boxes per row fit the form pane at the default window size; what a
# permission grants is in the box's tooltip. (The first build showed
# the description in the box text: the second column was cut off.)
PERM_COLUMNS = 3


@dataclass
class AdminLevelsState:
    """Everything the page edits; survives page rebuilds.

    Attributes:
        levels: the level list being edited (starts as the mod defaults,
            the same file the server would write on first start).
        selected: index into ``levels`` of the level shown on the right.
        write_with_cfg: whether "Export server.cfg" also writes the
            levels file next to it (checkbox on the page).
    """

    levels: list[AdminLevel] = field(default_factory=default_levels)
    selected: int = 0
    write_with_cfg: bool = True

    def issues(self) -> list[str]:
        """Validation issues of the current level list."""
        return validate_levels(self.levels)


def levels_file_name(value: object) -> str:
    """File name to write the levels file under, from ``vg_adminlevels``.

    The mod falls back to ``vg_adminlevels.cfg`` when the cvar holds an
    unsafe name, so the export does the same instead of writing a file
    the server would never read.
    """
    text = str(value or "")
    return text if safe_file_name(text) else DEFAULT_FILENAME


def build_admin_levels_page(
    parent: tk.Widget,
    state: AdminLevelsState,
    file_name: Callable[[], str],
) -> ttk.Frame:
    """Build the editor page as a child of *parent* (the page stack).

    Args:
        parent: the shared page cell of the main window.
        state: the levels being edited (kept by the main window).
        file_name: returns the current levels file name (from the
            ``vg_adminlevels`` field), used as the export default.
    """
    page = ttk.Frame(parent, padding=8)
    page.columnconfigure(1, weight=1)

    intro = ttk.Label(
        page,
        text=_("Levels of the admin system: number, name, greeting and the commands each level "
               "may use. Saved as the levels file (vg_adminlevels) in the mod's home directory; "
               "the admin database (vg_admin.db) is managed by the server and not edited here."),
        foreground="#555", justify=tk.LEFT, wraplength=500,
    )
    intro.grid(row=0, column=0, columnspan=2, sticky=tk.EW, pady=(0, 8))

    # ---- Left: level list + list actions ---------------------------------
    left = ttk.Frame(page)
    left.grid(row=1, column=0, sticky=tk.NS, padx=(0, 10))
    left.rowconfigure(0, weight=1)
    tree = ttk.Treeview(left, columns=("level", "name"), show="headings",
                        selectmode="browse", height=7)
    tree.heading("level", text=_("Level"))
    tree.heading("name", text=_("Name"))
    tree.column("level", width=60, anchor=tk.E, stretch=False)
    tree.column("name", width=150)
    tree.grid(row=0, column=0, columnspan=2, sticky=tk.NSEW)

    # ---- Right: fields of the selected level -----------------------------
    right = ttk.Frame(page)
    right.grid(row=1, column=1, sticky=tk.NSEW)
    right.columnconfigure(1, weight=1)

    level_var = tk.StringVar()
    name_var = tk.StringVar()
    greeting_var = tk.StringVar()
    ttk.Label(right, text=_("Level number")).grid(row=0, column=0, sticky=tk.W, pady=2)
    ttk.Spinbox(right, from_=0, to=999999, textvariable=level_var, width=10).grid(
        row=0, column=1, sticky=tk.W, pady=2)
    ttk.Label(right, text=_("Name")).grid(row=1, column=0, sticky=tk.W, pady=2)
    ttk.Entry(right, textvariable=name_var).grid(row=1, column=1, sticky=tk.EW, pady=2)
    ttk.Label(right, text=_("Greeting")).grid(row=2, column=0, sticky=tk.W, pady=2)
    ttk.Entry(right, textvariable=greeting_var).grid(row=2, column=1, sticky=tk.EW, pady=2)
    # Preview of the greeting with [n]/[l] filled in, plus the letter
    # string of the current permissions (admins used to letter-based
    # systems read levels that way).
    # Under both columns and wrapped: a greeting can be long, and in the
    # narrow fields column the text was cut off.
    # 0.10.2: the greeting is drawn in the game's colours ([n]/[l]
    # filled in); "(no greeting)" stays a plain label (a UI note).
    greeting_box = ttk.Frame(right)
    greeting_box.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=(4, 0))
    greeting_preview = ColorPreview(greeting_box, width=30, wrap=True)
    no_greeting = ttk.Label(greeting_box, text=_("(no greeting)"), foreground="#555")
    letters_label = ttk.Label(right, foreground="#555", wraplength=200, justify=tk.LEFT)
    letters_label.grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=(0, 4))

    # Full width below list and fields, so the grid gets the whole pane.
    perms_frame = ttk.LabelFrame(page, text=_("Permissions"))
    perms_frame.grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=(8, 0))
    perm_vars: dict[str, tk.BooleanVar] = {}
    rows = (len(PERMISSIONS) + PERM_COLUMNS - 1) // PERM_COLUMNS
    for col in range(PERM_COLUMNS):
        perms_frame.columnconfigure(col, weight=1, uniform="perm")
    for i, (name, letter) in enumerate(PERMISSIONS):
        var = tk.BooleanVar(value=False)
        perm_vars[name] = var
        # Column-major order, so the table order reads top to bottom.
        # Name and letter exactly as written in the file.
        box = ttk.Checkbutton(perms_frame, variable=var, text=f"{name} ({letter})")
        box.grid(row=i % rows, column=i // rows, sticky=tk.W, padx=4)
        Tooltip(box, _(PERMISSION_LABELS[name]))

    # ---- Bottom: validation + file actions -------------------------------
    status = ttk.Label(page, justify=tk.LEFT, wraplength=500)
    status.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=(8, 4))
    bottom = ttk.Frame(page)
    bottom.grid(row=4, column=0, columnspan=2, sticky=tk.EW)

    wrap_width = 0

    def rewrap(event: tk.Event) -> None:
        # Long texts follow the page width (a fixed wraplength was cut
        # off in the narrower form pane). Only on a real width change,
        # like section_panels.rewrap, to avoid needless re-layouts.
        nonlocal wrap_width
        width = max(200, event.width - 20)
        if width != wrap_width:
            wrap_width = width
            intro.configure(wraplength=width)
            status.configure(wraplength=width)

    page.bind("<Configure>", rewrap)
    with_cfg_var = tk.BooleanVar(value=state.write_with_cfg)

    # Set while the fields are being filled from the model, so their
    # traces do not write the same values straight back (and do not
    # canonicalise an imported level's notation just by selecting it).
    loading = False

    def current() -> AdminLevel | None:
        if 0 <= state.selected < len(state.levels):
            return state.levels[state.selected]
        return None

    def refresh_list() -> None:
        """Re-fill the level list from the model, keeping the selection."""
        tree.delete(*tree.get_children())
        for idx, lvl in enumerate(state.levels):
            tree.insert("", tk.END, iid=str(idx), values=(lvl.level, lvl.name))
        if current() is not None:
            tree.selection_set(str(state.selected))
            tree.see(str(state.selected))

    def refresh_status() -> None:
        """Show the validation result of the whole level list."""
        issues = state.issues()
        if not issues:
            status.configure(text=_("Levels file OK ({count} levels)").format(
                count=len(state.levels)), foreground=COLOR_OK)
            return
        lines = [summarize(issues)] + [f"• {i}" for i in sort_by_severity(issues)[:6]]
        color = COLOR_ERROR if errors_only(issues) else COLOR_WARNING
        status.configure(text="\n".join(lines), foreground=color)

    def refresh_derived() -> None:
        """Update the greeting preview and the letters line."""
        lvl = current()
        if lvl is None:
            greeting_preview.pack_forget()
            no_greeting.pack_forget()
            letters_label.configure(text="")
            return
        if lvl.greeting:
            no_greeting.pack_forget()
            greeting_preview.set(format_greeting(lvl.greeting, SAMPLE_PLAYER, lvl.name))
            greeting_preview.pack(side=tk.TOP, anchor=tk.W, fill=tk.X)
        else:
            greeting_preview.pack_forget()
            no_greeting.pack(side=tk.TOP, anchor=tk.W)
        letters_label.configure(text=_("Letters: {letters}").format(
            letters=letters_of(lvl.permissions()) or "-"))

    def load_fields() -> None:
        """Fill the right side from the selected level."""
        nonlocal loading
        lvl = current()
        loading = True
        try:
            level_var.set(str(lvl.level) if lvl else "")
            name_var.set(lvl.name if lvl else "")
            greeting_var.set(lvl.greeting if lvl else "")
            perms = lvl.permissions() if lvl else set()
            for name, var in perm_vars.items():
                var.set(name in perms)
        finally:
            loading = False
        refresh_derived()

    def on_select(_event: object = None) -> None:
        sel = tree.selection()
        if sel and int(sel[0]) != state.selected:
            state.selected = int(sel[0])
            load_fields()

    def on_field(*_args: object) -> None:
        """A text field changed: write it into the model."""
        lvl = current()
        if loading or lvl is None:
            return
        text = level_var.get().strip()
        # Only a complete number is taken over; while the admin is
        # typing (empty field) the old number stays.
        if text.isdigit():
            lvl.level = int(text)
        lvl.name = name_var.get()
        lvl.greeting = greeting_var.get()
        tree.item(str(state.selected), values=(lvl.level, lvl.name))
        refresh_derived()
        refresh_status()

    def on_perm(*_args: object) -> None:
        """A checkbox changed: rewrite the level's flags from all boxes."""
        lvl = current()
        if loading or lvl is None:
            return
        lvl.set_permissions({n for n, v in perm_vars.items() if v.get()})
        refresh_derived()
        refresh_status()

    def select_index(idx: int) -> None:
        state.selected = max(0, min(idx, len(state.levels) - 1))
        refresh_list()
        load_fields()
        refresh_status()

    def add_level() -> None:
        # Next free number above the highest one, empty permissions:
        # a new level should not grant anything by accident.
        number = max((lv.level for lv in state.levels), default=-1) + 1
        # English like the mod's default names: level names are what
        # players read in game (!admintest), not part of the tool's UI.
        state.levels.append(AdminLevel(number, "New level"))
        select_index(len(state.levels) - 1)

    def duplicate_level() -> None:
        lvl = current()
        if lvl is None:
            return
        number = max(lv.level for lv in state.levels) + 1
        state.levels.append(AdminLevel(number, lvl.name, lvl.greeting, lvl.letters, lvl.flags))
        select_index(len(state.levels) - 1)

    def remove_level() -> None:
        if current() is None:
            return
        del state.levels[state.selected]
        select_index(state.selected)

    def reset_defaults() -> None:
        if not messagebox.askyesno(
            _("Default levels"),
            _("Replace all levels with the six default levels of the mod?"),
            parent=page,
        ):
            return
        state.levels[:] = default_levels()
        select_index(0)

    def import_file() -> None:
        path = filedialog.askopenfilename(
            parent=page, title=_("Import levels file"),
            filetypes=[(_("Config files"), "*.cfg"), (_("All files"), "*.*")],
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror(_("Import failed"), str(exc), parent=page)
            return
        levels, issues = check_file(text)
        state.levels[:] = levels
        select_index(0)
        # Parse problems (dropped sections, bad lines) are not visible
        # in the model any more, so report them once here.
        if issues:
            messagebox.showwarning(
                _("Import"),
                _("Imported {count} levels from\n{path}\n\n{issues}").format(
                    count=len(levels), path=path,
                    issues="\n".join(str(i) for i in sort_by_severity(issues)[:12])),
                parent=page,
            )

    def export_file() -> None:
        path = filedialog.asksaveasfilename(
            parent=page, title=_("Save levels file"),
            defaultextension=".cfg", initialfile=Path(file_name()).name,
            filetypes=[(_("Config files"), "*.cfg"), (_("All files"), "*.*")],
        )
        if not path:
            return
        if save_levels_file(page, state, Path(path)):
            messagebox.showinfo(_("Export"), _("Saved to\n{path}").format(path=path), parent=page)

    def on_with_cfg(*_args: object) -> None:
        state.write_with_cfg = bool(with_cfg_var.get())

    actions = ttk.Frame(left)
    actions.grid(row=1, column=0, sticky=tk.EW, pady=(6, 0))
    for col, (label, cmd) in enumerate((
        (_("Add"), add_level),
        (_("Duplicate"), duplicate_level),
        (_("Remove"), remove_level),
    )):
        ttk.Button(actions, text=label, command=cmd, width=10).grid(row=0, column=col, padx=1)
    ttk.Button(left, text=_("Default levels"), command=reset_defaults).grid(
        row=2, column=0, sticky=tk.EW, pady=(4, 0))

    ttk.Button(bottom, text=_("Import levels file..."), command=import_file).pack(side=tk.LEFT)
    ttk.Button(bottom, text=_("Export levels file..."), command=export_file).pack(
        side=tk.LEFT, padx=6)
    # Own row: next to the two buttons it was cut off in German.
    ttk.Checkbutton(
        page, variable=with_cfg_var,
        text=_("Also write it next to server.cfg on export"),
    ).grid(row=5, column=0, columnspan=2, sticky=tk.W, pady=(4, 0))

    tree.bind("<<TreeviewSelect>>", on_select)
    for var in (level_var, name_var, greeting_var):
        var.trace_add("write", on_field)
    for var in perm_vars.values():
        var.trace_add("write", on_perm)
    with_cfg_var.trace_add("write", on_with_cfg)

    select_index(state.selected)
    return page


def save_levels_file(parent: tk.Misc, state: AdminLevelsState, path: Path,
                     confirm_overwrite: bool = False) -> bool:
    """Write the levels to *path* after validation; report the outcome.

    Refuses to write while the levels have errors (the server would
    drop or cut parts of them). With *confirm_overwrite* an existing,
    different file is only replaced after a yes/no question — used by
    the automatic write next to server.cfg, which the admin did not
    point at this particular file.

    Returns:
        True when the file was written (or already identical).
    """
    issues = state.issues()
    if errors_only(issues):
        messagebox.showerror(
            _("Levels file not written"),
            _("The admin levels have errors; fix them on the \"Admin levels file\" page:\n\n{issues}").format(
                issues="\n".join(str(i) for i in errors_only(issues)[:8])),
            parent=parent,
        )
        return False
    text = write_levels(state.levels)
    try:
        if path.is_file():
            old = path.read_text(encoding="utf-8", errors="replace")
            if old == text:
                return True
            if confirm_overwrite and not messagebox.askyesno(
                _("Levels file exists"),
                _("{path} already exists and differs from the levels in the editor. "
                  "Replace it?").format(path=path),
                parent=parent,
            ):
                return False
        # The levels file name may contain a sub directory
        # (vg_adminlevels "admin/levels.cfg").
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        messagebox.showerror(_("Export failed"), str(exc), parent=parent)
        return False
    return True
