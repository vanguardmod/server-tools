"""update / rollback: verification, safe extraction, allowlist, backups."""

import os
import sys

import pytest
from conftest import make_zip, release, serve, server_zip_v080, snapshot, vu


def update(etl, http, *args):
    return vu.main(["--etl-dir", str(etl), *args], opener=http)


def backups(etl):
    return sorted(p for p in etl.iterdir() if p.name.startswith(vu.BACKUP_PREFIX))


def leftovers(etl):
    """Staging dirs or lock files that must never survive a run."""
    return [p.name for p in etl.iterdir()
            if p.name.startswith(vu.STAGING_PREFIX) or p.name == vu.LOCK_NAME]


ADMIN_FILES = ["vanguard/server.cfg", "vanguard/cup.cfg", "vanguard/vanguard_maps.pk3",
               "vanguard/etconsole.log", "vanguard/telemetry/match.json",
               "vanguard/omni-bot/et/nav/custom_admin.way", "vanguard/omni-bot/et/user/omni-bot.txt"]


def test_update_from_pre080_layout_and_rollback(etl, http):
    before = snapshot(etl)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z), (release("v0.7.4", z), z)])

    assert update(etl, http) == vu.EXIT_OK
    after = snapshot(etl)
    m = "vanguard/"
    # New files in place.
    assert after[m + "vanguard_v0.8.0.pk3"] == b"pk3-new"
    assert after[m + "qagame.mp.x86_64.so"] == b"qa-new"
    assert after[m + "omni-bot/et/nav/oasis.way"] == b"nav-new"
    # Stale old pk3 and the pre-0.8.0 loose cgame/ui modules are gone ...
    for stale in ("vanguard_v0.7.4.pk3", "cgame.mp.x86_64.so", "ui.mp.x86_64.so",
                  "cgame_mp_x64.dll", "ui_mp_x86.dll"):
        assert m + stale not in after
    # ... while every admin file is byte-identical (allowlist).
    for f in ADMIN_FILES:
        assert after[f] == before[f], f
    # Unchanged file is not touched; version now detected as v0.8.0.
    assert str(vu.detect_installed_version(etl / "vanguard")) == "v0.8.0"
    assert len(backups(etl)) == 1 and backups(etl)[0].name.startswith("vanguard-backup-v0.7.4-")
    assert not leftovers(etl)

    # Second run: already current.
    assert update(etl, http) == vu.EXIT_OK
    assert snapshot(etl) == after

    # Rollback restores the exact previous state.
    assert update(etl, http, "--rollback") == vu.EXIT_OK
    assert snapshot(etl) == before
    # The backup is flagged restored; another rollback has nothing to do.
    assert update(etl, http, "--rollback") == vu.EXIT_NO_BACKUP


def test_seed_file_created_when_missing(etl, http):
    (etl / "vanguard/omni-bot/et/user/omni-bot.txt").unlink()
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == 0
    assert (etl / "vanguard/omni-bot/et/user/omni-bot.txt").read_bytes() == b"shipped user cfg"


def test_fresh_install(tmp_path, http):
    root = tmp_path / "etl"
    (root / "etmain").mkdir(parents=True)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(root, http) == 0
    assert (root / "vanguard/vanguard_v0.8.0.pk3").exists()
    # Rolling back a fresh install removes the files and the emptied dirs.
    assert update(root, http, "--rollback") == 0
    # Seeded user files stay (the admin may have edited them).
    left = sorted(p.relative_to(root).as_posix() for p in (root / "vanguard").rglob("*"))
    # So does the shipped (empty) omni-bot log dir.
    assert left == ["vanguard/omni-bot", "vanguard/omni-bot/et", "vanguard/omni-bot/et/logs",
                    "vanguard/omni-bot/et/user", "vanguard/omni-bot/et/user/omni-bot.txt"]


def test_digest_mismatch_aborts_without_changes(etl, http):
    before = snapshot(etl)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z, digest="sha256:" + "0" * 64), z)])
    assert update(etl, http) == vu.EXIT_VERIFY
    assert snapshot(etl) == before
    assert not backups(etl) and not leftovers(etl)


def test_missing_digest_fails_closed(etl, http):
    before = snapshot(etl)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z, digest=None), z)])
    assert update(etl, http) == vu.EXIT_VERIFY
    assert snapshot(etl) == before
    assert update(etl, http, "--no-verify") == vu.EXIT_OK
    assert (etl / "vanguard/vanguard_v0.8.0.pk3").exists()


@pytest.mark.parametrize(
    "evil",
    [
        {"vanguard/../escape.txt": b"x"},
        {"../etmain/pak0.pk3": b"x"},
        {"/etc/passwd": b"x"},
        {"vanguard\\..\\..\\evil.dll": b"x"},
        {"C:/evil.dll": b"x"},
    ],
)
def test_unsafe_paths_rejected(etl, http, evil):
    before = snapshot(etl)
    entries = {"vanguard/vanguard_v0.8.0.pk3": b"p", **evil}
    z = make_zip(entries)
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_VERIFY
    assert snapshot(etl) == before
    assert not (etl.parent / "escape.txt").exists()
    assert not leftovers(etl)


def test_symlink_rejected(etl, http):
    before = snapshot(etl)
    z = make_zip({"vanguard/vanguard_v0.8.0.pk3": b"p"},
                 symlinks={"vanguard/qagame.mp.x86_64.so": "/etc/passwd"})
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_VERIFY
    assert snapshot(etl) == before


def test_oversized_member_rejected(etl, http, monkeypatch):
    monkeypatch.setattr(vu, "MAX_FILE_UNCOMPRESSED", 10)
    z = make_zip({"vanguard/vanguard_v0.8.0.pk3": b"p" * 100})
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_VERIFY


def test_zip_cannot_overwrite_admin_files(etl, http):
    before = snapshot(etl)
    z = make_zip({"vanguard/vanguard_v0.8.0.pk3": b"p", "vanguard/server.cfg": b"pwned",
                  "vanguard/telemetry/match.json": b"pwned"})
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_OK
    assert (etl / "vanguard/server.cfg").read_bytes() == before["vanguard/server.cfg"]
    assert (etl / "vanguard/telemetry/match.json").read_bytes() == b"{}"


def test_dry_run_changes_nothing(etl, http, capsys):
    before = snapshot(etl)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http, "--dry-run") == vu.EXIT_OK
    out = capsys.readouterr().out
    assert "cgame.mp.x86_64.so" in out and "vanguard_v0.8.0.pk3" in out
    assert snapshot(etl) == before
    assert not backups(etl) and not leftovers(etl)


def test_running_server_refused_unless_force(etl, http, monkeypatch):
    monkeypatch.setattr(vu, "running_servers", lambda d: ["pid 1 (etlded.x86_64)"])
    before = snapshot(etl)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_SERVER_RUNNING
    assert update(etl, http, "--rollback") == vu.EXIT_SERVER_RUNNING
    assert snapshot(etl) == before
    # --check is read-only and unaffected.
    assert vu.main(["--check", "--etl-dir", str(etl)], opener=http) == vu.EXIT_UPDATE_AVAILABLE
    assert update(etl, http, "--force") == vu.EXIT_OK


def test_failure_mid_swap_is_undone(etl, http, monkeypatch):
    before = snapshot(etl)
    real_move = vu._move
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 6:
            raise OSError("disk full")
        real_move(src, dst)

    monkeypatch.setattr(vu, "_move", flaky)
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_ERROR
    monkeypatch.setattr(vu, "_move", real_move)
    assert snapshot(etl) == before
    assert not leftovers(etl)
    # The aborted backup is flagged restored, so --rollback ignores it.
    assert update(etl, http, "--rollback") == vu.EXIT_NO_BACKUP


def test_backup_pruning_and_rollback_chain(etl, http):
    s074 = snapshot(etl)
    for i, tag in enumerate(["v0.8.0", "v0.8.1", "v0.8.2"]):
        z = server_zip_v080(tag, marker=f"n{i}".encode())
        serve(http, [(release(tag, z), z)])
        assert update(etl, http, "--keep-backups", "2") == 0
    assert len(backups(etl)) == 2  # the v0.7.4 backup was pruned
    assert update(etl, http, "--rollback") == 0
    assert str(vu.detect_installed_version(etl / "vanguard")) == "v0.8.1"
    assert update(etl, http, "--rollback") == 0
    assert str(vu.detect_installed_version(etl / "vanguard")) == "v0.8.0"
    assert update(etl, http, "--rollback") == vu.EXIT_NO_BACKUP
    assert snapshot(etl)["vanguard/server.cfg"] == s074["vanguard/server.cfg"]


def test_tampered_backup_cannot_delete_admin_files(etl, http):
    import json
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == 0
    b = backups(etl)[0]
    meta = json.loads((b / "backup.json").read_text())
    meta["added"] += ["server.cfg", "../etmain/pak0.pk3"]
    (b / "backup.json").write_text(json.dumps(meta))
    (etl / "etmain/pak0.pk3").write_bytes(b"pak")
    assert update(etl, http, "--rollback") == 0
    assert (etl / "vanguard/server.cfg").exists()
    assert (etl / "etmain/pak0.pk3").exists()


def test_lock_blocks_concurrent_run(etl, http):
    (etl / vu.LOCK_NAME).write_text("123")
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == vu.EXIT_ERROR
    # A stale lock (older than the limit) is taken over.
    old = os.path.getmtime(etl / vu.LOCK_NAME) - vu.STALE_LOCK_SECONDS - 10
    os.utime(etl / vu.LOCK_NAME, (old, old))
    assert update(etl, http) == vu.EXIT_OK


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_module_keeps_exec_bit(etl, http):
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z)])
    assert update(etl, http) == 0
    assert os.stat(etl / "vanguard/qagame.mp.x86_64.so").st_mode & 0o111


def test_update_to_padded_pk3_name(etl, http):
    """VanguardMod v0.15.1+ ships vanguard_v000.015.001.pk3 (numbers zero-padded
    so the engine's name-ordered pk3 loading picks the newest release). The
    update must install it, remove the old plain-named pk3 and report v0.15.1."""
    z = server_zip_v080("v0.15.1", pk3_name="vanguard_v000.015.001.pk3")
    serve(http, [(release("v0.15.1", z), z)])

    assert update(etl, http) == vu.EXIT_OK
    after = snapshot(etl)
    assert after["vanguard/vanguard_v000.015.001.pk3"] == b"pk3-new"
    assert "vanguard/vanguard_v0.7.4.pk3" not in after
    assert str(vu.detect_installed_version(etl / "vanguard")) == "v0.15.1"

    # Second run: already current, nothing to do (no endless re-install
    # because "v000.015.001" != "v0.15.1" as text).
    assert vu.Version.parse("v0.15.1") == vu.detect_installed_version(etl / "vanguard")
