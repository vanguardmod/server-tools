#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Produce the golden files the Go port is compared against.

Why: while the Python and the Go implementation of the config builder
coexist, both must produce byte-identical output (generated server.cfg,
validator messages, CLI text and JSON, admin levels files, search
results, tooltips). This script runs the *Python* package and writes
what it produces into ``internal/parity/testdata/golden/``; the Go test
``internal/parity`` recomputes every case with the Go packages and
compares byte for byte. CI runs this script again and fails when the
committed goldens differ from a fresh run, so a change to either
implementation that is not mirrored in the other is caught.

Usage (from config-builder/, with the package installed, e.g.
``pip install -e .[dev]``)::

    python tools/make_golden.py            # (re)write the goldens
    python tools/make_golden.py --check    # exit 1 if they would change

Reproducibility: the CLI help text depends on the Python version's
argparse (3.13 changed the usage layout and the "choose from" quoting)
and on the terminal width, so the CI job pins Python 3.13 and this
script pins COLUMNS=80. The cfg header timestamp comes from a fixed
clock; the user's saved language and locale are neutralised.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import difflib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent          # config-builder/
TESTDATA = ROOT / "internal" / "parity" / "testdata"
INPUTS = TESTDATA / "inputs"
GOLDEN = TESTDATA / "golden"

# Fixed clock for the cfg header ("// Created: ..."); the Go test uses
# the same instant.
FIXED_NOW = _dt.datetime(2026, 1, 2, 3, 4, 5)

# Isolate from the developer's machine *before* importing the package:
# no saved GUI language, no locale, fixed help width.
_ISOLATED_HOME = Path(tempfile.mkdtemp(prefix="vgm-golden-home-"))
for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG", "VGM_LANG"):
    os.environ.pop(var, None)
os.environ["XDG_CONFIG_HOME"] = str(_ISOLATED_HOME)
os.environ["HOME"] = str(_ISOLATED_HOME)
os.environ["COLUMNS"] = "80"

# format_cvar_tooltip is pure, but lives in the Tk GUI package, whose
# __init__ imports tkinter. Install the test suite's headless tkinter
# stub (tests/conftest.py does it on import) before any package import,
# so this script gives the same result with or without Tk installed.
sys.path.insert(0, str(ROOT / "tests"))
import conftest  # noqa: E402,F401,I001  (side effect: tkinter stub)

from vanguard_config_builder import __version__, cli, i18n  # noqa: E402
from vanguard_config_builder.core import admin_levels, cfg_generator  # noqa: E402
from vanguard_config_builder.core.cfg_generator import generate_cfg  # noqa: E402
from vanguard_config_builder.core.cfg_parser import parse_cfg  # noqa: E402
from vanguard_config_builder.core.cvar_database import (  # noqa: E402
    default_database_path,
    load_cvar_database,
)
from vanguard_config_builder.core.profiles import (  # noqa: E402
    default_profiles_path,
    load_profile_set,
)
from vanguard_config_builder.core.search import search_cvars  # noqa: E402
from vanguard_config_builder.core.validator import validate  # noqa: E402

from vanguard_config_builder.gui.tooltip import format_cvar_tooltip  # noqa: E402

# Header version: the package's own; the Go side embeds config-builder/
# VERSION, and a Go test checks that the two agree.
VERSION = __version__


class _FixedDatetime(_dt.datetime):
    """datetime whose now() is FIXED_NOW (patched into cfg_generator)."""

    @classmethod
    def now(cls, tz=None):  # noqa: D102 — mirrors datetime.now
        return FIXED_NOW


cfg_generator.datetime = _FixedDatetime  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Typed dumps: keep the Python type of every value, so the Go side can
# prove it builds the same objects (int vs float vs str vs bool).
# ---------------------------------------------------------------------------
def tagged(obj: Any) -> Any:
    if obj is None:
        return None
    if isinstance(obj, bool):
        return {"bool": obj}
    if isinstance(obj, int):
        return {"int": str(obj)}
    if isinstance(obj, float):
        return {"float": repr(obj)}
    if isinstance(obj, str):
        return {"str": obj}
    if isinstance(obj, (list, tuple)):
        return [tagged(x) for x in obj]
    if isinstance(obj, dict):
        return {"dict": {str(k): tagged(v) for k, v in obj.items()}}
    raise TypeError(f"cannot tag {type(obj).__name__}")


def tagged_values(values: dict[str, Any]) -> list[Any]:
    """Ordered (name, typed value) pairs — order is part of the output."""
    return [[k, tagged(v)] for k, v in values.items()]


def issues_dump(issues: list[Any]) -> list[list[str]]:
    return [[i.severity, str(i)] for i in issues]


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------
DB = load_cvar_database(default_database_path())
CVARS = DB.as_legacy_dict()
RULES = DB.as_legacy_rules()
NOT_CONF = DB.not_configurable
PS = load_profile_set(default_profiles_path())


def catalogue_case() -> dict[str, Any]:
    """The loaded database and profiles in typed form."""
    profiles = {}
    for stem in [*PS.list_names(), "_base"]:
        r = PS.resolve(stem, valid_cvars=set(CVARS))
        profiles[stem] = {
            "profile_name": r.profile_name,
            "description": r.description,
            "chain": list(r.chain),
            "values": tagged_values(r.values),
        }
    return {
        "cvars": [[name, tagged(meta)] for name, meta in CVARS.items()],
        "rules": tagged(RULES),
        "categories": [[c.id, c.label, c.order] for c in DB.categories],
        "not_configurable": [[k, v] for k, v in NOT_CONF.items()],
        "profiles": profiles,
        "list_names": PS.list_names(),
        "catalogue_de": i18n.load_catalogue("de"),
    }


def with_lang(lang: str):
    @contextlib.contextmanager
    def ctx():
        old = i18n.get_language()
        i18n.set_language(lang)
        try:
            yield
        finally:
            i18n.set_language(old)
    return ctx()


def generate_cases() -> list[dict[str, Any]]:
    out = []
    for stem in [*PS.list_names(), "_base"]:
        r = PS.resolve(stem, valid_cvars=set(CVARS))
        for header in (False, True):
            for only_changed in (False, True):
                out.append({
                    "profile": stem,
                    "with_header": header,
                    "only_changed": only_changed,
                    "output": generate_cfg(
                        r.values, CVARS, VERSION, profile_name=r.profile_name,
                        with_header=header, only_changed=only_changed,
                    ),
                })
    # Every cvar at its default, as the GUI holds them on a fresh start.
    defaults = {name: meta["default"] for name, meta in CVARS.items()}
    for only_changed in (False, True):
        out.append({
            "profile": "@defaults",
            "with_header": True,
            "only_changed": only_changed,
            "output": generate_cfg(defaults, CVARS, VERSION, with_header=True,
                                   only_changed=only_changed),
        })
    return out


def read_input(name: str) -> str:
    # Same as the CLI: errors="replace", universal newlines.
    return (INPUTS / name).read_text(encoding="utf-8", errors="replace")


def parse_cases() -> list[dict[str, Any]]:
    out = []
    for path in sorted(INPUTS.glob("*.cfg")):
        text = read_input(path.name)
        values = parse_cfg(text, CVARS)
        case = {
            "input": path.name,
            "values": tagged_values(values),
            "raw_values": tagged_values(parse_cfg(text)),
            "regenerated": generate_cfg(values, CVARS, VERSION, with_header=False),
            "regenerated_changed": generate_cfg(values, CVARS, VERSION, with_header=False,
                                                only_changed=True),
        }
        for lang in ("en", "de"):
            with with_lang(lang):
                case[f"issues_{lang}"] = issues_dump(validate(values, CVARS, RULES, NOT_CONF))
        out.append(case)
    # Profiles through the validator too (generate --strict input).
    for stem in PS.list_names():
        values = PS.resolve(stem).values
        case = {"input": "@profile:" + stem}
        for lang in ("en", "de"):
            with with_lang(lang):
                case[f"issues_{lang}"] = issues_dump(validate(values, CVARS, RULES, NOT_CONF))
        out.append(case)
    return out


def levels_cases() -> list[dict[str, Any]]:
    out = []
    for path in sorted(INPUTS.glob("*.levels")):
        text = read_input(path.name)
        case: dict[str, Any] = {"input": path.name}
        for lang in ("en", "de"):
            with with_lang(lang):
                levels, issues = admin_levels.check_file(text)
                case[f"issues_{lang}"] = issues_dump(issues)
        case["written"] = admin_levels.write_levels(levels)
        case["levels"] = [
            [lv.level, lv.name, lv.greeting, lv.letters, lv.flags, lv.line,
             sorted(lv.permissions()), admin_levels.letters_of(lv.permissions()),
             admin_levels.canonical_flags(lv.permissions())]
            for lv in levels
        ]
        out.append(case)
    out.append({"input": "@defaults", "written": admin_levels.write_levels(admin_levels.default_levels())})
    return out


SEARCH_QUERIES = [
    "tyranny", "vg_fun_tyranny", "fun slap", "Fun Mode", "Spaßmodus", "spass",
    "SPASS", "password", "Passwort", "warmup", "  ", "", "ß", "maxclients",
    "gravity off", "knife", "Rifle grenades", "Gewehrgranaten", "netcode cup",
    "omnibot", "xyznotfound", "admin", "ÄRZTE", "ﬃ",
]


def search_cases() -> list[dict[str, Any]]:
    catalogue = i18n.load_catalogue("de")
    categories = [(c.id, c.label) for c in DB.categories]
    return [{"query": q, "result": search_cvars(q, CVARS, catalogue, categories)}
            for q in SEARCH_QUERIES]


def tooltip_cases() -> dict[str, dict[str, str]]:
    out = {}
    for lang in ("en", "de"):
        with with_lang(lang):
            out[lang] = {name: format_cvar_tooltip(name, meta) for name, meta in CVARS.items()}
    return out


# CLI invocations; each runs in a fresh working directory holding a copy
# of inputs/, with VGM_LANG set to the case language.
CLI_ARGS: list[list[str]] = [
    ["--help"], ["-h"], ["--version"],
    ["generate", "--help"], ["validate", "--help"], ["list-profiles", "--help"],
    ["list-cvars", "--help"], ["diff", "--help"], ["admin-levels", "--help"],
    ["admin-levels", "generate", "--help"], ["admin-levels", "validate", "--help"],
    ["generate"], ["--lang", "fr"], ["bogus"], ["validate"], ["validate", "a", "b"],
    ["admin-levels"], ["admin-levels", "bogus"], ["list-cvars", "--format", "xml"],
    ["generate", "--profile", "x", "-o"], ["generate", "--no", "--profile", "cup", "-o", "out.cfg"],
    ["generate", "--profile", "cup", "-o", "out.cfg", "--strict=1"],
    ["validate", "--bogus", "inputs/clean.cfg"],
    ["generate", "--profile", "cup", "-o", "out.cfg"],
    ["generate", "--profile", "public", "-o", "out.cfg", "--no-header"],
    ["generate", "--prof=scrim", "-oout.cfg", "--no-s", "--lang", "de"],
    ["generate", "--profile", "nope", "-o", "out.cfg"],
    ["generate", "--profile", "cup", "-o", "nodir/out.cfg"],
    ["generate", "--profile", "cup", "-o", "inputs"],
    ["validate", "inputs/clean.cfg"], ["validate", "./inputs//realistic.cfg"],
    ["validate", "inputs/broken.cfg"], ["validate", "inputs/fun.cfg"],
    ["validate", "inputs/encoding.cfg"],
    ["validate", "--format", "json", "inputs/realistic.cfg"],
    ["validate", "--format", "json", "inputs/broken.cfg"],
    ["validate", "--format=json", "--warnings-as-errors", "inputs/clean.cfg"],
    ["validate", "--warnings-as-errors", "inputs/realistic.cfg"],
    ["validate", "missing.cfg"], ["validate", "inputs"],
    ["list-profiles"], ["list-cvars"], ["list-cvars", "--category", "network"],
    ["list-cvars", "--category", "nope"], ["list-cvars", "--format", "json"],
    ["list-cvars", "--format", "json", "--category", "admin"],
    ["diff", "inputs/clean.cfg", "inputs/other.cfg"],
    ["diff", "inputs/clean.cfg", "inputs/clean.cfg"],
    ["diff", "inputs/clean.cfg", "missing.cfg"],
    ["admin-levels", "generate", "-o", "levels/out.cfg"],
    ["admin-levels", "generate", "-o", "x.DB"],
    ["admin-levels", "generate", "-o", "lv.cfg", "--from", "inputs/good.levels"],
    ["admin-levels", "generate", "-o", "lv.cfg", "--from", "inputs/broken.levels"],
    ["admin-levels", "generate", "-o", "lv.cfg", "--from", "missing.levels"],
    ["admin-levels", "generate", "-o", "lv.cfg", "--from", "inputs/good.levels",
     "--warnings-as-errors"],
    ["admin-levels", "validate", "inputs/good.levels"],
    ["admin-levels", "validate", "inputs/broken.levels"],
    ["admin-levels", "validate", "--format", "json", "inputs/broken.levels"],
    ["admin-levels", "validate", "--warnings-as-errors", "inputs/good.levels"],
    ["admin-levels", "validate", "missing.levels"],
    ["--lang", "de", "validate", "inputs/broken.cfg"],
    ["validate", "--lang", "en", "inputs/broken.cfg"],
    ["validate", "--", "inputs/clean.cfg"],
    ["validate", "-hx"],
]

OUTPUT_FILES = ("out.cfg", "lv.cfg", "levels/out.cfg")


def run_cli(args: list[str], lang: str) -> dict[str, Any]:
    work = Path(tempfile.mkdtemp(prefix="vgm-golden-cli-"))
    shutil.copytree(INPUTS, work / "inputs")
    old_cwd = os.getcwd()
    os.environ["VGM_LANG"] = lang
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        os.chdir(work)
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                rc = cli.main(args)
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
        files = {}
        for name in OUTPUT_FILES:
            p = work / name
            if p.is_file():
                files[name] = p.read_text(encoding="utf-8")
    finally:
        os.chdir(old_cwd)
        os.environ.pop("VGM_LANG", None)
        i18n.set_language("en")
        shutil.rmtree(work, ignore_errors=True)
    return {"args": args, "lang": lang, "rc": rc, "stdout": stdout.getvalue(),
            "stderr": stderr.getvalue(), "files": files}


# The full cvar listing (text and JSON) is English by design and large,
# so it runs only once, in English, to keep the golden file small.


def cli_cases() -> list[dict[str, Any]]:
    out = []
    for args in CLI_ARGS:
        langs = ("en",) if args[:1] == ["list-cvars"] and "--category" not in args else ("en", "de")
        out.extend(run_cli(args, lang) for lang in langs)
    return out


# Python formatting primitives the Go port re-implements (pyfmt).
PYFMT_FLOATS = [0.0, -0.0, 1.0, 5.0, 0.05, 0.1, 1e-05, 0.0001, 1e16, 1e15, 123456789012345.6,
                1.5e300, 2.5, 38.75, 1000.0, 1e6, 1234567.0, 0.3333333333333333,
                float("inf"), float("-inf"), 100.0, 1e-7, 5e-324, 12345.678]
PYFMT_STRINGS = ["plain", "it's", 'say "hi"', "both ' and \"", "back\\slash", "tab\tnl\n",
                 "\x00\x1f\x7f", "café", "​", "\U0001f600", "\x85", "ß"]
PYFMT_NUMBERS = ["7", " 007 ", "+5", "-0", "1_000", "1__0", "_1", "1.5", "abc", "", "٣",
                 "1e3", "1E-2", ".5", "5.", "inf", "-Infinity", "nan", "1_0.2_5", "0x10",
                 "1e999", "  2.5\n", "1.2.3", "e5", "+.5e+3"]
PYFMT_LINES = ["a\nb", "a\r\nb\rc", "a\x0bb\x0cc\x1cd\x1de\x1ef\x85g h i",
               "trail\n", "", "\n\n", "x\r"]
PYFMT_PATHS = ["x.cfg", "./x.cfg", "a//b/", "/abs//p/./q", "//net/share", "///a", "",
               ".", "..", "a/../b", "./", "a/./"]


def pyfmt_case() -> dict[str, Any]:
    def num(s: str) -> Any:
        try:
            i: Any = str(int(s))
        except ValueError:
            i = None
        try:
            f: Any = repr(float(s))
        except ValueError:
            f = None
        return [s, i, f]

    return {
        "float_repr": [[repr(f), f"{f:g}"] for f in PYFMT_FLOATS],
        "float_hex": [f.hex() for f in PYFMT_FLOATS],
        "repr": [[s, repr(s)] for s in PYFMT_STRINGS],
        "casefold": [[s, s.casefold()] for s in [*PYFMT_STRINGS, "ÄÖÜẞﬃΣς"]],
        "numbers": [num(s) for s in PYFMT_NUMBERS],
        "splitlines": [[s, s.splitlines()] for s in PYFMT_LINES],
        "paths": [[p, str(Path(p))] for p in PYFMT_PATHS],
        "decode": [[b.hex(), b.decode("utf-8", errors="replace")] for b in (
            b"ok", b"\xe2\x82A", b"\xff\xfe", b"\xf0\x9f\x98", b"\xed\xa0\x80x", b"\xc0\xaf",
            b"caf\xc3\xa9", b"\xf4\x90\x80\x80",
        )],
    }


def build() -> dict[str, str]:
    """All golden files: name -> content."""
    def dump(obj: Any) -> str:
        return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"

    return {
        "catalogue.json": dump(catalogue_case()),
        "generate.json": dump(generate_cases()),
        "parse.json": dump(parse_cases()),
        "levels.json": dump(levels_cases()),
        "search.json": dump(search_cases()),
        "tooltips.json": dump(tooltip_cases()),
        "cli.json": dump(cli_cases()),
        "pyfmt.json": dump(pyfmt_case()),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if the committed goldens differ from a fresh run")
    args = ap.parse_args()
    files = build()
    stale = []
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = GOLDEN / name
        old = path.read_text(encoding="utf-8") if path.is_file() else None
        if old != content:
            stale.append(name)
            if args.check:
                # Show what moved, so a CI failure explains itself
                # (first 80 diff lines per file are enough to see why).
                diff = difflib.unified_diff(
                    (old or "").splitlines(keepends=True), content.splitlines(keepends=True),
                    f"committed/{name}", f"fresh/{name}",
                )
                sys.stderr.writelines(list(diff)[:80])
            if not args.check:
                path.write_text(content, encoding="utf-8", newline="\n")
    shutil.rmtree(_ISOLATED_HOME, ignore_errors=True)
    if args.check and stale:
        print("golden files out of date (run tools/make_golden.py): " + ", ".join(stale),
              file=sys.stderr)
        return 1
    print(("stale: " + ", ".join(stale)) if stale else "goldens up to date", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
