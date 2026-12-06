"""Shared fixtures for the vanguard-update tests.

Nothing here touches the network: every HTTP request goes through
``FakeHTTP``, which serves canned GitHub API JSON and in-memory zips, and
records the requests so tests can assert on headers.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import urllib.error
import zipfile
from pathlib import Path

import pytest

# Make the single-file module importable without installing it, so the
# tests run the exact file admins download.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import vanguard_update as vu  # noqa: E402

API = "https://api.github.com/repos/vanguardmod/vanguard"
DL = "https://github.com/vanguardmod/vanguard/releases/download"


class FakeResponse(io.BytesIO):
    """Minimal stand-in for an http.client.HTTPResponse (context manager + read)."""

    status = 200


class FakeHTTP:
    """Callable opener: URL -> bytes, or URL -> exception to raise."""

    def __init__(self):
        self.routes: dict[str, bytes | Exception] = {}
        self.requests = []

    def __call__(self, req):
        self.requests.append(req)
        body = self.routes.get(req.full_url)
        if body is None:
            raise urllib.error.HTTPError(req.full_url, 404, "not found", {}, None)
        if isinstance(body, Exception):
            raise body
        return FakeResponse(body)

    def add_releases(self, releases: list[dict]):
        self.routes[f"{API}/releases?per_page=50"] = json.dumps(releases).encode()
        for r in releases:
            self.routes[f"{API}/releases/tags/{r['tag_name']}"] = json.dumps(r).encode()


def make_zip(entries: dict[str, bytes | None], symlinks: dict[str, str] | None = None) -> bytes:
    """Build a zip in memory. A None value creates a directory entry."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            if data is None:
                z.writestr(zipfile.ZipInfo(name), b"")
            else:
                info = zipfile.ZipInfo(name)
                info.external_attr = (0o100755 if name.endswith(".so") else 0o100644) << 16
                z.writestr(info, data)
        for name, target in (symlinks or {}).items():
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o120777 << 16
            z.writestr(info, target)
    return buf.getvalue()


def server_zip_v080(version: str = "v0.8.0", marker: bytes = b"new", pk3_name: str | None = None) -> bytes:
    """A v0.8.0-style server zip: pk3 = cgame+ui, only qagame/tvgame loose.

    pk3_name overrides the pk3 file name (v0.15.1+ zero-padded naming)."""
    entries = {
        "COPYRIGHT": b"c",
        "INSTALL.md": b"i",
        "vanguard/": None,
        f"vanguard/{pk3_name or f'vanguard_{version}.pk3'}": b"pk3-" + marker,
        "vanguard/description.txt": b"VanguardMod",
        "vanguard/qagame.mp.x86_64.so": b"qa-" + marker,
        "vanguard/tvgame.mp.x86_64.so": b"tv-" + marker,
        "vanguard/qagame_mp_x64.dll": b"qadll-" + marker,
        "vanguard/qagame_mac": b"qamac-" + marker,
        "vanguard/omni-bot/omnibot_et.x86_64.so": b"ob-" + marker,
        "vanguard/omni-bot/et/nav/oasis.way": b"nav-" + marker,
        "vanguard/omni-bot/et/user/omni-bot.txt": b"shipped user cfg",
        "vanguard/omni-bot/et/logs/": None,
    }
    return make_zip(entries)


def release(tag: str, zip_bytes: bytes | None, prerelease: bool = False,
            digest: str | None | bool = True) -> dict:
    """GitHub API release JSON. digest=True -> correct sha256, None -> field absent."""
    asset = {
        "name": f"vanguard-{tag}-server.zip",
        "size": len(zip_bytes or b""),
        "browser_download_url": f"{DL}/{tag}/vanguard-{tag}-server.zip",
    }
    if digest is True:
        asset["digest"] = "sha256:" + hashlib.sha256(zip_bytes or b"").hexdigest()
    elif digest:
        asset["digest"] = digest
    return {"tag_name": tag, "draft": False, "prerelease": prerelease, "assets": [asset]}


def serve(http: FakeHTTP, rels: list[tuple[dict, bytes]]):
    http.add_releases([r for r, _ in rels])
    for r, z in rels:
        http.routes[r["assets"][0]["browser_download_url"]] = z


@pytest.fixture
def http():
    return FakeHTTP()


@pytest.fixture(autouse=True)
def no_running_server(monkeypatch):
    """Tests must not depend on whether the CI host runs an etlded."""
    monkeypatch.setattr(vu, "running_servers", lambda etl_dir: [])
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("VANGUARD_ETL_DIR", raising=False)


@pytest.fixture
def etl(tmp_path) -> Path:
    """A fake ETLegacy server dir with a pre-0.8.0 (v0.7.4-style) install.

    Contains admin files that must survive every operation: server.cfg,
    other cfgs, logs, an admin pk3 and edited omni-bot user config.
    """
    root = tmp_path / "etlegacy"
    (root / "etmain").mkdir(parents=True)
    (root / "etlded.x86_64").write_bytes(b"engine")
    m = root / "vanguard"
    files = {
        "vanguard_v0.7.4.pk3": b"pk3-old",
        "description.txt": b"VanguardMod",
        "qagame.mp.x86_64.so": b"qa-old",
        "tvgame.mp.x86_64.so": b"tv-old",
        "cgame.mp.x86_64.so": b"cg-old",       # pre-0.8.0 loose client modules
        "ui.mp.x86_64.so": b"ui-old",
        "cgame_mp_x64.dll": b"cgdll-old",
        "ui_mp_x86.dll": b"uidll-old",
        "qagame_mp_x64.dll": b"qadll-old",
        "server.cfg": b"set sv_hostname admin",  # admin-owned, must never change
        "cup.cfg": b"admin cfg",
        "vanguard_maps.pk3": b"admin pk3",
        "etconsole.log": b"log",
        "telemetry/match.json": b"{}",
        "omni-bot/omnibot_et.x86_64.so": b"ob-old",
        "omni-bot/et/nav/oasis.way": b"nav-old",
        "omni-bot/et/nav/custom_admin.way": b"admin waypoint",
        "omni-bot/et/user/omni-bot.txt": b"admin edited bot cfg",
    }
    for rel, data in files.items():
        p = m / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return root


def snapshot(root: Path) -> dict[str, bytes]:
    """Every file below root (excluding backups/locks) -> content."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not rel.startswith(vu.BACKUP_PREFIX):
            out[rel] = p.read_bytes()
    return out
