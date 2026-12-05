# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""0.6.1 performance fixes that can be tested without a display.

* ``Debouncer``: a burst of ``schedule()`` calls (keystrokes, a profile
  load writing 300 variables, a window drag) runs the callback once;
* ``LazyPages``: a category page is built on its first selection only,
  exactly once, and only one page is shown at a time;
* ``_yaml.safe_load``: the C-accelerated loader reads every bundled
  data file into exactly what PyYAML's pure-Python ``safe_load`` gives.

A fake ``after`` / ``after_cancel`` pair stands in for Tk's timers.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from vanguard_config_builder import _yaml
from vanguard_config_builder._resources import cvars_yaml_path
from vanguard_config_builder.gui.lazy import Debouncer, LazyPages


class FakeTimers:
    """Minimal stand-in for ``widget.after`` / ``after_cancel``."""

    def __init__(self) -> None:
        self.pending: dict[int, tuple[int, Callable[[], None]]] = {}
        self._next = 0

    def after(self, ms: int, fn: Callable[[], None]) -> int:
        self._next += 1
        self.pending[self._next] = (ms, fn)
        return self._next

    def after_cancel(self, timer_id: int) -> None:
        self.pending.pop(timer_id, None)

    def run_all(self) -> None:
        """Let every pending timer expire (like the Tk event loop)."""
        while self.pending:
            timer_id = min(self.pending)
            _ms, fn = self.pending.pop(timer_id)
            fn()


def make_debouncer(delay: int = 100) -> tuple[Debouncer, FakeTimers, list[int]]:
    timers = FakeTimers()
    calls: list[int] = []
    deb = Debouncer(timers.after, timers.after_cancel, delay, lambda: calls.append(1))
    return deb, timers, calls


def test_debouncer_collapses_a_burst_into_one_run() -> None:
    deb, timers, calls = make_debouncer()
    for _ in range(325):  # a profile load writes every cvar variable
        deb.schedule()
    assert calls == []
    assert len(timers.pending) == 1  # older timers were cancelled
    assert deb.pending
    timers.run_all()
    assert calls == [1]
    assert not deb.pending


def test_debouncer_uses_the_configured_delay() -> None:
    deb, timers, _calls = make_debouncer(delay=60)
    deb.schedule()
    ((ms, _fn),) = timers.pending.values()
    assert ms == 60


def test_debouncer_cancel_drops_the_pending_run() -> None:
    deb, timers, calls = make_debouncer()
    deb.schedule()
    deb.cancel()
    timers.run_all()
    assert calls == []
    deb.cancel()  # cancelling while idle is harmless


def test_debouncer_can_be_rearmed_from_its_callback() -> None:
    timers = FakeTimers()
    calls: list[int] = []

    def cb() -> None:
        calls.append(1)
        if len(calls) < 3:
            deb.schedule()

    deb = Debouncer(timers.after, timers.after_cancel, 0, cb)
    deb.schedule()
    timers.run_all()
    assert calls == [1, 1, 1]


def make_pages() -> tuple[LazyPages[str], list[str], list[tuple[str, str]]]:
    built: list[str] = []
    shown: list[tuple[str, str]] = []

    def build(key: str) -> str:
        built.append(key)
        return f"page:{key}"

    pages: LazyPages[str] = LazyPages(
        build=build,
        show=lambda p: shown.append(("show", p)),
        hide=lambda p: shown.append(("hide", p)),
    )
    return pages, built, shown


def test_lazy_pages_build_nothing_up_front() -> None:
    pages, built, shown = make_pages()
    assert built == [] and shown == []
    assert pages.current is None
    assert "server" not in pages


def test_lazy_pages_build_once_and_show_one_at_a_time() -> None:
    pages, built, shown = make_pages()
    assert pages.select("server") == "page:server"
    assert pages.select("network") == "page:network"
    assert pages.select("server") == "page:server"
    # Each page built exactly once, on its first selection.
    assert built == ["server", "network"]
    assert "server" in pages and "network" in pages
    # The previous page is hidden before the next one is shown.
    assert shown == [
        ("show", "page:server"),
        ("hide", "page:server"), ("show", "page:network"),
        ("hide", "page:network"), ("show", "page:server"),
    ]
    assert pages.current == "server"


def test_lazy_pages_reselecting_the_current_page_is_a_no_op() -> None:
    pages, built, shown = make_pages()
    pages.select("server")
    pages.select("server")
    assert built == ["server"]
    assert shown == [("show", "page:server")]


def _data_files() -> list[Path]:
    data = cvars_yaml_path().parent
    return sorted(data.rglob("*.yaml"))


def test_bundled_data_files_exist() -> None:
    files = _data_files()
    names = {p.name for p in files}
    assert "cvars.yaml" in names and "de.yaml" in names


@pytest.mark.parametrize("path", _data_files(), ids=lambda p: p.name)
def test_fast_yaml_loader_matches_pure_python(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert _yaml.safe_load(text) == yaml.safe_load(text)


def test_fast_yaml_loader_raises_yaml_error() -> None:
    with pytest.raises(yaml.YAMLError):
        _yaml.safe_load("a: [unclosed")
