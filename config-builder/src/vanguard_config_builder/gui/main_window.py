# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Top-level GUI controller.

``ConfigBuilderApp`` orchestrates the v0.1.0 widget layout — paned
window with tabbed editor on the left, live cfg preview + validation
status on the right — using the factories in
``section_panels`` and ``cfg_preview``. The class itself is light;
heavy lifting (rendering, parsing, validating) lives in the
package's wrapper functions which delegate to ``core/``.

M9 split-out from the v0.1.0 single-file ``main.py``.

Phase 3: File → "Reload cvars & profiles" (Ctrl+R) re-reads the YAML
files and rebuilds the editor in place, keeping the values the admin
has already entered.

Help → About opens the custom dialog from ``about.py``; ``run_gui``
sets the VanguardMod logo as window icon (``branding.py``).

0.6 layout fix: the 17 categories are a left-aligned, equal-width list
(``ttk.Treeview``) instead of vertical notebook tabs, which Tk drew
right-aligned with ragged widths. Selecting an entry raises that
category's page. The form side gets about 60 % of the window width.
Password fields that hold ETLegacy's "no password" value ``none`` are
shown empty (``section_panels.display_value``).

0.7 i18n: every visible text goes through ``i18n._()`` (English /
German). "Language / Sprache" in the menu bar switches the language at
runtime: the editor is torn down and rebuilt like after a data reload
(values and selected category kept), and the choice is saved to the
user's settings.json (``i18n.save_language``).

0.6.1 performance fix (owner report: "massive performance problems"
since 0.6.0's 325 cvars / ~2000 widgets): category pages are built on
first selection and only the selected one stays mapped
(``gui/lazy.LazyPages``); the preview / validation refresh after an
edit is debounced (``gui/lazy.Debouncer``), so a burst of variable
writes — typing, a profile load, a cfg import — costs one refresh
instead of one per write.

0.7 admin system: a "Server Admin" category with the vg_admin* cvars
and, listed right below it, the "Admin levels file" editor
(``admin_levels_page``). The editor is one more LazyPages key (built on
first selection like a category page); its levels live in
``self._admin_levels`` so a rebuild does not lose them. "Export
server.cfg" also writes the levels file next to the cfg unless the
admin unticked that on the page or set vg_admin 0.

TODO Phase 3: switch tkinter → customtkinter for a modern look.
TODO Phase 3: settings dialog, recent-files menu.
(Hover tooltips landed in Phase 3 — see ``tooltip.py``.)
TODO Phase 4: drag-and-drop import; multi-server tab mode.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from .. import (
    CATEGORIES,
    CVARS,
    PROFILES,
    RULES,
    __version__,
    generate_cfg,
    i18n,
    parse_cfg,
    reload_data,
    validate,
)
from ..core.rules import requirement_met
from ..i18n import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, _
from .about import show_about_dialog
from .admin_levels_page import PAGE_ID as ADMIN_LEVELS_PAGE
from .admin_levels_page import (
    AdminLevelsState,
    build_admin_levels_page,
    levels_file_name,
    save_levels_file,
)
from .branding import apply_window_icon
from .cfg_preview import PreviewWidgets, build_preview_panel, render_preview
from .find_dialog import show_find_dialog
from .lazy import Debouncer, LazyPages
from .section_panels import (
    DEPENDENT_NAME_COLOR,
    HINT_COLOR_MET,
    HINT_COLOR_UNMET,
    base_name_color,
    build_category_tab,
    display_value,
    stored_value,
)

# Share of the window width the form side gets at start (the rest is
# the cfg preview). The form needs the room: input plus wrapped
# description per field, next to the category list.
FORM_SHARE = 0.6
# Width in pixels of the category list on the left.
NAV_WIDTH = 190
# Label of the language menu. Bilingual and never translated, so a user
# stuck in a language they cannot read still finds the way back.
LANGUAGE_MENU_LABEL = "Language / Sprache"
# Quiet time after the last edit before the cfg preview and validation
# are rebuilt. One refresh regenerates the whole cfg, validates all 325
# cvars and replaces the preview text; doing that on every keystroke
# (and 300 times in a row on a profile load) is what made typing lag.
# 100 ms is below what reads as "delayed" but merges fast typing.
REFRESH_DELAY_MS = 100
# 0.7: the admin levels editor is listed right after this category.
ADMIN_CATEGORY = "admin"
# 0.9.1: background the cvar name blinks in after a "Find cvar" jump.
FIND_HIGHLIGHT = "#ffe066"


class ConfigBuilderApp:
    """Top-level GUI controller wired up against the package's data."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        # Product name + version: a brand, the same in every language.
        self.root.title(f"VanguardMod Config Builder v{__version__}")
        # Wider than the 0.5 window (1100x720): the form shows a
        # description under every field and the category list.
        self.root.geometry("1320x860")
        self.root.minsize(900, 600)

        # Coalesces the variable traces into one preview refresh; created
        # before _build_vars because the traces call it.
        self._refresh_debounce = Debouncer(
            root.after, root.after_cancel, REFRESH_DELAY_MS, self._refresh_preview,
        )

        # Live values, keyed by cvar (see ``_build_vars``).
        self.vars: dict[str, tk.Variable] = {}
        self._build_vars()

        # Holds the English profile key (cfg header comments stay
        # English); only its on-screen form is translated.
        self.current_profile_name = tk.StringVar(value="custom")
        # Radio-button state of the language menu.
        self._lang_var = tk.StringVar(value=i18n.get_language())
        self._preview: PreviewWidgets | None = None
        # "needs X=V" hint labels of cvars with ``requires``, keyed by
        # cvar name; filled by build_category_tab, recoloured on every
        # refresh so the admin sees which fields are currently ignored.
        self._hint_labels: dict[str, ttk.Label] = {}
        # 0.9.1: bold name label of every built cvar row, by cvar name.
        # Greyed while a requirement is unmet (_update_requirement_hints)
        # and used as the scroll target of "Find cvar" (_goto_cvar).
        # Only rows of pages built so far are in here (pages are lazy).
        self._name_labels: dict[str, ttk.Label] = {}
        # The open "Find cvar" window, so Ctrl+F re-focuses it instead
        # of stacking a second one.
        self._find_window: tk.Toplevel | None = None
        # Top-level layout container, the category list and one page
        # per category (keyed by category id); kept so ``_reload_data``
        # can tear the editor down and rebuild it.
        self._paned: ttk.PanedWindow | None = None
        self._nav: ttk.Treeview | None = None
        # Built lazily, one per category, see _build_layout.
        self._pages: LazyPages[ttk.Frame] | None = None
        # Last paned-window width the sash was placed for (_place_sash).
        self._sash_width = 0
        # 0.7: levels edited on the "Admin levels" page. Owned here, not
        # by the page, because the page is destroyed on every rebuild
        # (language switch, Ctrl+R) and must not lose the admin's edits.
        self._admin_levels = AdminLevelsState()

        self._build_menu()
        self._build_layout()
        self._refresh_preview()

        # Keyboard shortcut for the reload action (shown in the menu).
        self.root.bind("<Control-r>", lambda _e: self._reload_data())
        # 0.9.1: search across all categories (owner could not find
        # vg_fun_tyranny on the 199-cvar Fun page). Lower and upper
        # case, so it also works with Caps Lock on.
        self.root.bind("<Control-f>", lambda _e: self._open_find())
        self.root.bind("<Control-F>", lambda _e: self._open_find())

    def _build_vars(self, previous: dict[str, Any] | None = None) -> None:
        """(Re)create one ``tk.Variable`` per cvar in ``CVARS``.

        Variables are what the input widgets bind to; the write trace
        pushes every edit into the live preview.

        Args:
            previous: Values to carry over (used by the reload action).
                Cvars present in both the old and the new database keep
                the admin's value; new cvars start at their default.
        """
        previous = previous or {}
        self.vars = {}
        for cvar, meta in CVARS.items():
            # Widgets hold the *display* form (empty instead of "none"
            # for password fields); _collect_values maps it back.
            value = display_value(meta, previous.get(cvar, meta["default"]))
            v: tk.Variable
            # Integers (incl. bitmasks, whose checkboxes write the sum)
            # get an IntVar. int cvars with ``allow_percent`` need a
            # StringVar: "25%" is a legal team limit an IntVar can't hold.
            if meta["type"] in ("int", "bool", "bitmask") and not meta.get("allow_percent"):
                try:
                    v = tk.IntVar(value=int(value))
                except (TypeError, ValueError):
                    # The cvar changed type in the reloaded YAML (e.g.
                    # string -> int); the old value no longer fits.
                    v = tk.IntVar(value=int(meta["default"]))
            else:
                v = tk.StringVar(value=str(value))
            # Debounced (0.6.1): a refresh per keystroke / per variable
            # of a profile load was the main cause of input lag.
            v.trace_add("write", lambda *_: self._refresh_debounce.schedule())
            self.vars[cvar] = v

    # ----------------------------------------------------------------------
    # Menu bar
    # ----------------------------------------------------------------------
    def _build_menu(self) -> None:
        """(Re)build the menu bar; called again after a data reload."""
        # Drop the previous menu bar (reload case) instead of leaking it.
        old = getattr(self, "_menubar", None)
        menubar = tk.Menu(self.root)
        self._menubar = menubar

        filemenu = tk.Menu(menubar, tearoff=0)
        # 0.9.1: first entry, so the search is easy to spot.
        filemenu.add_command(
            label=_("Find cvar..."), accelerator="Ctrl+F", command=self._open_find,
        )
        filemenu.add_separator()
        filemenu.add_command(label=_("Import server.cfg..."), command=self._import_cfg)
        filemenu.add_command(label=_("Export server.cfg..."), command=self._export_cfg)
        filemenu.add_separator()
        # Phase 3: pick up edits to cvars.yaml / profiles/*.yaml
        # without restarting the tool.
        filemenu.add_command(
            label=_("Reload cvars & profiles"),
            accelerator="Ctrl+R",
            command=self._reload_data,
        )
        filemenu.add_separator()
        filemenu.add_command(label=_("Quit"), command=self.root.quit)
        menubar.add_cascade(label=_("File"), menu=filemenu)

        profmenu = tk.Menu(menubar, tearoff=0)
        for name in PROFILES:
            profmenu.add_command(
                # Profile names come from the profile YAMLs (English
                # keys) and are translated for display only.
                label=_("Load: {profile}").format(profile=_(name)),
                command=lambda n=name: self._load_profile(n),
            )
        menubar.add_cascade(label=_("Profile"), menu=profmenu)

        # Language menu: native language names as radio buttons. The
        # switch applies at once (editor rebuild, see _switch_language).
        langmenu = tk.Menu(menubar, tearoff=0)
        self._lang_var.set(i18n.get_language())
        for code in SUPPORTED_LANGUAGES:
            langmenu.add_radiobutton(
                label=LANGUAGE_NAMES[code],
                value=code,
                variable=self._lang_var,
                command=lambda c=code: self._switch_language(c),
            )
        menubar.add_cascade(label=LANGUAGE_MENU_LABEL, menu=langmenu)

        helpmenu = tk.Menu(menubar, tearoff=0)
        # Custom About window (logo, clickable links, credits) instead
        # of a plain messagebox — see gui/about.py.
        helpmenu.add_command(
            label=_("About"),
            command=lambda: show_about_dialog(self.root),
        )
        menubar.add_cascade(label=_("Help"), menu=helpmenu)

        self.root.config(menu=menubar)
        if old is not None:
            old.destroy()

    # ----------------------------------------------------------------------
    # Main layout: left = section tabs, right = live preview
    # ----------------------------------------------------------------------
    def _build_layout(self, select: str | None = None) -> None:
        """Build the paned editor + preview.

        Args:
            select: Category to show first (a rebuild keeps the admin's
                category). Passed in rather than re-selected afterwards
                so a rebuild does not also build the first page, which
                the lazy page stack would otherwise do for nothing.
        """
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self._paned = paned

        # ---- Left: profile picker + tabbed editor ------------------------
        left = ttk.Frame(paned)
        paned.add(left, weight=3)

        profile_frame = ttk.LabelFrame(left, text=_("Quick Profile"))
        profile_frame.pack(fill=tk.X, pady=(0, 8))
        for name in PROFILES:
            ttk.Button(
                profile_frame,
                text=_(name),
                command=lambda n=name: self._load_profile(n),
            ).pack(side=tk.LEFT, padx=4, pady=4)

        # Category list + page area side by side.
        editor = ttk.Frame(left)
        editor.pack(fill=tk.BOTH, expand=True)
        editor.columnconfigure(1, weight=1)
        editor.rowconfigure(0, weight=1)

        # A one-column Treeview gives a clean, left-aligned list of equal
        # width with the selected entry highlighted. The vertical
        # ttk.Notebook tabs of the first 0.6 build were right-aligned and
        # as wide as their own label.
        style = ttk.Style(self.root)
        style.configure("Sections.Treeview", rowheight=26)
        nav = ttk.Treeview(
            editor, show="tree", selectmode="browse",
            # +1: the admin levels editor entry (0.7).
            style="Sections.Treeview", height=len(CATEGORIES) + 1,
        )
        nav.column("#0", width=NAV_WIDTH, minwidth=NAV_WIDTH, stretch=False)
        nav.grid(row=0, column=0, sticky=tk.NS, padx=(0, 6))
        self._nav = nav

        # All pages share one grid cell. 0.6.1: a page is built the
        # first time its category is selected and only the selected page
        # is gridded (the others are grid_remove'd). Building all 17
        # pages (~2000 widgets) up front and keeping them mapped behind
        # the raised one made start-up, every window resize and the
        # language switch pay for all of them.
        pages = ttk.Frame(editor)
        pages.grid(row=0, column=1, sticky=tk.NSEW)
        pages.rowconfigure(0, weight=1)
        pages.columnconfigure(0, weight=1)
        self._pages = LazyPages(
            # Category ids build a cvar form; the special id of the
            # admin levels editor (0.7) builds that page instead. Both
            # go through LazyPages, so the editor costs nothing until
            # it is opened.
            build=lambda key: (
                build_admin_levels_page(pages, self._admin_levels, self._levels_file_name)
                if key == ADMIN_LEVELS_PAGE
                else build_category_tab(
                    pages, key, CVARS, self.vars, self._hint_labels, self._name_labels,
                )
            ),
            show=lambda page: page.grid(row=0, column=0, sticky=tk.NSEW),
            hide=lambda page: page.grid_remove(),
        )
        for cat_id, cat_label in CATEGORIES:
            # Item id = category id, so selection maps straight to a page.
            nav.insert("", tk.END, iid=cat_id, text=_(cat_label))
            if cat_id == ADMIN_CATEGORY:
                # The levels file belongs to the admin cvars; indented
                # label so it reads as part of that group.
                nav.insert("", tk.END, iid=ADMIN_LEVELS_PAGE, text="   " + _("Admin levels file"))
        nav.bind("<<TreeviewSelect>>", lambda _e: self._show_selected_page())
        if CATEGORIES:
            first = select if select and nav.exists(select) else CATEGORIES[0][0]
            nav.selection_set(first)
            self._show_selected_page()

        # ---- Right: live preview + status -------------------------------
        right = ttk.Frame(paned)
        paned.add(right, weight=2)

        self._preview = build_preview_panel(
            right,
            on_refresh=self._refresh_preview,
            on_export=self._export_cfg,
        )

        # Pane weights only share *extra* space; the start position
        # comes from the widgets' requested sizes, which left the form
        # far too narrow. Keep the sash at FORM_SHARE on every resize of
        # the paned window (the window gets its final size only after a
        # few Configure events) until the admin drags the sash himself.
        self._sash_auto = True
        paned.bind("<Configure>", lambda _e: self._place_sash())
        paned.bind("<ButtonPress-1>", lambda _e: self._stop_auto_sash())

    def _place_sash(self) -> None:
        """Move the paned window's sash to FORM_SHARE of its width."""
        if self._paned is None or not self._sash_auto:
            return
        width = self._paned.winfo_width()
        # Only when the width really changed: moving the sash makes both
        # panes re-layout and sends the paned window another Configure,
        # so re-placing it on every (also height-only) event fed a loop
        # of layout passes during a window drag (0.6.1).
        if width > 1 and width != self._sash_width:
            self._sash_width = width
            self._paned.sashpos(0, int(width * FORM_SHARE))

    def _stop_auto_sash(self) -> None:
        """The admin grabbed the sash: leave its position to him."""
        self._sash_auto = False

    def _show_selected_page(self) -> None:
        """Show the page of the category selected in the list.

        Builds the page on its first selection (0.6.1, see
        ``_build_layout``). A freshly built page brings new requirement
        hint labels, which start neutral grey; colour them right away
        instead of waiting for the next edit.
        """
        if self._nav is None or self._pages is None:
            return
        selection = self._nav.selection()
        if not selection or not self._nav.exists(selection[0]):
            return
        new_page = selection[0] not in self._pages
        self._pages.select(selection[0])
        if new_page and self._preview is not None:
            self._update_requirement_hints(self._collect_values())

    def _current_category(self) -> str | None:
        """Id of the selected category (kept across a data reload)."""
        if self._nav is None:
            return None
        selection = self._nav.selection()
        return selection[0] if selection else None

    # ----------------------------------------------------------------------
    # State <-> values plumbing
    # ----------------------------------------------------------------------
    def _collect_values(self) -> dict[str, Any]:
        """Snapshot the current GUI state into a plain dict."""
        out: dict[str, Any] = {}
        for cvar, var in self.vars.items():
            try:
                # Display form -> cfg form (empty password -> "none").
                out[cvar] = stored_value(CVARS[cvar], var.get())
            except tk.TclError:
                # IntVar can throw if the field is empty mid-edit.
                out[cvar] = CVARS[cvar]["default"]
        return out

    def _apply_values(self, values: dict[str, Any]) -> None:
        """Push a values dict back into the GUI."""
        for cvar, value in values.items():
            if cvar in self.vars:
                try:
                    # cfg form -> display form ("none" -> empty field).
                    self.vars[cvar].set(display_value(CVARS[cvar], value))
                except tk.TclError:
                    pass

    # ----------------------------------------------------------------------
    # Profile / import / export actions
    # ----------------------------------------------------------------------
    def _load_profile(self, name: str) -> None:
        if name not in PROFILES:
            return
        self._apply_values(PROFILES[name])
        self.current_profile_name.set(name)
        self._refresh_preview()

    def _reload_data(self) -> None:
        """Re-read cvars.yaml + profiles from disk and rebuild the editor.

        Order matters: snapshot the current values first, then load. If
        the YAML is broken, ``reload_data`` raises *before* touching the
        package tables, so we just report the error and leave the GUI
        exactly as it was — the admin can fix the file and retry.
        """
        previous = self._collect_values()
        current_cat = self._current_category()
        try:
            reload_data()
        except Exception as exc:  # noqa: BLE001 — user-facing error
            messagebox.showerror(_("Reload failed"), str(exc))
            return

        self._rebuild_editor(previous, current_cat)
        messagebox.showinfo(
            _("Reload"),
            _("Reloaded {cvars} cvars, {rules} rules and {profiles} profiles from disk.").format(
                cvars=len(CVARS), rules=len(RULES), profiles=len(PROFILES),
            ),
        )

    def _rebuild_editor(self, previous: dict[str, Any], current_cat: str | None) -> None:
        """Tear down menu + editor and build them again from the tables.

        Shared by the data reload and the language switch: both change
        texts all over the window, and a rebuild is far simpler (and
        less error-prone) than re-labelling every widget in place.

        Args:
            previous: Values to carry over (``_collect_values`` snapshot).
            current_cat: Category to re-select if it still exists.
        """
        # Stop the trace-driven refresh from touching widgets that are
        # about to be destroyed.
        self._refresh_debounce.cancel()
        self._preview = None
        self._hint_labels = {}
        self._name_labels = {}
        self._sash_width = 0  # new paned window: place the sash again
        if self._paned is not None:
            self._paned.destroy()

        # Fresh variables: the bitmask widgets add traces to theirs, so
        # reusing the old ones would pile up traces on every rebuild.
        self._build_vars(previous)
        self._build_menu()  # profile list / language may have changed
        # Stay on the category the admin was looking at, if it still
        # exists after the rebuild.
        self._build_layout(select=current_cat)
        self._refresh_preview()

    def _switch_language(self, lang: str) -> None:
        """Activate *lang*, save it, and rebuild the window in it.

        Runtime switch (no restart): values and the selected category
        survive via ``_rebuild_editor``. Saving can fail on a read-only
        home directory; the switch still applies to this session and the
        admin is told it will not be remembered.
        """
        if lang == i18n.get_language():
            return
        previous = self._collect_values()
        current_cat = self._current_category()
        i18n.set_language(lang)
        saved = i18n.save_language(lang)
        self._rebuild_editor(previous, current_cat)
        if not saved:
            messagebox.showwarning(
                _("Language"),
                _("The language was switched, but the choice could not be saved:\n{path}").format(
                    path=i18n.settings_path(),
                ),
            )

    def _import_cfg(self) -> None:
        path = filedialog.askopenfilename(
            title=_("Import server.cfg"),
            filetypes=[(_("Config files"), "*.cfg"), (_("All files"), "*.*")],
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
            parsed = parse_cfg(text)
            self._apply_values(parsed)
            self.current_profile_name.set(f"imported:{Path(path).name}")
            messagebox.showinfo(
                _("Import"),
                _("Imported {count} cvars from\n{path}").format(count=len(parsed), path=path),
            )
        except Exception as exc:  # noqa: BLE001 — user-facing error
            messagebox.showerror(_("Import failed"), str(exc))

    def _export_cfg(self) -> None:
        path = filedialog.asksaveasfilename(
            title=_("Save server.cfg"),
            defaultextension=".cfg",
            filetypes=[(_("Config files"), "*.cfg"), (_("All files"), "*.*")],
            initialfile="server.cfg",
        )
        if not path:
            return
        try:
            text = generate_cfg(
                self._collect_values(),
                profile_name=self.current_profile_name.get(),
                only_changed=not self._write_all(),
            )
            Path(path).write_text(text, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(_("Export failed"), str(exc))
            return
        levels_path = self._export_levels_next_to(Path(path))
        if levels_path is not None:
            messagebox.showinfo(
                _("Export"),
                _("Saved to\n{path}\nand the admin levels to\n{levels}").format(
                    path=path, levels=levels_path),
            )
        else:
            messagebox.showinfo(_("Export"), _("Saved to\n{path}").format(path=path))

    def _levels_file_name(self) -> str:
        """Levels file name from the vg_adminlevels field (safe, see page)."""
        return levels_file_name(self._collect_values().get("vg_adminlevels"))

    def _export_levels_next_to(self, cfg_path: Path) -> Path | None:
        """Write the admin levels file next to an exported server.cfg.

        0.7: the mod reads the levels file from fs_homepath/<fs_game>/
        under the name in vg_adminlevels; a mod server.cfg usually
        lives in that same directory, so "next to it" is the right
        place in the common setup (a different layout: untick the box
        and use "Export levels file..." on the page). Skipped when the admin unticked "Also write it
        next to server.cfg" or switched the admin system off
        (vg_admin 0). An existing file with other content is only
        replaced after a question: it may be the live file of a server.

        Returns:
            The path written, or None when nothing was written.
        """
        values = self._collect_values()
        if not self._admin_levels.write_with_cfg or str(values.get("vg_admin", 1)) == "0":
            return None
        target = cfg_path.parent / self._levels_file_name()
        if save_levels_file(self.root, self._admin_levels, target, confirm_overwrite=True):
            return target
        return None

    # ----------------------------------------------------------------------
    # Preview & validation refresh
    # ----------------------------------------------------------------------
    def _refresh_preview(self) -> None:
        # A direct call (profile load, Refresh button, rebuild) makes a
        # pending debounced refresh redundant.
        self._refresh_debounce.cancel()
        # Tk traces fire before __init__ finishes building the preview
        # widget; guard against that.
        if self._preview is None:
            return
        values = self._collect_values()
        text = generate_cfg(
            values, profile_name=self.current_profile_name.get(),
            only_changed=not self._write_all(),
        )
        issues = validate(values)
        render_preview(self._preview, text, issues)
        self._update_requirement_hints(values)

    def _write_all(self) -> bool:
        """State of the preview pane's "Write all cvars" checkbox.

        Off by default: the preview and the exported file then only
        contain cvars that differ from their engine/mod default, which
        keeps a cfg built from ~300 known cvars readable. ``False``
        while the preview pane does not exist yet (early traces).
        """
        if self._preview is None or self._preview.write_all is None:
            return False
        return bool(self._preview.write_all.get())

    def _update_requirement_hints(self, values: dict[str, Any]) -> None:
        """Colour each "needs X=V" hint by whether X currently equals V.

        Unlike the validator (which only warns when the dependent field
        was changed), the hint reflects the prerequisite alone: it tells
        the admin "editing this field has no effect right now" before
        they waste time on it.
        """
        for name, label in self._hint_labels.items():
            unmet = any(
                requirement_met(req, values, CVARS) is False
                for req in CVARS[name]["requires"]
            )
            label.configure(
                foreground=HINT_COLOR_UNMET if unmet else HINT_COLOR_MET,
            )
            # 0.9.1: grey the name too, so a dependent cvar reads as
            # "inactive" at a glance — but never hide it (hidden rows
            # are undiscoverable, see core/search.py).
            name_label = self._name_labels.get(name)
            if name_label is not None:
                name_label.configure(
                    foreground=DEPENDENT_NAME_COLOR if unmet else base_name_color(CVARS[name]),
                )

    # ----------------------------------------------------------------------
    # Find cvar (0.9.1)
    # ----------------------------------------------------------------------
    def _open_find(self) -> None:
        """Open the "Find cvar" window, or bring the open one back."""
        win = self._find_window
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_set()
            return
        self._find_window = show_find_dialog(self.root, CVARS, CATEGORIES, self._goto_cvar)

    def _goto_cvar(self, name: str) -> None:
        """Show *name*'s category page, scroll its row into view, flash it.

        The page may not exist yet (lazy pages): selecting the category
        builds it, and ``update_idletasks`` gives Tk the layout pass that
        the row's y position depends on.
        """
        meta = CVARS.get(name)
        if meta is None or self._nav is None:
            return
        category = meta["category"]
        if not self._nav.exists(category):
            return
        self._nav.selection_set(category)
        self._nav.see(category)
        self._show_selected_page()
        self.root.update_idletasks()
        label = self._name_labels.get(name)
        if label is None:
            return
        # name label -> name cell (gridded in the form) -> form frame ->
        # canvas, see section_panels.build_cvar_row/build_category_tab.
        cell = label.master
        form = cell.master
        canvas = form.master
        height = form.winfo_height()
        if isinstance(canvas, tk.Canvas) and height > 1:
            # A little context above the row instead of gluing it to
            # the top edge.
            canvas.yview_moveto(max(0, cell.winfo_y() - 24) / height)
        self._flash(label)

    def _flash(self, label: ttk.Label, times: int = 6) -> None:
        """Blink *label*'s background so the eye finds the jumped-to row."""
        def step(n: int) -> None:
            if not label.winfo_exists():
                return  # page rebuilt (language switch) mid-flash
            label.configure(background=FIND_HIGHLIGHT if n % 2 == 0 else "")
            if n + 1 < times:
                label.after(250, lambda: step(n + 1))
            else:
                label.configure(background="")
        step(0)


def run_gui(lang: str | None = None) -> int:
    """Start the GUI event loop. Used by ``main()`` and the CLI default.

    Args:
        lang: ``--lang`` from the CLI, or ``None``. Resolved with
            ``VGM_LANG``, the saved choice and the OS locale (see
            ``i18n.resolve_language``) before any widget is built.
    """
    i18n.set_language(i18n.resolve_language(lang))
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except tk.TclError:
        pass
    # VanguardMod logo as window icon instead of the Tk feather.
    # default=True makes Tk reuse it for every later Toplevel (About
    # dialog, X11 file dialogs / messageboxes). Never raises — a missing
    # asset just keeps the stock icon (see gui/branding.py).
    apply_window_icon(root)
    ConfigBuilderApp(root)
    root.mainloop()
    return 0
