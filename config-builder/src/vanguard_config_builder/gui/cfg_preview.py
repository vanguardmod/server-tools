# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke <info@wahke.lu> (https://wahke.lu)
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Right-hand preview pane: cfg text + validation status + buttons.

Pure factory + render functions, no class. The main window owns the
widgets and re-renders on every cvar edit. M9 split-out from the
v0.1.0 single-file ``main.py``.

Severity levels (0.4): the validation panel colours errors red and
warnings orange, lists errors first, and its frame title counts both
("Validation — 1 error, 2 warnings"), so an admin sees at a glance
whether the config is broken or just unusual.

TODO Phase 3: scrollbars on the preview, syntax highlighting,
              find/replace.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from ..core.issues import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    severity_of,
    sort_by_severity,
    summarize,
)
from ..i18n import N_, _
from .section_panels import DEPRECATED_COLOR, HINT_COLOR_UNMET

# Text colours per severity. Reuse the existing palette instead of
# inventing new shades: red is already "deprecated / don't", orange is
# already "requirement unmet / ignored" — exactly the two meanings.
SEVERITY_COLORS: dict[str, str] = {
    SEVERITY_ERROR: DEPRECATED_COLOR,    # "#b00020"
    SEVERITY_WARNING: HINT_COLOR_UNMET,  # "#c05000"
}
# Green for the all-clear line, matching the ✓ glyph.
OK_COLOR = "#2e7d32"
# Base frame title; the issue counts are appended by ``render_preview``.
# Marked with N_ and translated where shown: the module is imported
# before the GUI picks the language, and the language can change later.
STATUS_TITLE = N_("Validation")
# Severity names as shown in the GUI status list. The CLI keeps the
# English "[error]"/"[warning]" tags instead, for grep-able CI logs.
SEVERITY_NAMES: dict[str, str] = {
    SEVERITY_ERROR: N_("error"),
    SEVERITY_WARNING: N_("warning"),
}


@dataclass
class PreviewWidgets:
    """Handles to the preview pane's widgets the main window needs.

    The dataclass exists so the factory can return everything the
    caller wires up without a tuple-of-five-things signature that's
    impossible to extend.
    """

    preview_text: tk.Text
    status_text: tk.Text
    # The "Validation" frame, kept so its title can show the counts.
    # Optional (default ``None``) so code that builds PreviewWidgets by
    # hand without a frame keeps working.
    status_frame: ttk.LabelFrame | None = None
    # "Write all cvars" toggle (0.6). Off = only cvars that differ from
    # their default are rendered/exported. Optional for the same
    # reason as ``status_frame``.
    write_all: tk.BooleanVar | None = None


def build_preview_panel(
    parent: ttk.Frame,
    on_refresh: Callable[[], None],
    on_export: Callable[[], None],
) -> PreviewWidgets:
    """Build the preview + status + button-row pane inside *parent*.

    Args:
        parent: The right-hand frame inside the paned window.
        on_refresh: Called when the user clicks the Refresh button.
        on_export: Called when the user clicks the Export button.

    Returns:
        Widget handles the caller stores so it can re-render the
        preview / clear the status line / etc.
    """
    ttk.Label(
        parent,
        text=_("Live Preview (server.cfg)"),
        font=("TkDefaultFont", 10, "bold"),
    ).pack(anchor=tk.W)

    preview = tk.Text(parent, wrap=tk.NONE, font=("TkFixedFont", 9))
    preview.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

    status_frame = ttk.LabelFrame(parent, text=_(STATUS_TITLE))
    status_frame.pack(fill=tk.X, pady=(8, 0))
    status = tk.Text(
        status_frame,
        height=6,
        wrap=tk.WORD,
        font=("TkDefaultFont", 9),
    )
    status.pack(fill=tk.X)
    # One text tag per severity (plus the OK line) — configured once
    # here, applied per line in ``render_preview``.
    for severity, colour in SEVERITY_COLORS.items():
        status.tag_configure(severity, foreground=colour)
    status.tag_configure("ok", foreground=OK_COLOR)

    # Off by default: with ~300 known cvars a full dump would bury the
    # few the admin changed and pin engine defaults into the cfg. Ticking
    # it re-renders immediately (same callback as Refresh) and also
    # applies to Export, so preview and file never disagree.
    # 0.7: on its own row above the buttons. Sharing the row with them
    # pushed the Export button out of the pane once the label got longer
    # in German ("Alle Cvars schreiben (inkl. Standardwerte)").
    write_all = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        parent, text=_("Write all cvars (incl. defaults)"),
        variable=write_all, command=on_refresh,
    ).pack(anchor=tk.W, pady=(8, 0))

    button_row = ttk.Frame(parent)
    button_row.pack(fill=tk.X, pady=(4, 0))
    ttk.Button(button_row, text=_("Refresh"), command=on_refresh) \
        .pack(side=tk.LEFT)
    ttk.Button(button_row, text=_("Export..."), command=on_export) \
        .pack(side=tk.RIGHT)

    return PreviewWidgets(
        preview_text=preview, status_text=status, status_frame=status_frame,
        write_all=write_all,
    )


def format_status(issues: list[str]) -> tuple[str, list[tuple[str, str]]]:
    """Turn validator output into the panel title and tagged lines.

    Pure (no widgets) so the headless test suite can cover the exact
    text and colouring the GUI shows.

    Args:
        issues: Validator output (``Issue`` objects; plain strings
            count as errors, see ``core.issues.severity_of``).

    Returns:
        ``(title, lines)`` where *title* is the frame title with the
        counts and *lines* is a list of ``(text, tag)`` pairs, errors
        first. *tag* is the severity or ``"ok"``.
    """
    if not issues:
        return _(STATUS_TITLE), [(_("✓ No issues found"), "ok")]
    title = f"{_(STATUS_TITLE)} — {summarize(issues)}"
    lines = [
        # The severity word is spelled out as well as coloured, so the
        # panel stays readable for colour-blind admins.
        # The tag stays the raw severity (colour lookup); only the
        # visible name is translated.
        (f"• {_(SEVERITY_NAMES[severity_of(i)])}: {i}", severity_of(i))
        for i in sort_by_severity(issues)
    ]
    return title, lines


def render_preview(
    widgets: PreviewWidgets,
    cfg_text: str,
    issues: list[str],
) -> None:
    """Push *cfg_text* and *issues* into the preview / status widgets.

    No business logic — just widget bookkeeping (text, colour tags,
    frame title from ``format_status``). The caller is responsible for
    calling ``generate_cfg`` and ``validate``.
    """
    widgets.preview_text.delete("1.0", tk.END)
    widgets.preview_text.insert("1.0", cfg_text)

    title, lines = format_status(issues)
    widgets.status_text.delete("1.0", tk.END)
    for index, (text, tag) in enumerate(lines):
        # Newline *between* lines only, so no empty trailing line.
        prefix = "\n" if index else ""
        widgets.status_text.insert(tk.END, prefix + text, tag)
    if widgets.status_frame is not None:
        widgets.status_frame.configure(text=title)
