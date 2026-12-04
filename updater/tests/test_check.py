"""--check: exit codes, release selection and HTTP hygiene."""

import urllib.error

from conftest import API, release, serve, server_zip_v080, vu


def run(etl, http, *args):
    return vu.main(["--check", "--etl-dir", str(etl), *args], opener=http)


def test_update_available_exit_10(etl, http, capsys):
    z = server_zip_v080()
    serve(http, [(release("v0.8.0", z), z), (release("v0.7.4", z), z)])
    assert run(etl, http) == vu.EXIT_UPDATE_AVAILABLE
    out = capsys.readouterr().out
    assert "installed: v0.7.4" in out and "latest: v0.8.0" in out


def test_up_to_date_exit_0(etl, http):
    z = server_zip_v080()
    serve(http, [(release("v0.7.4", z), z), (release("v0.7.2.3", z), z)])
    assert run(etl, http) == vu.EXIT_OK


def test_quiet_prints_nothing_when_current(etl, http, capsys):
    z = server_zip_v080()
    serve(http, [(release("v0.7.4", z), z)])
    assert run(etl, http, "-q") == 0
    assert capsys.readouterr().out == ""


def test_not_installed_counts_as_update(etl, http):
    for p in (etl / "vanguard").glob("vanguard_v*.pk3"):
        p.unlink()
    z = server_zip_v080()
    serve(http, [(release("v0.7.4", z), z)])
    assert run(etl, http) == vu.EXIT_UPDATE_AVAILABLE


def test_prereleases_skipped_unless_pre(etl, http):
    z = server_zip_v080()
    serve(http, [
        (release("v0.9.0", z, prerelease=True), z),   # flagged on GitHub
        (release("v0.8.0-rc1", z), z),                # unflagged, but has a suffix
        (release("v0.7.4", z), z),
    ])
    assert run(etl, http) == vu.EXIT_OK
    assert run(etl, http, "--pre") == vu.EXIT_UPDATE_AVAILABLE


def test_release_without_server_zip_is_ignored(etl, http):
    z = server_zip_v080()
    r = release("v0.8.0", z)
    r["assets"][0]["name"] = "vanguard-v0.8.0-client.zip"
    serve(http, [(r, z), (release("v0.7.4", z), z)])
    assert run(etl, http) == vu.EXIT_OK


def test_network_error_exit_3(etl, http):
    http.routes[f"{API}/releases?per_page=50"] = urllib.error.URLError("no route")
    assert run(etl, http) == vu.EXIT_NETWORK


def test_rate_limit_hint(etl, http, capsys):
    http.routes[f"{API}/releases?per_page=50"] = urllib.error.HTTPError("u", 403, "rate", {}, None)
    assert run(etl, http) == vu.EXIT_NETWORK
    assert "GITHUB_TOKEN" in capsys.readouterr().err


def test_headers_and_token_handling(etl, http, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    z = server_zip_v080()
    serve(http, [(release("v0.7.4", z), z)])
    run(etl, http)
    req = http.requests[0]
    assert req.get_header("User-agent").startswith("vanguard-update/")
    # The token must be unredirected: never forwarded to a redirect target.
    assert req.unredirected_hdrs.get("Authorization") == "Bearer t0ken"
    assert "Authorization" not in req.headers


def test_bad_etl_dir_is_error(tmp_path, http):
    assert vu.main(["--check", "--etl-dir", str(tmp_path / "nope")], opener=http) == vu.EXIT_ERROR
