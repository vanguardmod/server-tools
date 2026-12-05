#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Command-line interface for the VanguardMod config-builder.

The CLI is a thin layer over the same ``core/`` modules the GUI
consumes, so server admins can script profile rendering and config
validation in CI / Ansible / cron without touching the desktop UI.

Subcommands:
  generate       — render a profile to a server.cfg file
  validate       — check an existing server.cfg for problems
  list-profiles  — print the bundled profiles
  list-cvars     — print the known cvar database (filterable / JSON)
  diff           — diff two cfg files cvar-by-cvar
  admin-levels   — generate / validate the admin levels file
                   (vg_adminlevels.cfg, 0.7)

When invoked without a subcommand the GUI launches, preserving the
v0.1.0 double-click behavior. The pyproject.toml ``[project.scripts]``
entry that drives the ``vanguard-config-builder`` console script
switches from ``main:main`` to ``cli:main`` in M9 alongside the
src/-layout repackage; until then the CLI is reachable as
``python cli.py ...``.

Exit codes:
  0  success — possibly with warnings printed
  2  validation errors found (``validate``, or ``generate`` with its
     default ``--strict``); with ``--warnings-as-errors`` warnings
     count too
  3  IO / configuration error (file not found, profile not found, …)

Language (0.7): ``--lang en|de`` (before or after the subcommand) or
the ``VGM_LANG`` environment variable pick the language of all
messages and of ``--help``; otherwise the GUI's saved choice and then
the OS locale decide (``i18n.resolve_language``). Machine-oriented
output stays English on purpose: the ``[error]``/``[warning]`` tags (so
``grep`` in CI logs works everywhere), ``list-cvars --format json``
(documentation generators and scripts read the English catalogue), and
the generated server.cfg including its comments (cfg files are shared
between communities and with other tools). argparse's own built-in
phrases ("usage:", "options") come from the stdlib and stay English.

Severities (see ``core.issues``): errors mean the config is broken
(bad type/range/option, ordering rules); warnings mean it works but is
probably unintended (unknown cvar, unmet ``requires``, deprecated cvar,
conflict rules). Only errors fail a run by default so CI pipelines
don't break on hints; ``--warnings-as-errors`` restores the pre-0.4
"every issue fails" behaviour.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import __version__, i18n
from .core.admin_levels import check_file, default_levels, write_levels
from .core.cfg_generator import generate_cfg
from .core.cfg_parser import parse_cfg
from .core.cvar_database import (
    CvarDatabase,
    CvarDatabaseError,
    default_database_path,
    load_cvar_database,
)
from .core.issues import (
    errors_only,
    is_failure,
    severity_of,
    sort_by_severity,
    summarize,
    warnings_only,
)
from .core.profiles import (
    ProfileError,
    ProfileSet,
    default_profiles_path,
    load_profile_set,
)
from .core.validator import validate
from .i18n import SUPPORTED_LANGUAGES, _

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
EXIT_SUCCESS = 0
EXIT_VALIDATION = 2
EXIT_IO = 3


# ---------------------------------------------------------------------------
# Subcommand handlers — each returns the exit code
# ---------------------------------------------------------------------------
def cmd_generate(
    args: argparse.Namespace,
    legacy_cvars: dict[str, dict[str, Any]],
    ps: ProfileSet,
    version: str,
    rules: list[dict[str, Any]] | None = None,
    not_configurable: dict[str, str] | None = None,
) -> int:
    """Render a profile to a server.cfg file."""
    try:
        resolved = ps.resolve(args.profile, valid_cvars=set(legacy_cvars))
    except ProfileError as exc:
        print(_("error: {message}").format(message=exc), file=sys.stderr)
        return EXIT_IO

    if args.strict:
        issues = validate(resolved.values, legacy_cvars, rules, not_configurable)
        if is_failure(issues, args.warnings_as_errors):
            print(_("error: profile {profile} has validation issues ({summary}):").format(
                profile=repr(args.profile), summary=summarize(issues),
            ), file=sys.stderr)
            _print_issues(issues, sys.stderr)
            print(_("hint: re-run with --no-strict to write anyway"),
                  file=sys.stderr)
            return EXIT_VALIDATION
        if issues:
            # Warnings only (and not --warnings-as-errors): write the
            # file, but don't hide the hints — they go to stderr so a
            # ``-o /dev/stdout``-style pipeline stays clean.
            print(_("warning: profile {profile}: {summary}:").format(
                profile=repr(args.profile), summary=summarize(issues),
            ), file=sys.stderr)
            _print_issues(issues, sys.stderr)

    cfg_text = generate_cfg(
        resolved.values,
        legacy_cvars,
        version,
        profile_name=resolved.profile_name,
        with_header=not args.no_header,
    )

    try:
        args.output.write_text(cfg_text, encoding="utf-8")
    except OSError as exc:
        print(_("error: cannot write to {path}: {message}").format(
            path=args.output, message=exc,
        ), file=sys.stderr)
        return EXIT_IO

    print(_("wrote {path} ({lines} lines)").format(
        path=args.output, lines=len(cfg_text.splitlines()),
    ), file=sys.stderr)
    return EXIT_SUCCESS


def _print_issues(issues: list[str], stream: Any) -> None:
    """Print *issues* as ``  - [severity] message`` lines, errors first.

    The bracketed severity keeps the line greppable (``grep '\\[error\\]'``)
    and readable without colour, which a CI log may not have.
    """
    for issue in sort_by_severity(issues):
        print(f"  - [{severity_of(issue)}] {issue}", file=stream)


def cmd_validate(
    args: argparse.Namespace,
    legacy_cvars: dict[str, dict[str, Any]],
    rules: list[dict[str, Any]] | None = None,
    not_configurable: dict[str, str] | None = None,
) -> int:
    """Check a cfg file against the cvar schema and cross-cvar rules."""
    try:
        text = args.file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(_("error: cannot read {path}: {message}").format(
            path=args.file, message=exc,
        ), file=sys.stderr)
        return EXIT_IO

    values = parse_cfg(text, legacy_cvars)
    issues = validate(values, legacy_cvars, rules, not_configurable)
    failed = is_failure(issues, args.warnings_as_errors)

    if args.format == "json":
        json.dump(
            {
                "file": str(args.file),
                # ``valid`` mirrors the exit code: false exactly when
                # the run fails (errors, or any issue with
                # --warnings-as-errors). Scripts that only look at this
                # flag get the same answer as ``$?``.
                "valid": not failed,
                "warnings_as_errors": args.warnings_as_errors,
                "error_count": len(errors_only(issues)),
                "warning_count": len(warnings_only(issues)),
                # Since 0.4: objects with severity instead of bare
                # strings, config order preserved.
                "issues": [
                    {"severity": severity_of(i), "message": str(i)}
                    for i in issues
                ],
                "cvar_count": len(values),
            },
            sys.stdout,
            indent=2,
        )
        sys.stdout.write("\n")
    else:
        if failed:
            print(_("{path}: FAILED ({summary}):").format(path=args.file, summary=summarize(issues)))
            _print_issues(issues, sys.stdout)
        elif issues:
            # Warnings only: still "OK" (exit 0), but list them so the
            # admin sees the hints.
            print(_("{path}: OK with warnings ({count} cvars, {summary}):").format(
                path=args.file, count=len(values), summary=summarize(issues),
            ))
            _print_issues(issues, sys.stdout)
        else:
            print(_("{path}: OK ({count} cvars)").format(path=args.file, count=len(values)))

    return EXIT_VALIDATION if failed else EXIT_SUCCESS


def cmd_list_profiles(ps: ProfileSet) -> int:
    """Print the bundled, user-visible profiles."""
    for stem in ps.list_names():
        try:
            resolved = ps.resolve(stem)
        except ProfileError as exc:
            print(_("error: {message}").format(message=exc), file=sys.stderr)
            return EXIT_IO
        chain = " <- ".join(resolved.chain)
        # Name and description are translated for display; the stem
        # (what --profile takes) and the chain are file names.
        print(f"{stem:10s}  {_(resolved.profile_name)}")
        if resolved.description:
            print(f"            {_(resolved.description)}")
        print("            " + _("(chain: {chain}, {count} cvars)").format(
            chain=chain, count=len(resolved.values),
        ))
    return EXIT_SUCCESS


def cmd_list_cvars(args: argparse.Namespace, db: CvarDatabase) -> int:
    """Print the known cvar database, optionally filtered by category."""
    rows = [
        (name, cvar)
        for name, cvar in db.cvars.items()
        if not args.category or cvar.category == args.category
    ]

    if args.format == "json":
        out = [
            {
                "name": name,
                "type": cvar.type,
                "default": cvar.default,
                "category": cvar.category,
                "description": cvar.description,
                "archive": cvar.archive,
                "secret": cvar.secret,
                # Phase 3: version / lifecycle / prerequisite metadata
                # so scripts can e.g. list everything newer than a
                # deployed mod release.
                "since_version": cvar.since_version,
                "deprecated": cvar.deprecated,
                # 0.8: availability in VanguardMod release builds
                # ({"status", "missing_on", "reason"} or None).
                "release": cvar.release.model_dump() if cvar.release else None,
                "requires": [
                    {"cvar": r.cvar, "value": r.value} for r in cvar.requires
                ],
                # 0.6: labelled bits of a bitmask cvar (None otherwise),
                # so scripts and the docs generator can explain values.
                "flags": (
                    [{"value": f.value, "label": f.label} for f in cvar.flags]
                    if cvar.type == "bitmask" else None
                ),
            }
            for name, cvar in rows
        ]
        json.dump(out, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        if not rows:
            print(_("(no cvars matched category {category})").format(
                category=repr(args.category),
            ), file=sys.stderr)
            return EXIT_SUCCESS
        for name, cvar in rows:
            # Optional trailing markers; appended after the fixed
            # columns so existing column-based parsers keep working.
            markers = ""
            if cvar.since_version:
                markers += f"  since={cvar.since_version}"
            if cvar.deprecated:
                markers += " [DEPRECATED]"
            if cvar.release:
                # 0.8: machine-friendly tag like [DEPRECATED]; the
                # human sentence is in the GUI and the tooltip.
                tag = cvar.release.status.upper()
                if cvar.release.missing_on:
                    tag += ":" + ",".join(cvar.release.missing_on)
                markers += f" [RELEASE:{tag}]"
            secret_marker = " [SECRET]" if cvar.secret else ""
            print(
                f"{name:30s}  {cvar.type:8s}  {cvar.category:10s}  "
                f"default={cvar.default!r}{secret_marker}{markers}"
            )
    return EXIT_SUCCESS


def cmd_diff(
    args: argparse.Namespace,
    legacy_cvars: dict[str, dict[str, Any]],
) -> int:
    """Diff two cfg files cvar-by-cvar."""
    try:
        a_values = parse_cfg(
            args.a.read_text(encoding="utf-8", errors="replace"),
            legacy_cvars,
        )
        b_values = parse_cfg(
            args.b.read_text(encoding="utf-8", errors="replace"),
            legacy_cvars,
        )
    except OSError as exc:
        print(_("error: {message}").format(message=exc), file=sys.stderr)
        return EXIT_IO

    keys = sorted(set(a_values) | set(b_values))
    diffs: list[str] = []
    for key in keys:
        if key not in a_values:
            diffs.append(f"+ {key} = {b_values[key]!r}")
        elif key not in b_values:
            diffs.append(f"- {key} = {a_values[key]!r}")
        elif a_values[key] != b_values[key]:
            diffs.append(
                f"~ {key}: {a_values[key]!r} -> {b_values[key]!r}"
            )

    if not diffs:
        print(_("(no differences)"))
    else:
        print(_("# {a} vs {b} ({count} change(s))").format(a=args.a, b=args.b, count=len(diffs)))
        for line in diffs:
            print(line)
    return EXIT_SUCCESS


def cmd_admin_levels(args: argparse.Namespace) -> int:
    """``admin-levels generate|validate`` (0.7).

    ``generate`` writes the mod's six default levels, or with ``--from``
    a checked and re-formatted copy of an existing levels file.
    ``validate`` checks a levels file like ``validate`` checks a cfg:
    exit 2 on errors (or on warnings with ``--warnings-as-errors``).
    The admin database (vg_admin.db) is never written: the server owns
    it, so an output name ending in ``.db`` is refused.
    """
    if args.action == "generate":
        if args.output.suffix.lower() == ".db":
            print(_("error: {path} looks like the admin database; it is written by the "
                    "server only").format(path=args.output), file=sys.stderr)
            return EXIT_IO
        if args.source is not None:
            try:
                text = args.source.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                print(_("error: cannot read {path}: {message}").format(
                    path=args.source, message=exc), file=sys.stderr)
                return EXIT_IO
            levels, issues = check_file(text)
            if is_failure(issues, args.warnings_as_errors):
                print(_("error: {path} has validation issues ({summary}):").format(
                    path=args.source, summary=summarize(issues)), file=sys.stderr)
                _print_issues(issues, sys.stderr)
                return EXIT_VALIDATION
            if issues:
                _print_issues(issues, sys.stderr)
        else:
            levels = default_levels()
        out_text = write_levels(levels)
        try:
            if args.output.parent != Path():
                args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(out_text, encoding="utf-8")
        except OSError as exc:
            print(_("error: cannot write to {path}: {message}").format(
                path=args.output, message=exc), file=sys.stderr)
            return EXIT_IO
        print(_("wrote {path} ({count} levels)").format(
            path=args.output, count=len(levels)), file=sys.stderr)
        return EXIT_SUCCESS

    # validate
    try:
        text = args.file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(_("error: cannot read {path}: {message}").format(
            path=args.file, message=exc), file=sys.stderr)
        return EXIT_IO
    levels, issues = check_file(text)
    failed = is_failure(issues, args.warnings_as_errors)
    if args.format == "json":
        # Same shape as ``validate --format json``, with level_count
        # instead of cvar_count; English like every JSON output.
        json.dump(
            {
                "file": str(args.file),
                "valid": not failed,
                "warnings_as_errors": args.warnings_as_errors,
                "error_count": len(errors_only(issues)),
                "warning_count": len(warnings_only(issues)),
                "issues": [{"severity": severity_of(i), "message": str(i)} for i in issues],
                "level_count": len(levels),
            },
            sys.stdout,
            indent=2,
        )
        sys.stdout.write("\n")
    elif failed:
        print(_("{path}: FAILED ({summary}):").format(path=args.file, summary=summarize(issues)))
        _print_issues(issues, sys.stdout)
    elif issues:
        print(_("{path}: OK with warnings ({count} levels, {summary}):").format(
            path=args.file, count=len(levels), summary=summarize(issues)))
        _print_issues(issues, sys.stdout)
    else:
        print(_("{path}: OK ({count} levels)").format(path=args.file, count=len(levels)))
    return EXIT_VALIDATION if failed else EXIT_SUCCESS


# ---------------------------------------------------------------------------
# Argparse setup
# ---------------------------------------------------------------------------
def _lang_parent() -> argparse.ArgumentParser:
    """Parent parser that only defines ``--lang``.

    Added to the top-level parser *and* every subparser, so ``--lang de``
    works before and after the subcommand. ``default=SUPPRESS`` keeps a
    subparser from overwriting a value given at the top level with its
    own default (a known argparse quirk with shared options).
    """
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument(
        "--lang",
        choices=SUPPORTED_LANGUAGES,
        default=argparse.SUPPRESS,
        help=_("Language of messages and help: en or de (default: VGM_LANG, "
               "the saved GUI choice, then the OS locale)"),
    )
    return parent


def _pre_parse_lang(argv: Sequence[str] | None) -> str | None:
    """Find ``--lang`` before the real parser is built.

    The help texts of the real parser are translated when it is built,
    so the language must be known first. ``parse_known_args`` ignores
    everything else; an invalid value is left for the real parser to
    reject with a proper error message.
    """
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang")
    known, _rest = pre.parse_known_args(argv)
    return known.lang if known.lang in SUPPORTED_LANGUAGES else None


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argparse parser with all subcommands.

    Every help/description text goes through ``_()``; call
    ``i18n.set_language`` first (``main`` does) to get them in German.
    """
    lang = _lang_parent()
    parser = argparse.ArgumentParser(
        prog="vanguard-config-builder",
        description=_(
            "Generate and validate VanguardMod server.cfg files. "
            "Run without a subcommand to launch the GUI."
        ),
        parents=[lang],
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    # ---- generate -------------------------------------------------------
    g = sub.add_parser(
        "generate",
        parents=[lang],
        help=_("Render a profile to a server.cfg file"),
        description=_(
            "Resolve PROFILE through its inheritance chain, validate "
            "against the cvar schema (unless --no-strict), and write "
            "the result to OUTPUT."
        ),
    )
    g.add_argument("--profile", required=True, metavar="NAME",
                   help=_("Profile filename stem (e.g. cup, public, scrim)"))
    g.add_argument("-o", "--output", required=True, type=Path,
                   metavar="PATH",
                   help=_("Where to write the rendered server.cfg"))
    g.add_argument("--no-header", action="store_true",
                   help=_("Skip the metadata header block"))
    g.add_argument(
        "--strict",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=_("Validate before writing and fail with exit 2 on errors "
               "(default: enabled; pass --no-strict to write anyway). "
               "Warnings are printed but don't block the write unless "
               "--warnings-as-errors is given"),
    )
    # Named --warnings-as-errors (compiler convention) rather than
    # a second meaning of --strict: generate already uses --strict for
    # "validate before writing", and the flag must read the same on
    # both subcommands.
    g.add_argument(
        "--warnings-as-errors",
        action="store_true",
        help=_("With --strict: treat warnings like errors (exit 2, "
               "nothing written)"),
    )

    # ---- validate -------------------------------------------------------
    v = sub.add_parser(
        "validate",
        parents=[lang],
        help=_("Validate an existing server.cfg file"),
        description=_(
            "Parse FILE, check every cvar against the schema (type, "
            "range, enum membership) and the cross-cvar sanity rules, "
            "and report issues as errors or warnings. Exits 2 when "
            "errors are found; warnings are printed but exit 0 unless "
            "--warnings-as-errors is given."
        ),
    )
    v.add_argument("file", type=Path, metavar="FILE",
                   help=_("Path to a server.cfg file"))
    v.add_argument("--format", choices=["text", "json"], default="text",
                   help=_("Output format (default: text)"))
    v.add_argument("--warnings-as-errors", action="store_true",
                   help=_("Exit 2 on warnings too, not only on errors"))

    # ---- list-profiles --------------------------------------------------
    sub.add_parser(
        "list-profiles",
        parents=[lang],
        help=_("List bundled profiles"),
        description=_("Print the user-visible profiles bundled with the tool."),
    )

    # ---- list-cvars -----------------------------------------------------
    lc = sub.add_parser(
        "list-cvars",
        parents=[lang],
        help=_("List known cvars"),
        description=_("Print every cvar known to the tool, with optional "
                      "filtering by category."),
    )
    lc.add_argument("--category", metavar="ID",
                    help=_("Restrict to one category (e.g. network)"))
    lc.add_argument("--format", choices=["text", "json"], default="text",
                    help=_("Output format (default: text)"))

    # ---- diff -----------------------------------------------------------
    d = sub.add_parser(
        "diff",
        parents=[lang],
        help=_("Diff two cfg files cvar-by-cvar"),
        description=_("Parse two server.cfg files and report cvar-level "
                      "additions, removals, and value changes."),
    )
    d.add_argument("a", type=Path, metavar="A",
                   help=_("First cfg file"))
    d.add_argument("b", type=Path, metavar="B",
                   help=_("Second cfg file"))

    # ---- admin-levels (0.7) --------------------------------------------
    al = sub.add_parser(
        "admin-levels",
        parents=[lang],
        help=_("Generate or validate the admin levels file (vg_adminlevels.cfg)"),
        description=_(
            "Work with the levels file of the VanguardMod admin system. The admin "
            "database (vg_admin.db) is written by the server and never by this tool."
        ),
    )
    al_sub = al.add_subparsers(dest="action", metavar="ACTION", required=True)
    alg = al_sub.add_parser(
        "generate",
        parents=[lang],
        help=_("Write the default levels, or a checked copy of a levels file"),
        description=_(
            "Write the six default levels of the mod to OUTPUT, or with --from "
            "read, check and rewrite an existing levels file."
        ),
    )
    alg.add_argument("-o", "--output", required=True, type=Path, metavar="PATH",
                     help=_("Where to write the levels file"))
    alg.add_argument("--from", dest="source", type=Path, metavar="FILE",
                     help=_("Levels file to check and rewrite instead of the defaults"))
    alg.add_argument("--warnings-as-errors", action="store_true",
                     help=_("Exit 2 on warnings too, not only on errors"))
    alv = al_sub.add_parser(
        "validate",
        parents=[lang],
        help=_("Validate a levels file"),
        description=_(
            "Check FILE like the server reads it: sections, level numbers, "
            "unknown permissions, lengths. Exits 2 when errors are found."
        ),
    )
    alv.add_argument("file", type=Path, metavar="FILE",
                     help=_("Path to a levels file"))
    alv.add_argument("--format", choices=["text", "json"], default="text",
                     help=_("Output format (default: text)"))
    alv.add_argument("--warnings-as-errors", action="store_true",
                     help=_("Exit 2 on warnings too, not only on errors"))

    return parser


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Pass *argv* in tests; falls back to sys.argv."""
    # Language first (--lang > VGM_LANG > saved GUI choice > OS locale),
    # so the parser's help texts and every message come out in it.
    cli_lang = _pre_parse_lang(argv)
    i18n.set_language(i18n.resolve_language(cli_lang))
    parser = build_parser()
    args = parser.parse_args(argv)

    # No subcommand → launch the GUI. Lazy import so headless commands
    # don't pay the tkinter import cost up front.
    if args.command is None:
        from .gui.main_window import run_gui  # noqa: PLC0415 — intentional lazy
        return run_gui(cli_lang)

    # The levels file needs neither the cvar database nor the profiles.
    if args.command == "admin-levels":
        return cmd_admin_levels(args)

    # Headless commands share a single load of the database + profile set.
    try:
        db = load_cvar_database(default_database_path())
    except CvarDatabaseError as exc:
        print(_("error: {message}").format(message=exc), file=sys.stderr)
        return EXIT_IO

    legacy_cvars = db.as_legacy_dict()
    # Cross-cvar rules from the same database load, so generate and
    # validate check exactly what the loaded cvars.yaml declares.
    rules = db.as_legacy_rules()
    # Cvars that exist but cannot be set from a cfg (0.6): handed to
    # the validator from the same load so its "has no effect" warnings
    # match this cvars.yaml.
    not_configurable = db.not_configurable

    try:
        ps = load_profile_set(default_profiles_path())
    except ProfileError as exc:
        print(_("error: {message}").format(message=exc), file=sys.stderr)
        return EXIT_IO

    version = __version__

    if args.command == "generate":
        return cmd_generate(args, legacy_cvars, ps, version, rules, not_configurable)
    if args.command == "validate":
        return cmd_validate(args, legacy_cvars, rules, not_configurable)
    if args.command == "list-profiles":
        return cmd_list_profiles(ps)
    if args.command == "list-cvars":
        return cmd_list_cvars(args, db)
    if args.command == "diff":
        return cmd_diff(args, legacy_cvars)

    # Unreachable — argparse rejects unknown subcommands before this.
    parser.print_help()
    return EXIT_SUCCESS


if __name__ == "__main__":
    raise SystemExit(main())
