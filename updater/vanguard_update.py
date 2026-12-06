#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""vanguard-update — check for and install VanguardMod server updates.

What it does
------------
* ``vanguard-update --check`` asks the GitHub API for the newest stable
  VanguardMod release and compares it with the version installed in
  ``<etl-dir>/vanguard/``. Exit 0 = up to date, 10 = update available,
  anything else = error, so it can drive a cron job / scheduled task.
* ``vanguard-update`` (no mode flag) downloads
  ``vanguard-<ver>-server.zip``, verifies its SHA-256 against the
  ``digest`` GitHub publishes for the release asset, extracts it into a
  staging directory on the same filesystem, moves the files it replaces
  into ``vanguard-backup-<oldver>-<timestamp>/`` and then moves the new
  files into place.
* ``vanguard-update --rollback`` puts the newest backup back.

Why a single stdlib-only file
-----------------------------
Server admins run this on game servers that often have nothing but a
system Python. One file without dependencies can be copied with
``curl``/``wget`` and run as ``python3 vanguard_update.py`` — no pip, no
venv. The same file is also an installable module (see pyproject.toml)
that provides the ``vanguard-update`` command via pip/pipx.

Safety model (the short version; details at each function)
----------------------------------------------------------
* The tool only ever touches files it *owns* (see ``classify``): the
  versioned mod pk3, the game modules (qagame/tvgame and the pre-0.8.0
  loose cgame/ui), ``description.txt`` and the shipped Omni-bot files.
  ``server.cfg``, other cfgs, logs, telemetry and Omni-bot user data are
  never written, moved or deleted.
* Nothing changes before the download is verified and fully extracted.
* Every file that is replaced or removed is moved into a backup first;
  if anything fails half-way, the files already swapped are put back.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# Version of this tool (not of the mod). Kept in sync with updater/VERSION
# by hand; a test asserts that both match so they cannot drift apart.
__version__ = "0.1.0"

# ---------------------------------------------------------------------------
# Exit codes — part of the public interface (documented in README.md).
# Cron jobs and scripts branch on them, so never renumber existing ones.
# ---------------------------------------------------------------------------
EXIT_OK = 0                 # up to date / action succeeded
EXIT_ERROR = 1              # any other error (filesystem, bad install dir, ...)
EXIT_USAGE = 2              # bad command line (argparse uses 2 as well)
EXIT_NETWORK = 3            # GitHub API / download failed
EXIT_VERIFY = 4             # checksum mismatch, missing digest, unsafe archive
EXIT_SERVER_RUNNING = 5     # an etlded process seems to run; use --force
EXIT_NO_BACKUP = 6          # --rollback found nothing to restore
EXIT_UPDATE_AVAILABLE = 10  # only from --check: a newer release exists

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_REPO = "vanguardmod/vanguard"
API_ROOT = "https://api.github.com"
# Fixed, generic User-Agent: GitHub rejects requests without one, and we
# deliberately send nothing that identifies the admin or the host.
USER_AGENT = f"vanguard-update/{__version__}"
MOD_DIR_NAME = "vanguard"
BACKUP_PREFIX = "vanguard-backup-"
BACKUP_META = "backup.json"
LOCK_NAME = ".vanguard-update.lock"
STAGING_PREFIX = ".vanguard-update-staging-"
HTTP_TIMEOUT = 60  # seconds per socket operation, not for the whole download

# Size limits for the downloaded archive. The v0.7.4 server zip is ~67 MB
# compressed / ~132 MB extracted with ~3,200 entries, so these leave a lot
# of headroom while still stopping a zip bomb or a runaway download long
# before it fills the disk of a game server.
MAX_DOWNLOAD_BYTES = 1 * 1024**3        # 1 GiB compressed
MAX_TOTAL_UNCOMPRESSED = 4 * 1024**3    # 4 GiB extracted in total
MAX_FILE_UNCOMPRESSED = 1 * 1024**3     # 1 GiB for a single member
MAX_ENTRIES = 50_000
MAX_RATIO = 200                         # uncompressed/compressed per member

# A lock older than this is assumed to come from a crashed run (e.g. the
# machine rebooted mid-update) and is taken over instead of blocking cron
# forever.
STALE_LOCK_SECONDS = 6 * 3600

# Default number of backups kept after a successful update. Each backup
# holds the previous mod files (~100+ MB), so unbounded growth would fill
# small VPS disks over a few months of updates.
DEFAULT_KEEP_BACKUPS = 3

# ---------------------------------------------------------------------------
# Ownership rules — which paths inside vanguard/ this tool may manage.
# ---------------------------------------------------------------------------
# Versioned mod pk3: vanguard_v0.7.4.pk3, vanguard_v0.7.2.3.pk3,
# vanguard_v0.5.2-rc2.pk3 and, since VanguardMod v0.15.1, the zero-padded
# vanguard_v000.015.001.pk3 (\d+ takes the leading zeros). Deliberately NOT a plain "vanguard_*.pk3": an
# admin may keep their own pk3 such as vanguard_maps.pk3 in the mod dir,
# and that must never be treated as a stale mod pk3 and removed.
PK3_RE = re.compile(r"^vanguard_v(\d+(?:\.\d+){1,3}(?:-[0-9A-Za-z.]+)?)\.pk3$")

# Game modules loose in vanguard/. qagame/tvgame are the server modules
# (every layout); cgame/ui were also shipped loose before v0.8.0 and moved
# into the pk3 with v0.8.0. Names per platform:
#   Linux    qagame.mp.x86_64.so / .i386.so / .aarch64.so / .arm.so
#   Windows  qagame_mp_x64.dll / qagame_mp_x86.dll
#   macOS    qagame_mac (universal binary)
MODULE_RE = re.compile(r"^(?:qagame|tvgame|cgame|ui)(?:[._]mp[._][0-9A-Za-z_.]+|_mac)$")

# Other single files at the top of vanguard/ that ship with the mod.
OWNED_TOP_FILES = frozenset({"description.txt"})

# Omni-bot ships under vanguard/omni-bot/. Everything in there is owned,
# except these subtrees, which hold data the admin or the bot writes at
# runtime: user/omni-bot.txt is the admin-edited bot config, logs/ is
# runtime output. Files from the release are only *seeded* there (written
# when missing), never overwritten, backed up or removed.
OMNIBOT_DIR = "omni-bot"
OMNIBOT_USER_PREFIXES = ("omni-bot/et/user/", "omni-bot/et/logs/")


def classify(rel: str) -> str:
    """Return how the updater treats a path relative to vanguard/.

    ``rel`` uses forward slashes (zip style). Results:

    * ``"owned"``  — shipped by the mod; may be replaced/removed (after backup)
    * ``"seed"``   — Omni-bot user/log data: only created when missing
    * ``"foreign"``— not ours (server.cfg, logs, telemetry, admin pk3s, ...)

    Every write/move/delete in this tool goes through this one function,
    which is what makes the "never touches server.cfg" promise checkable.
    """
    parts = rel.split("/")
    if len(parts) == 1:
        name = parts[0]
        if PK3_RE.match(name) or MODULE_RE.match(name) or name in OWNED_TOP_FILES:
            return "owned"
        return "foreign"
    if parts[0] == OMNIBOT_DIR:
        if any(rel.startswith(p) for p in OMNIBOT_USER_PREFIXES):
            return "seed"
        return "owned"
    return "foreign"


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------
_VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+){0,3})(?:-([0-9A-Za-z.]+))?$")


@dataclass(frozen=True, eq=False)
class Version:
    """A VanguardMod version such as v0.7.4, v0.7.2.3 or v0.5.2-rc2.

    Mod tags have three *or four* numeric parts (v0.7.2.3 exists), so the
    numbers are padded to four for comparison: v0.7.2 == v0.7.2.0.
    A suffix (-rc2, -beta1, ...) marks a pre-release, which sorts before
    the same numbers without suffix (v0.5.2-rc3 < v0.5.2). Suffixes are
    compared by their trailing number first, so rc10 > rc9.
    """

    nums: tuple[int, int, int, int]
    suffix: str
    raw: str

    @classmethod
    def parse(cls, text: str) -> Version | None:
        m = _VERSION_RE.match(text.strip())
        if not m:
            return None
        nums = [int(x) for x in m.group(1).split(".")]
        # Canonical spelling: since VanguardMod v0.15.1 the mod pk3 name
        # carries zero-padded numbers (vanguard_v000.015.001.pk3), so that
        # ETLegacy's name-ordered pk3 loading picks the newest release
        # (scripts/ci/pk3-name.sh in vanguardmod/vanguard). int() already
        # compares them correctly; rebuilding the text from the numbers
        # makes "installed: v0.15.1" print like the release tag instead of
        # "v000.015.001". Unpadded input comes out unchanged.
        raw = "v" + ".".join(str(n) for n in nums)
        if m.group(2):
            raw += "-" + m.group(2)
        nums += [0] * (4 - len(nums))
        return cls(tuple(nums), m.group(2) or "", raw)  # type: ignore[arg-type]

    @property
    def is_prerelease(self) -> bool:
        return bool(self.suffix)

    def _key(self) -> tuple:
        if not self.suffix:
            # (1, ...) sorts after any (0, ...) pre-release of the same numbers.
            return (self.nums, 1, 0, "")
        m = re.search(r"(\d+)$", self.suffix)
        return (self.nums, 0, int(m.group(1)) if m else 0, self.suffix)

    def __lt__(self, other: Version) -> bool:
        return self._key() < other._key()

    def __le__(self, other: Version) -> bool:
        return self._key() <= other._key()

    def __gt__(self, other: Version) -> bool:
        return self._key() > other._key()

    def __ge__(self, other: Version) -> bool:
        return self._key() >= other._key()

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Version) and self._key() == other._key()

    def __hash__(self) -> int:
        return hash(self._key())

    def __str__(self) -> str:
        return self.raw


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class UpdateError(Exception):
    """An error with the exit code the CLI should return for it."""

    def __init__(self, message: str, code: int = EXIT_ERROR):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
# Install-dir detection
# ---------------------------------------------------------------------------
def _looks_like_etl_dir(path: Path) -> bool:
    """True if ``path`` looks like an ETLegacy (server) install root.

    Markers: the mod dir itself, etmain/ or legacy/ (always there in an
    ETLegacy install) or an etlded* binary. Any one is enough — dedicated
    server packages differ a bit between distributions.
    """
    if (path / MOD_DIR_NAME).is_dir() or (path / "etmain").is_dir() or (path / "legacy").is_dir():
        return True
    try:
        return any(p.name.lower().startswith("etlded") for p in path.iterdir())
    except OSError:
        return False


def find_etl_dir(explicit: str | None, cwd: Path | None = None) -> Path:
    """Resolve the ETLegacy install directory.

    Order: ``--etl-dir`` > ``VANGUARD_ETL_DIR`` env (handy for cron, where
    the cwd is the home dir) > the current directory > its parent when the
    admin happens to stand inside vanguard/ itself.
    """
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.is_dir():
            raise UpdateError(f"--etl-dir {p} is not a directory")
        if not _looks_like_etl_dir(p):
            raise UpdateError(
                f"{p} does not look like an ETLegacy install "
                "(no vanguard/, etmain/, legacy/ or etlded binary)"
            )
        return p
    env = os.environ.get("VANGUARD_ETL_DIR")
    if env:
        return find_etl_dir(env)
    cwd = (cwd or Path.cwd()).resolve()
    if cwd.name == MOD_DIR_NAME and _looks_like_etl_dir(cwd.parent):
        return cwd.parent
    if _looks_like_etl_dir(cwd):
        return cwd
    raise UpdateError(
        f"{cwd} does not look like an ETLegacy install; run the command in the "
        "server directory or pass --etl-dir /path/to/etlegacy-server"
    )


# ---------------------------------------------------------------------------
# Installed version
# ---------------------------------------------------------------------------
def installed_pk3s(mod_dir: Path) -> list[tuple[Version, str]]:
    """All versioned mod pk3s in ``mod_dir``, sorted oldest → newest."""
    found = []
    if mod_dir.is_dir():
        for p in mod_dir.iterdir():
            m = PK3_RE.match(p.name)
            if m and p.is_file():
                v = Version.parse(m.group(1))
                if v:
                    found.append((v, p.name))
    return sorted(found)


def detect_installed_version(mod_dir: Path) -> Version | None:
    """Installed mod version, read from the pk3 name ``vanguard_vX.Y.Z.pk3``.

    The server zip ships no separate version marker (checked for v0.7.4
    and the v0.8.0 layout), and the pk3 name is exactly what the server
    loads and offers to clients, so it is the most truthful signal. If an
    old pk3 was left behind by a manual install, the newest one wins —
    the update cleans the others up.
    """
    pk3s = installed_pk3s(mod_dir)
    return pk3s[-1][0] if pk3s else None


# ---------------------------------------------------------------------------
# HTTP / GitHub API
# ---------------------------------------------------------------------------
# The opener is injectable so tests can serve fake API responses and fake
# zips without any network access: it gets a urllib Request and returns a
# file-like response object with .read(), .status/.getcode() and .headers.
Opener = Callable[[urllib.request.Request], object]


def _default_opener(req: urllib.request.Request):
    return urllib.request.urlopen(req, timeout=HTTP_TIMEOUT)  # noqa: S310 (https only, see _request)


@dataclass
class GitHub:
    repo: str = DEFAULT_REPO
    opener: Opener = _default_opener
    token: str | None = None

    def _request(self, url: str, accept: str, api: bool) -> urllib.request.Request:
        if not url.startswith("https://"):
            # Never fetch anything over plain HTTP or from file:// URLs,
            # even if an API response tried to point us there.
            raise UpdateError(f"refusing non-HTTPS URL: {url}", EXIT_NETWORK)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        if api:
            req.add_header("X-GitHub-Api-Version", "2022-11-28")
            if self.token:
                # add_unredirected_header: the token goes to api.github.com
                # only and is NOT forwarded if GitHub redirects us elsewhere.
                req.add_unredirected_header("Authorization", f"Bearer {self.token}")
        return req

    def api_get(self, path: str):
        url = f"{API_ROOT}/repos/{self.repo}/{path}"
        try:
            with self.opener(self._request(url, "application/vnd.github+json", api=True)) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            hint = ""
            if e.code in (403, 429):
                hint = " (API rate limit? set GITHUB_TOKEN to raise it)"
            elif e.code == 404:
                hint = " (repo, release or tag not found)"
            raise UpdateError(f"GitHub API {url}: HTTP {e.code}{hint}", EXIT_NETWORK) from e
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise UpdateError(f"GitHub API {url}: {e}", EXIT_NETWORK) from e

    def download(self, url: str, dest: Path, expected_size: int | None) -> None:
        """Stream ``url`` into ``dest``, enforcing MAX_DOWNLOAD_BYTES.

        No Authorization header: release assets are public, and the
        download is redirected to a CDN host that must not see the token.
        """
        limit = MAX_DOWNLOAD_BYTES
        if expected_size is not None and expected_size > limit:
            raise UpdateError(f"asset is {expected_size} bytes, over the {limit} byte limit", EXIT_VERIFY)
        got = 0
        try:
            with self.opener(self._request(url, "application/octet-stream", api=False)) as r, \
                    open(dest, "wb") as f:
                while True:
                    chunk = r.read(1024 * 1024)
                    if not chunk:
                        break
                    got += len(chunk)
                    if got > limit:
                        raise UpdateError("download exceeds the size limit; aborted", EXIT_VERIFY)
                    f.write(chunk)
        except urllib.error.HTTPError as e:
            raise UpdateError(f"download {url}: HTTP {e.code}", EXIT_NETWORK) from e
        except (urllib.error.URLError, OSError) as e:
            raise UpdateError(f"download {url}: {e}", EXIT_NETWORK) from e
        if expected_size is not None and got != expected_size:
            raise UpdateError(
                f"download incomplete: got {got} bytes, release says {expected_size}", EXIT_NETWORK
            )


@dataclass
class Release:
    version: Version
    tag: str
    asset_name: str
    asset_url: str
    asset_size: int | None
    digest: str | None   # "sha256:<hex>" exactly as GitHub returns it, or None


def _server_asset(rel: dict) -> dict | None:
    """The ``vanguard-<tag>-server.zip`` asset of a release, if attached."""
    wanted = f"vanguard-{rel.get('tag_name')}-server.zip"
    for a in rel.get("assets") or []:
        if a.get("name") == wanted:
            return a
    return None


def _to_release(rel: dict) -> Release | None:
    v = Version.parse(str(rel.get("tag_name", "")))
    if v is None:
        return None
    asset = _server_asset(rel)
    if asset is None:
        return None
    return Release(
        version=v,
        tag=rel["tag_name"],
        asset_name=asset["name"],
        asset_url=asset.get("browser_download_url", ""),
        asset_size=asset.get("size"),
        digest=asset.get("digest"),
    )


def latest_release(gh: GitHub, include_pre: bool = False, tag: str | None = None) -> Release:
    """Newest installable release (or the one named by ``--tag``).

    Pre-releases are skipped unless ``include_pre``. A release counts as
    pre-release if GitHub flags it OR its tag has a suffix: the old
    v0.5.2-rc2/-rc3 releases are *not* flagged on GitHub, and an admin on
    the stable channel must never be offered an rc. Releases without a
    server zip are skipped too (e.g. a release whose build is still
    uploading). We pick the highest version rather than the first list
    entry, so a re-published old release cannot look "newest".
    """
    if tag:
        rel = _to_release(gh.api_get(f"releases/tags/{tag}"))
        if rel is None:
            raise UpdateError(f"release {tag} has no vanguard-{tag}-server.zip asset", EXIT_NETWORK)
        return rel
    data = gh.api_get("releases?per_page=50")
    candidates = []
    for r in data:
        if r.get("draft"):
            continue
        rel = _to_release(r)
        if rel is None:
            continue
        if not include_pre and (r.get("prerelease") or rel.version.is_prerelease):
            continue
        candidates.append(rel)
    if not candidates:
        raise UpdateError(f"no installable release found in {gh.repo}", EXIT_NETWORK)
    return max(candidates, key=lambda x: x.version)


# ---------------------------------------------------------------------------
# Verification + safe extraction
# ---------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_digest(path: Path, digest: str | None, no_verify: bool) -> None:
    """Compare the file's SHA-256 with GitHub's asset ``digest`` field.

    GitHub computes the digest server-side when the asset is uploaded and
    returns it as ``"sha256:<hex>"``. Missing digest = fail closed: an
    update that cannot be verified is not installed unless the admin
    explicitly says ``--no-verify``.
    """
    if no_verify:
        print("WARNING: --no-verify given, the download is NOT checked.", file=sys.stderr)
        return
    if not digest:
        raise UpdateError(
            "the release asset has no SHA-256 digest, refusing to install an unverified "
            "download (use --no-verify to override)", EXIT_VERIFY
        )
    algo, _, expected = digest.partition(":")
    if algo.lower() != "sha256" or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise UpdateError(f"unsupported digest format {digest!r}", EXIT_VERIFY)
    actual = sha256_file(path)
    if actual.lower() != expected.lower():
        raise UpdateError(
            f"SHA-256 mismatch: expected {expected.lower()}, got {actual}; nothing was changed",
            EXIT_VERIFY,
        )


def _safe_member_rel(name: str) -> str | None:
    """Validate a zip member name; return its path relative to vanguard/.

    Returns None for members outside ``vanguard/`` (LICENSE, INSTALL.md,
    ...) which the updater does not install. Raises for anything that
    could escape the target directory: absolute paths, drive letters,
    backslashes (a Windows separator smuggled into a POSIX name), ``..``
    or empty components, NUL bytes and ``:`` (NTFS alternate streams).
    """
    if "\\" in name or "\x00" in name or ":" in name:
        raise UpdateError(f"unsafe path in archive: {name!r}", EXIT_VERIFY)
    if name.startswith("/"):
        raise UpdateError(f"absolute path in archive: {name!r}", EXIT_VERIFY)
    parts = PurePosixPath(name).parts
    if any(p in ("..", ".") for p in name.rstrip("/").split("/")):
        raise UpdateError(f"path traversal in archive: {name!r}", EXIT_VERIFY)
    if not parts or parts[0] != MOD_DIR_NAME:
        return None
    rel = "/".join(parts[1:])
    return rel or None


@dataclass
class StagedRelease:
    """Result of extracting a server zip into a staging directory."""

    root: Path                       # staging dir; contains vanguard/...
    files: dict[str, str]            # rel path -> classify() result
    skipped_foreign: list[str] = field(default_factory=list)
    # Empty directories the release ships in the omni-bot user/log area
    # (e.g. omni-bot/et/logs/). Created when missing so Omni-bot finds
    # its log dir on a fresh install; never removed by the updater.
    seed_dirs: list[str] = field(default_factory=list)
    pk3_name: str | None = None


def extract_release(zip_path: Path, staging: Path) -> StagedRelease:
    """Extract the ``vanguard/`` part of a server zip into ``staging``.

    Checks run over the whole member list *before* anything is written:
    entry count, total/per-member size, compression ratio (zip bombs),
    symlinks, unsafe names, duplicates (incl. case-only duplicates, which
    would collide on Windows). Members that ``classify()`` calls foreign —
    say a future zip carrying a vanguard/server.cfg — are skipped and
    reported, so a release can never overwrite admin files.
    """
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        raise UpdateError(f"not a valid zip: {e}", EXIT_VERIFY) from e
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise UpdateError(f"archive has {len(infos)} entries (limit {MAX_ENTRIES})", EXIT_VERIFY)
        total = 0
        seen: set[str] = set()
        plan: list[tuple[zipfile.ZipInfo, str]] = []
        staged = StagedRelease(root=staging, files={})
        for info in infos:
            rel = _safe_member_rel(info.filename)
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise UpdateError(f"symlink in archive: {info.filename!r}", EXIT_VERIFY)
            if rel is None:
                continue
            if info.is_dir():
                if classify(rel.rstrip("/") + "/") == "seed":
                    staged.seed_dirs.append(rel.rstrip("/"))
                continue
            if info.file_size > MAX_FILE_UNCOMPRESSED:
                raise UpdateError(f"{info.filename} is too large ({info.file_size} bytes)", EXIT_VERIFY)
            if info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 1024**2:
                raise UpdateError(f"{info.filename}: suspicious compression ratio", EXIT_VERIFY)
            total += info.file_size
            if total > MAX_TOTAL_UNCOMPRESSED:
                raise UpdateError("archive expands beyond the size limit", EXIT_VERIFY)
            key = rel.lower()
            if key in seen:
                raise UpdateError(f"duplicate entry in archive: {info.filename!r}", EXIT_VERIFY)
            seen.add(key)
            kind = classify(rel)
            if kind == "foreign":
                staged.skipped_foreign.append(rel)
                continue
            plan.append((info, rel))
        # A file path that is also used as a directory prefix ("a" and "a/b")
        # cannot be represented on disk; reject rather than half-extract.
        for rel in seen:
            parent = rel.rsplit("/", 1)[0] if "/" in rel else None
            while parent:
                if parent in seen:
                    raise UpdateError(f"archive uses {parent!r} as file and directory", EXIT_VERIFY)
                parent = parent.rsplit("/", 1)[0] if "/" in parent else None

        mod_root = staging / MOD_DIR_NAME
        for info, rel in plan:
            dest = mod_root.joinpath(*rel.split("/"))
            # Belt and braces: after joining, the path must still be inside
            # the staging mod dir (catches anything the name check missed).
            if os.path.commonpath([str(dest.resolve()), str(mod_root.resolve())]) != str(mod_root.resolve()):
                raise UpdateError(f"path escapes target: {info.filename!r}", EXIT_VERIFY)
            dest.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with zf.open(info) as src, open(dest, "wb") as out:
                # Count real bytes instead of trusting file_size from the
                # header, which an attacker controls.
                for chunk in iter(lambda: src.read(1024 * 1024), b""):
                    written += len(chunk)
                    if written > info.file_size or written > MAX_FILE_UNCOMPRESSED:
                        raise UpdateError(f"{info.filename} is larger than declared", EXIT_VERIFY)
                    out.write(chunk)
            # Keep the executable bit for .so modules on POSIX; drop
            # setuid/setgid/sticky and anything group/world-writable.
            perm = (info.external_attr >> 16) & 0o755
            if os.name == "posix":
                os.chmod(dest, perm if perm else 0o644)
            staged.files[rel] = classify(rel)
            if PK3_RE.match(rel):
                staged.pk3_name = rel
    if not staged.pk3_name:
        raise UpdateError("archive contains no vanguard/vanguard_vX.Y.Z.pk3 — not a server zip?", EXIT_VERIFY)
    return staged


# ---------------------------------------------------------------------------
# Running-server detection (best effort)
# ---------------------------------------------------------------------------
def _is_within(path: str, root: Path) -> bool:
    try:
        return os.path.commonpath([os.path.realpath(path), str(root.resolve())]) == str(root.resolve())
    except ValueError:  # different drives on Windows
        return False


def running_servers(etl_dir: Path) -> list[str]:
    """Describe etlded processes that may be using ``etl_dir``.

    Why: on Windows a loaded qagame DLL cannot be replaced at all, and on
    Linux replacing modules under a running server works but the server
    keeps running the old code (and clients get offered a pk3 that is
    gone), so the admin should stop it first.

    Linux: read /proc; a process whose exe or cwd we can read and that is
    clearly *outside* etl_dir is ignored, so other server instances on the
    same host do not block this one. Windows: ``tasklist``; macOS/BSD:
    ``ps``. These cannot tell which directory a process uses, so any
    etlded counts. Failures to inspect are ignored (best effort).
    """
    found: list[str] = []
    proc = Path("/proc")
    if sys.platform.startswith("linux") and proc.is_dir():
        for d in proc.iterdir():
            if not d.name.isdigit():
                continue
            try:
                comm = (d / "comm").read_text().strip()
            except OSError:
                continue
            if not comm.lower().startswith("etlded"):
                continue
            locs = []
            for link in ("exe", "cwd"):
                try:
                    locs.append(os.readlink(d / link))
                except OSError:
                    pass
            if locs and not any(_is_within(p, etl_dir) for p in locs):
                continue
            found.append(f"pid {d.name} ({comm})")
        return found
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                                 text=True, timeout=20, check=False).stdout
            for line in out.splitlines():
                cols = [c.strip('"') for c in line.split('","')]
                if cols and cols[0].lower().startswith("etlded"):
                    found.append(f"pid {cols[1] if len(cols) > 1 else '?'} ({cols[0]})")
        else:
            out = subprocess.run(["ps", "-A", "-o", "pid=,comm="], capture_output=True,
                                 text=True, timeout=20, check=False).stdout
            for line in out.splitlines():
                pid, _, comm = line.strip().partition(" ")
                if os.path.basename(comm.strip()).lower().startswith("etlded"):
                    found.append(f"pid {pid} ({comm.strip()})")
    except (OSError, subprocess.SubprocessError):
        pass
    return found


# ---------------------------------------------------------------------------
# Lock (prevents two overlapping cron runs from interleaving file moves)
# ---------------------------------------------------------------------------
class Lock:
    def __init__(self, etl_dir: Path):
        self.path = etl_dir / LOCK_NAME
        self.held = False

    def __enter__(self):
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                except OSError:
                    continue  # vanished between the two calls: just retry
                if age > STALE_LOCK_SECONDS:
                    self.path.unlink(missing_ok=True)
                    continue
                raise UpdateError(
                    f"another vanguard-update seems to be running ({self.path} exists); "
                    "delete it if that is not the case"
                ) from None
            with os.fdopen(fd, "w") as f:
                f.write(f"{os.getpid()}\n")
            self.held = True
            return self
        raise UpdateError(f"could not create lock {self.path}")

    def __exit__(self, *exc):
        if self.held:
            self.path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------
@dataclass
class Plan:
    """What an update will do, computed before anything is touched."""

    install: list[str] = field(default_factory=list)    # new files (did not exist)
    replace: list[str] = field(default_factory=list)    # existing owned files with new content
    remove: list[str] = field(default_factory=list)     # stale owned files no longer shipped
    seed: list[str] = field(default_factory=list)       # omni-bot user files created because missing
    unchanged: int = 0                                  # identical files left alone

    @property
    def empty(self) -> bool:
        return not (self.install or self.replace or self.remove or self.seed)


def _same_content(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and sha256_file(a) == sha256_file(b)
    except OSError:
        return False


def make_plan(mod_dir: Path, staged: StagedRelease) -> Plan:
    """Diff the staged release against the installed mod dir.

    Stale-file rules (only applied to *owned* paths, see classify()):
    * every versioned ``vanguard_v*.pk3`` that is not the new pk3;
    * every top-level game module the new release does not ship — this is
      what removes the loose cgame/ui files of pre-0.8.0 layouts once a
      0.8.0+ release is installed (cgame/ui now live in the pk3 only).
    Omni-bot files that disappeared from a release are left in place:
    without a manifest of what an older release shipped we cannot tell
    them apart from waypoints an admin added, and leftovers are harmless.
    """
    plan = Plan()
    new_root = staged.root / MOD_DIR_NAME
    for rel, kind in sorted(staged.files.items()):
        target = mod_dir.joinpath(*rel.split("/"))
        if kind == "seed":
            if not target.exists():
                plan.seed.append(rel)
            continue
        if not target.exists():
            plan.install.append(rel)
        elif _same_content(target, new_root.joinpath(*rel.split("/"))):
            plan.unchanged += 1
        else:
            plan.replace.append(rel)
    if mod_dir.is_dir():
        for p in sorted(mod_dir.iterdir()):
            if not p.is_file() or p.is_symlink() or p.name in staged.files:
                continue
            if PK3_RE.match(p.name) or MODULE_RE.match(p.name):
                plan.remove.append(p.name)
    return plan


def print_plan(plan: Plan, out=None, verbose: bool = False) -> None:
    # Resolve sys.stdout at call time, not at import time, so redirected
    # stdout (tests, wrappers) is honoured.
    out = out or sys.stdout

    def section(title: str, items: list[str]):
        if not items:
            return
        print(f"  {title} ({len(items)}):", file=out)
        # Omni-bot ships ~3,000 files; list them only in verbose mode.
        shown = items if verbose else [i for i in items if "/" not in i]
        for i in shown:
            print(f"    {i}", file=out)
        hidden = len(items) - len(shown)
        if hidden:
            print(f"    ... and {hidden} file(s) under omni-bot/ (use -v to list)", file=out)

    section("install new", plan.install)
    section("replace (old copy goes to backup)", plan.replace)
    section("remove stale (moved to backup)", plan.remove)
    section("create missing omni-bot user file", plan.seed)
    if plan.unchanged:
        print(f"  unchanged: {plan.unchanged} file(s)", file=out)


# ---------------------------------------------------------------------------
# Applying an update (with automatic undo on failure)
# ---------------------------------------------------------------------------
def _timestamp() -> str:
    # UTC + microseconds: unique and sortable even for two runs per second.
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _move(src: Path, dst: Path) -> None:
    """Move within one filesystem (``os.replace`` = atomic rename).

    Staging and backups live in etl_dir, next to vanguard/, so every move
    is a rename on the same filesystem: a file is either the old or the
    new version, never half-written. Falls back to copy+delete only if
    someone made vanguard/ a mount point of its own.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV:  # only a cross-device move gets the fallback
            raise
        shutil.copy2(src, dst)
        os.unlink(src)


def _write_meta(backup_dir: Path, meta: dict) -> None:
    tmp = backup_dir / (BACKUP_META + ".tmp")
    tmp.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, backup_dir / BACKUP_META)


def apply_plan(etl_dir: Path, staged: StagedRelease, plan: Plan,
               old_version: Version | None, new_version: Version) -> Path:
    """Swap the files; return the backup directory.

    Order of operations, chosen so that a crash at any point is recoverable:
    1. create the backup dir and write backup.json listing *everything*
       that will be moved (journal first);
    2. move each replaced/removed file into the backup, then move the new
       file in;
    3. on any exception, undo the moves done so far and re-raise.
    backup.json records which paths were added so --rollback can delete
    them again (e.g. the new pk3), and which were moved away so it can put
    them back.
    """
    mod_dir = etl_dir / MOD_DIR_NAME
    old = str(old_version) if old_version else "none"
    backup_dir = etl_dir / f"{BACKUP_PREFIX}{old}-{_timestamp()}"
    backup_dir.mkdir()
    files_dir = backup_dir / "files"
    meta = {
        "tool": f"vanguard-update {__version__}",
        "created": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "from_version": old,
        "to_version": str(new_version),
        "moved_to_backup": sorted(plan.replace + plan.remove),
        # Seeded omni-bot user files are recorded separately and are NOT
        # deleted by --rollback: the admin may have edited them since.
        "added": sorted(plan.install),
        "seeded": sorted(plan.seed),
        "restored": False,
    }
    _write_meta(backup_dir, meta)
    new_root = staged.root / MOD_DIR_NAME
    done_backup: list[str] = []
    done_add: list[str] = []
    try:
        mod_dir.mkdir(exist_ok=True)
        for rel in staged.seed_dirs:
            mod_dir.joinpath(*rel.split("/")).mkdir(parents=True, exist_ok=True)
        for rel in plan.replace + plan.remove:
            _move(mod_dir.joinpath(*rel.split("/")), files_dir.joinpath(*rel.split("/")))
            done_backup.append(rel)
        for rel in plan.replace + plan.install + plan.seed:
            _move(new_root.joinpath(*rel.split("/")), mod_dir.joinpath(*rel.split("/")))
            done_add.append(rel)
    except BaseException:
        # Undo: delete what we put in, move back what we took out.
        for rel in done_add:
            try:
                mod_dir.joinpath(*rel.split("/")).unlink()
            except OSError:
                pass
        for rel in done_backup:
            try:
                _move(files_dir.joinpath(*rel.split("/")), mod_dir.joinpath(*rel.split("/")))
            except OSError as e:
                print(f"ERROR: could not restore {rel} from {backup_dir}: {e}", file=sys.stderr)
        meta["restored"] = True
        meta["note"] = "update failed and was undone automatically"
        _write_meta(backup_dir, meta)
        raise
    return backup_dir


# ---------------------------------------------------------------------------
# Backups + rollback
# ---------------------------------------------------------------------------
def list_backups(etl_dir: Path) -> list[tuple[Path, dict]]:
    """Backups with readable metadata, oldest → newest (by creation time)."""
    out = []
    for p in etl_dir.iterdir():
        if p.is_dir() and p.name.startswith(BACKUP_PREFIX):
            try:
                meta = json.loads((p / BACKUP_META).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append((p, meta))
    out.sort(key=lambda t: (t[1].get("created", ""), t[0].name))
    return out


def rollback(etl_dir: Path, dry_run: bool = False) -> Path:
    """Restore the newest backup that was not restored yet.

    Deletes the files that update added (only if they are owned — a
    tampered backup.json cannot make us delete server.cfg) and moves the
    backed-up files back. The backup is then flagged ``restored`` so a
    second --rollback goes one step further back instead of re-applying
    the same one.
    """
    mod_dir = etl_dir / MOD_DIR_NAME
    candidates = [(p, m) for p, m in list_backups(etl_dir) if not m.get("restored")]
    if not candidates:
        raise UpdateError(f"no backup to restore in {etl_dir}", EXIT_NO_BACKUP)
    backup_dir, meta = candidates[-1]
    added = [r for r in meta.get("added", []) if _rel_ok(r) and classify(r) == "owned"]
    moved = [r for r in meta.get("moved_to_backup", []) if _rel_ok(r) and classify(r) == "owned"]
    print(f"Rolling back {meta.get('to_version')} -> {meta.get('from_version')} from {backup_dir.name}")
    if dry_run:
        print(f"  would delete {len(added)} file(s) added by the update, restore {len(moved)} file(s)")
        return backup_dir
    files_dir = backup_dir / "files"
    for rel in added:
        target = mod_dir.joinpath(*rel.split("/"))
        if target.is_file() and not target.is_symlink():
            target.unlink()
            _prune_empty_dirs(target.parent, mod_dir)
    for rel in moved:
        src = files_dir.joinpath(*rel.split("/"))
        if src.is_file():
            _move(src, mod_dir.joinpath(*rel.split("/")))
        else:
            print(f"WARNING: {rel} missing in backup, not restored", file=sys.stderr)
    meta["restored"] = True
    meta["restored_at"] = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    _write_meta(backup_dir, meta)
    return backup_dir


def _prune_empty_dirs(start: Path, stop: Path) -> None:
    """Remove ``start`` and its parents up to (excluding) ``stop`` while empty.

    A rollback of a fresh omni-bot install would otherwise leave hundreds
    of empty nav/script directories behind. rmdir() only ever succeeds on
    an empty directory, so admin files can never be affected.
    """
    cur = start
    while cur != stop and stop in cur.parents:
        try:
            cur.rmdir()
        except OSError:
            return
        cur = cur.parent


def _rel_ok(rel: str) -> bool:
    """Reject backup.json paths that could point outside vanguard/."""
    try:
        return _safe_member_rel(f"{MOD_DIR_NAME}/{rel}") == rel
    except UpdateError:
        return False


def prune_backups(etl_dir: Path, keep: int) -> list[Path]:
    """Delete all but the ``keep`` newest backups; returns what was deleted.

    ``keep <= 0`` disables pruning. Only directories with our prefix and a
    readable backup.json are candidates, so nothing else is ever deleted.
    """
    if keep <= 0:
        return []
    backups = list_backups(etl_dir)
    victims = [p for p, _ in backups[:-keep]] if len(backups) > keep else []
    for p in victims:
        shutil.rmtree(p, ignore_errors=True)
    return victims


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_check(gh: GitHub, etl_dir: Path, include_pre: bool, tag: str | None, quiet: bool) -> int:
    installed = detect_installed_version(etl_dir / MOD_DIR_NAME)
    rel = latest_release(gh, include_pre, tag)
    newer = installed is None or rel.version > installed
    if not quiet or newer:
        state = "update available" if newer else "up to date"
        print(f"installed: {installed or 'not installed'}  latest: {rel.version}  ({state})")
    if installed is not None and installed > rel.version:
        # e.g. a dev build or a pre-release while on the stable channel.
        print(f"note: installed {installed} is newer than the latest release")
    return EXIT_UPDATE_AVAILABLE if newer else EXIT_OK


def cmd_update(gh: GitHub, etl_dir: Path, args) -> int:
    mod_dir = etl_dir / MOD_DIR_NAME
    installed = detect_installed_version(mod_dir)
    rel = latest_release(gh, args.pre, args.tag)
    print(f"installed: {installed or 'not installed'}  target: {rel.version}")
    if installed is not None and installed == rel.version and not args.tag:
        # --tag always runs, so "--tag <current>" repairs a damaged install.
        print("Already up to date, nothing to do.")
        return EXIT_OK
    if installed is not None and installed > rel.version and not args.tag:
        print(f"Installed {installed} is newer than the latest release; nothing to do "
              "(use --tag to downgrade).")
        return EXIT_OK
    staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=etl_dir))
    try:
        zip_path = staging / rel.asset_name
        print(f"downloading {rel.asset_name} ...")
        gh.download(rel.asset_url, zip_path, rel.asset_size)
        verify_digest(zip_path, rel.digest, args.no_verify)
        if not args.no_verify:
            print("SHA-256 verified.")
        staged = extract_release(zip_path, staging / "x")
        zip_path.unlink()
        for rel_path in staged.skipped_foreign:
            print(f"WARNING: archive file vanguard/{rel_path} is not managed by "
                  "vanguard-update and was skipped", file=sys.stderr)
        plan = make_plan(mod_dir, staged)
        print("Plan:" if not args.dry_run else "Dry run, would do:")
        print_plan(plan, verbose=args.verbose)
        if args.dry_run:
            return EXIT_OK
        if plan.empty:
            print("Files already match the release, nothing to do.")
            return EXIT_OK
        backup_dir = apply_plan(etl_dir, staged, plan, installed, rel.version)
        print(f"Updated to {rel.version}. Backup of replaced files: {backup_dir.name}")
        for p in prune_backups(etl_dir, args.keep_backups):
            print(f"removed old backup {p.name}")
        print("Restart the server to load the new version.")
        return EXIT_OK
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vanguard-update",
        description="Check for and install VanguardMod server updates from GitHub releases.",
        epilog="Exit codes: 0 ok/up to date, 10 update available (--check), 1 error, "
               "2 usage, 3 network, 4 verification/unsafe archive, 5 server running, "
               "6 no backup. Stop the server before updating and restart it afterwards.",
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="only compare installed and latest version (exit 0 / 10)")
    mode.add_argument("--rollback", action="store_true",
                      help="restore the newest backup made by a previous update")
    p.add_argument("--etl-dir", help="ETLegacy server directory (default: $VANGUARD_ETL_DIR or "
                                     "the current directory)")
    p.add_argument("--pre", action="store_true", help="include pre-releases (-rc, -beta, ...)")
    p.add_argument("--tag", help="install/check this release tag instead of the latest, e.g. v0.7.4")
    p.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    p.add_argument("--force", action="store_true",
                   help="proceed although an etlded process seems to be running")
    p.add_argument("--no-verify", action="store_true",
                   help="install even if the SHA-256 digest is missing (NOT recommended)")
    p.add_argument("--keep-backups", type=int, default=DEFAULT_KEEP_BACKUPS, metavar="N",
                   help=f"keep the N newest backups (default {DEFAULT_KEEP_BACKUPS}, 0 = keep all)")
    p.add_argument("--repo", default=DEFAULT_REPO, help=argparse.SUPPRESS)  # for forks/testing
    p.add_argument("-q", "--quiet", action="store_true", help="--check: print only if an update exists")
    p.add_argument("-v", "--verbose", action="store_true", help="list every file in the plan")
    p.add_argument("--version", action="version", version=f"vanguard-update {__version__}")
    return p


def main(argv: list[str] | None = None, opener: Opener | None = None) -> int:
    args = build_parser().parse_args(argv)
    gh = GitHub(repo=args.repo, opener=opener or _default_opener,
                token=os.environ.get("GITHUB_TOKEN") or None)
    try:
        etl_dir = find_etl_dir(args.etl_dir)
        if args.check:
            return cmd_check(gh, etl_dir, args.pre, args.tag, args.quiet)
        # Modifying modes: refuse while the server runs, unless --force.
        # A dry run changes nothing, so it only warns.
        running = running_servers(etl_dir)
        if running:
            msg = "an ETLegacy server seems to be running: " + ", ".join(running)
            if not (args.force or args.dry_run):
                raise UpdateError(msg + " — stop it first or pass --force", EXIT_SERVER_RUNNING)
            print("WARNING: " + msg, file=sys.stderr)
        if args.dry_run:
            # No lock: a dry run only writes into its own staging dir.
            if args.rollback:
                rollback(etl_dir, dry_run=True)
                return EXIT_OK
            return cmd_update(gh, etl_dir, args)
        with Lock(etl_dir):
            if args.rollback:
                rollback(etl_dir)
                print("Rollback done. Restart the server to load the restored version.")
                return EXIT_OK
            return cmd_update(gh, etl_dir, args)
    except UpdateError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_ERROR
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_ERROR


def main_entry() -> None:
    """Console-script entry point (``vanguard-update``); main() returns the code."""
    sys.exit(main())


if __name__ == "__main__":
    main_entry()
