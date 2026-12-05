# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Tests for the About dialog content and the brand-asset lookup.

The dialog window itself needs a display (conftest.py stubs tkinter),
so these tests pin down what is testable headless: the link list, the
credit / license wording, the version source, and that every brand
asset the GUI asks for really ships inside the package (a missing file
would not crash — the GUI falls back silently — so only a test catches
it).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

import vanguard_config_builder as m
from vanguard_config_builder import _resources
from vanguard_config_builder.gui import about, branding

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


class TestAboutContent:
    """What the dialog shows."""

    def test_links_are_the_agreed_targets_in_order(self) -> None:
        assert [(label, url) for label, _text, url in about.ABOUT_LINKS] == [
            ("Website", "https://vanguardmod.com"),
            ("Mod", "https://github.com/vanguardmod/vanguard"),
            ("Server tools", "https://github.com/vanguardmod/server-tools"),
            ("Manual", "https://github.com/vanguardmod/docs/releases/latest"),
        ]

    def test_links_are_https_and_have_text(self) -> None:
        for _label, text, url in about.ABOUT_LINKS:
            assert url.startswith("https://")
            assert text.strip()

    def test_author_is_written_in_lowercase(self) -> None:
        # Owner rule: the name is "wahke", exactly so — no capital W.
        assert about.AUTHOR == "wahke"
        assert about.CREDIT_LINE == "Created by wahke"

    def test_built_on_et_legacy(self) -> None:
        assert about.BASE_PROJECT == "ET: Legacy"
        assert about.BASE_PROJECT_URL == "https://www.etlegacy.com"

    def test_license_matches_pyproject(self) -> None:
        # Regex instead of tomllib: CI still runs Python 3.10.
        match = re.search(r'license\s*=\s*\{\s*text\s*=\s*"([^"]+)"', PYPROJECT.read_text())
        assert match is not None
        assert about.LICENSE_ID == match.group(1) == "GPL-3.0-or-later"
        assert about.LICENSE_LINE == "Licensed under GPL-3.0-or-later"

    def test_version_comes_from_package(self) -> None:
        assert about.version_line() == f"Version {m.__version__}"


class TestBrandAssets:
    """Every asset the GUI references ships and resolves correctly."""

    def test_every_listed_asset_exists(self) -> None:
        for name in _resources.BRAND_ASSETS:
            path = _resources.asset_path(name)
            assert path.is_file(), f"missing brand asset {path}"
            assert path.stat().st_size > 0

    def test_gui_only_uses_listed_assets(self) -> None:
        used = {branding.ABOUT_LOGO, branding.WINDOWS_ICO, *branding.ICON_PNGS}
        assert used <= set(_resources.BRAND_ASSETS)

    def test_pngs_are_real_png_files(self) -> None:
        # Tk 8.6 PhotoImage reads PNG natively; a file that is secretly
        # WebP/JPEG would fail to load and silently drop the logo.
        for name in _resources.BRAND_ASSETS:
            if name.endswith(".png"):
                head = _resources.asset_path(name).read_bytes()[:8]
                assert head == b"\x89PNG\r\n\x1a\n", name

    def test_assets_resolve_under_meipass(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        # PyInstaller bundles: --add-data puts assets/ under
        # sys._MEIPASS/vanguard_config_builder/ (config-builder-build.yml).
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
        assert _resources.asset_path("emblem-128.png") == (
            tmp_path / "vanguard_config_builder" / "assets" / "emblem-128.png"
        )

    def test_load_photo_returns_none_for_missing_file(self) -> None:
        # Missing asset = no logo, never an exception (GUI must open).
        assert branding.load_photo(object(), "does-not-exist.png") is None
