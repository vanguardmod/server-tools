"""Version parsing, installed-version detection and path ownership rules."""

from pathlib import Path

import pytest
from conftest import vu


@pytest.mark.parametrize(
    "lower, higher",
    [
        ("v0.7.2.3", "v0.7.4"),       # 4-part tags exist and sort correctly
        ("v0.7.4", "v0.8.0"),
        ("v0.5.2-rc3", "v0.5.2"),     # rc before final
        ("v0.5.2-rc9", "v0.5.2-rc10"),  # numeric, not lexical
        ("v0.9.9", "v0.10.0"),
    ],
)
def test_version_order(lower, higher):
    assert vu.Version.parse(lower) < vu.Version.parse(higher)


def test_version_padding_and_prerelease():
    assert vu.Version.parse("v0.7.2") == vu.Version.parse("0.7.2.0")
    assert vu.Version.parse("v0.5.2-rc2").is_prerelease
    assert not vu.Version.parse("v0.7.4").is_prerelease
    assert vu.Version.parse("latest") is None


def test_detect_installed_from_pk3(etl):
    assert str(vu.detect_installed_version(etl / "vanguard")) == "v0.7.4"


def test_detect_picks_newest_and_ignores_admin_pk3(tmp_path):
    m = tmp_path / "vanguard"
    m.mkdir()
    for name in ("vanguard_v0.7.2.3.pk3", "vanguard_v0.7.4.pk3", "vanguard_maps.pk3", "zz_vanguard_v9.9.9.pk3"):
        (m / name).write_bytes(b"x")
    assert str(vu.detect_installed_version(m)) == "v0.7.4"


def test_detect_not_installed(tmp_path):
    assert vu.detect_installed_version(tmp_path / "vanguard") is None


@pytest.mark.parametrize(
    "rel, kind",
    [
        ("vanguard_v0.8.0.pk3", "owned"),
        ("qagame.mp.x86_64.so", "owned"),
        ("qagame.mp.arm.so", "owned"),
        ("tvgame_mp_x86.dll", "owned"),
        ("qagame_mac", "owned"),
        ("cgame.mp.aarch64.so", "owned"),
        ("ui_mp_x64.dll", "owned"),
        ("description.txt", "owned"),
        ("omni-bot/omnibot_et.so", "owned"),
        ("omni-bot/et/nav/oasis.way", "owned"),
        ("omni-bot/et/user/omni-bot.txt", "seed"),
        ("omni-bot/et/logs/x.log", "seed"),
        ("server.cfg", "foreign"),
        ("cup.cfg", "foreign"),
        ("vanguard_maps.pk3", "foreign"),
        ("etconsole.log", "foreign"),
        ("telemetry/match.json", "foreign"),
        ("ui_custom.txt", "foreign"),
    ],
)
def test_classify(rel, kind):
    assert vu.classify(rel) == kind


def test_find_etl_dir(etl, monkeypatch):
    assert vu.find_etl_dir(None, cwd=etl) == etl.resolve()
    # Standing inside vanguard/ also works.
    assert vu.find_etl_dir(None, cwd=etl / "vanguard") == etl.resolve()
    monkeypatch.setenv("VANGUARD_ETL_DIR", str(etl))
    assert vu.find_etl_dir(None, cwd=Path("/")) == etl.resolve()


def test_find_etl_dir_rejects_random_dir(tmp_path):
    with pytest.raises(vu.UpdateError):
        vu.find_etl_dir(None, cwd=tmp_path)
    with pytest.raises(vu.UpdateError):
        vu.find_etl_dir(str(tmp_path))


def test_version_file_matches_module():
    text = (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
    assert text == "v" + vu.__version__


# --- zero-padded pk3 names (VanguardMod v0.15.1+) ------------------------------
# The mod pk3 is named vanguard_v000.015.001.pk3 since v0.15.1, so ETLegacy's
# name-ordered pk3 loading picks the newest release (scripts/ci/pk3-name.sh in
# vanguardmod/vanguard). The updater must read it as v0.15.1, newer than every
# plain-named pk3, and print it like the release tag.


def test_padded_pk3_is_owned_and_detected(tmp_path):
    m = tmp_path / "vanguard"
    m.mkdir()
    for name in ("vanguard_v0.9.0.pk3", "vanguard_v0.15.0.pk3", "vanguard_v000.015.001.pk3", "vanguard_maps.pk3"):
        (m / name).write_bytes(b"x")
    assert vu.classify("vanguard_v000.015.001.pk3") == "owned"
    assert str(vu.detect_installed_version(m)) == "v0.15.1"


def test_padded_equals_plain_version():
    assert vu.Version.parse("v000.015.001") == vu.Version.parse("v0.15.1")
    assert str(vu.Version.parse("v000.016.000-rc1")) == "v0.16.0-rc1"
    assert vu.Version.parse("v000.016.000-rc1") < vu.Version.parse("v0.16.0")
    assert vu.Version.parse("v000.015.001") > vu.Version.parse("v0.9.0")
    # plain spellings are unchanged
    assert str(vu.Version.parse("v0.7.2.3")) == "v0.7.2.3"
    assert str(vu.Version.parse("0.5.2-rc2")) == "v0.5.2-rc2"
