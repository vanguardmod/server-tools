# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Display-free helpers behind the 0.6.1 GUI performance fixes.

0.6.0 grew the editor to 325 cvars in 17 categories with a wrapped
description and a tooltip under every field — about 2000 Tk widgets.
Three things made the window sluggish, worst on Windows where every
widget is a native child window:

* all 17 pages were built at start-up and stayed *mapped* (stacked in
  one grid cell, the selected one raised), so every window resize
  re-laid-out and re-wrapped all 17 pages, not just the visible one;
* every ``<Configure>`` of a page re-set ``wraplength`` on all its
  labels — a window drag sends dozens of those per second, each one
  forcing a full re-layout;
* every write to a cvar variable (each keystroke, and each of the up
  to 325 writes of a profile load / cfg import) regenerated the whole
  cfg, re-ran the validator and replaced the preview text.

The two classes here carry the fix logic. They take their Tk hooks
(``after`` / ``after_cancel``, page factory, show/hide callbacks) as
arguments and never import tkinter, so the headless test suite (which
stubs tkinter out, see ``tests/conftest.py``) can pin them down.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, TypeVar

Page = TypeVar("Page")


class Debouncer:
    """Run *callback* once, *delay_ms* after the last ``schedule()``.

    A burst of calls (keystrokes, a profile writing 300 variables, the
    ``<Configure>`` storm of a window drag) collapses into one run once
    the burst is over. ``schedule()`` itself is cheap — it only
    re-arms a timer — so it is fine to call it from a variable trace.

    Args:
        after: ``widget.after`` (or a fake in tests): ``after(ms, fn)``
            returns an id.
        after_cancel: ``widget.after_cancel`` (or a fake).
        delay_ms: Quiet time before the callback runs. 0 still defers
            to the event loop, which merges everything queued in the
            same Tk event batch.
        callback: What to run; called without arguments.
    """

    def __init__(
        self,
        after: Callable[[int, Callable[[], None]], Any],
        after_cancel: Callable[[Any], None],
        delay_ms: int,
        callback: Callable[[], None],
    ) -> None:
        self._after = after
        self._after_cancel = after_cancel
        self._delay_ms = delay_ms
        self._callback = callback
        # Timer id of the pending run, or None while idle.
        self._pending: Any = None

    @property
    def pending(self) -> bool:
        """True while a run is scheduled but has not happened yet."""
        return self._pending is not None

    def schedule(self) -> None:
        """(Re)start the delay; the callback runs once it expires."""
        self.cancel()
        self._pending = self._after(self._delay_ms, self._fire)

    def cancel(self) -> None:
        """Drop a pending run (e.g. because the caller ran it directly)."""
        if self._pending is not None:
            self._after_cancel(self._pending)
            self._pending = None

    def _fire(self) -> None:
        # Clear first: the callback may legitimately schedule again.
        self._pending = None
        self._callback()


class LazyPages(Generic[Page]):
    """One page per key, built on first show; only one page mapped.

    Replaces "build every category page up front and ``tkraise`` the
    selected one". Pages that were never selected cost nothing, and
    hidden pages are unmapped (``grid_remove``), so Tk neither lays them
    out nor sends them ``<Configure>`` events on a window resize.

    Args:
        build: ``build(key) -> page``; called at most once per key.
        show: Maps a page (``page.grid(...)``).
        hide: Unmaps a page but keeps it (``page.grid_remove()``), so
            its widgets, scroll position and values survive.
    """

    def __init__(
        self,
        build: Callable[[str], Page],
        show: Callable[[Page], None],
        hide: Callable[[Page], None],
    ) -> None:
        self._build = build
        self._show = show
        self._hide = hide
        self.pages: dict[str, Page] = {}
        # Key of the page currently mapped, or None before the first show.
        self.current: str | None = None

    def __contains__(self, key: object) -> bool:
        """True if *key*'s page has been built already."""
        return key in self.pages

    def select(self, key: str) -> Page:
        """Build *key*'s page if needed, hide the old page, show this one."""
        page = self.pages.get(key)
        if page is None:
            page = self._build(key)
            self.pages[key] = page
        if self.current != key:
            if self.current is not None:
                self._hide(self.pages[self.current])
            self._show(page)
            self.current = key
        return page
