# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Validate a values dict against the cvar schema.

Extracted from `main.py` during Phase 2 (M3). Since Phase 3 every
cross-cvar check is data-driven: per-cvar ``requires`` and the
top-level ``rules:`` list in ``cvars.yaml``, evaluated by
``core.rules``. This module only does the per-cvar type/range checks
and then delegates.

The validator returns a list of ``Issue`` objects — human-readable
strings that also carry a ``severity`` (``core.issues``):

* errors — wrong type, unparseable value, out of range, not an enum
  option, and rules declared/defaulting to ``severity: error``;
* warnings — unknown cvars, unmet ``requires``, deprecated cvars in
  use, and ``conflict`` rules (unless declared ``error``).

Callers decide how to surface them: the GUI colours errors red and
warnings orange; the CLI's ``validate`` / ``generate`` fail (exit 2)
only on errors unless ``--warnings-as-errors`` is given.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

# ``_()`` translates every message into the active UI language (English
# unless the GUI/CLI switched it, see ``i18n``). Each message is one
# template with named placeholders, translated *before* ``format`` so
# German word order can move the values around.
from ..i18n import _
from .issues import SEVERITY_ERROR, SEVERITY_WARNING, Issue
from .rules import (
    check_custom_config,
    check_deprecated,
    check_release,
    check_requirements,
    check_rules,
)

# ETLegacy percentage limits: "25%" (round up) or "25%-" (round down),
# see ``allow_percent`` in core/cvar_database.py.
_PERCENT_RE = re.compile(r"^\s*(\d+)\s*%-?\s*$")


@lru_cache(maxsize=1)
def _bundled_not_configurable() -> dict[str, str]:
    """``not_configurable`` of the bundled cvars.yaml, loaded once.

    Same reasoning as ``_bundled_rules``: keeps the two/three-argument
    ``validate`` call forms working without every caller loading the
    database. Callers must not mutate the returned dict.
    """
    from .cvar_database import default_database_path, load_cvar_database
    return load_cvar_database(default_database_path()).not_configurable


@lru_cache(maxsize=1)
def _bundled_rules() -> tuple[dict[str, Any], ...]:
    """The ``rules:`` list of the bundled cvars.yaml, loaded once.

    Lets ``validate(values, cvars)`` keep its v0.2.0 two-argument call
    signature (and behaviour: the fps/antilag rule used to be built in)
    without every caller having to load the database itself. A tuple
    so the cached object can't be mutated by a caller.
    """
    # Imported lazily: the database module pulls in pydantic and YAML
    # parsing, which plain validate() callers with explicit rules
    # never need.
    from .cvar_database import default_database_path, load_cvar_database
    db = load_cvar_database(default_database_path())
    return tuple(db.as_legacy_rules())


def validate(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
    rules: list[dict[str, Any]] | None = None,
    not_configurable: dict[str, str] | None = None,
) -> list[Issue]:
    """Return a list of human-readable validation issues.

    Args:
        values: Mapping of cvar name to current value (the GUI's live
            state, or a parsed cfg).
        cvars: Cvar metadata table — used for type checks, range
            checks, enum membership, detecting unknown cvars and the
            per-cvar ``requires`` declarations.
        rules: Top-level cross-cvar rules as plain dicts
            (``CvarDatabase.as_legacy_rules()``). ``None`` (default)
            means "the rules of the bundled cvars.yaml"; pass ``[]`` to
            run without any top-level rules.
        not_configurable: Name -> reason for cvars that cannot be set
            from a cfg (``CvarDatabase.not_configurable``). ``None``
            (default) means "the bundled list"; pass ``{}`` to treat
            them as plain unknown cvars.

    Returns:
        Empty list when *values* is fully valid. Otherwise one
        ``Issue`` per problem — a plain-text message (it *is* a
        ``str``) suitable for direct rendering in a status panel or CLI
        output, plus ``.severity``. Order: per-cvar checks in config
        order, then requires, deprecated, rules.
    """
    issues: list[Issue] = []

    # Shorthand: every per-cvar type/range problem below is an error —
    # the engine would reject, clamp or misread the value, so the
    # config does not do what it says.
    def error(message: str) -> None:
        issues.append(Issue(message, SEVERITY_ERROR))

    if not_configurable is None:
        not_configurable = _bundled_not_configurable()
    # Lower-case index: cvar names are case-insensitive in the engine,
    # and the parser only canonicalises names that are in ``cvars``.
    not_configurable_lc = {k.lower(): v for k, v in not_configurable.items()}

    for cvar, value in values.items():
        meta = cvars.get(cvar)
        if not meta and cvar.lower() in not_configurable_lc:
            # Known to exist, but setting it does nothing (read-only,
            # command-line only, cheat-protected, per-server secret).
            # A warning, not an error: the server still starts, the
            # line is just dead weight the admin should remove.
            issues.append(Issue(
                _("{cvar} cannot be set from a cfg: {reason}").format(
                    cvar=cvar,
                    # The reason comes from cvars.yaml; translated on
                    # its own so the 79 shared reasons need one entry.
                    reason=_(not_configurable_lc[cvar.lower()]),
                ),
                SEVERITY_WARNING,
            ))
            continue
        if not meta:
            # Warning, not error: real-world cfgs legitimately set
            # engine/other-mod cvars this database doesn't describe,
            # and the generator preserves them verbatim. A typo'd name
            # is still surfaced, just without failing CI.
            issues.append(Issue(_("unknown cvar: {cvar}").format(cvar=cvar), SEVERITY_WARNING))
            continue

        if meta["type"] == "int":
            if meta.get("allow_percent") and isinstance(value, str):
                match = _PERCENT_RE.match(value)
                if match:
                    # A percentage of the team; anything above 100 %
                    # is meaningless (the limit can never be reached).
                    pct = int(match.group(1))
                    if pct > 100:
                        error(_("{cvar}: percentage {pct}% is above 100%").format(cvar=cvar, pct=pct))
                    continue
            try:
                ivalue = int(value)
            except (TypeError, ValueError):
                # Two complete sentences instead of an appended hint
                # fragment: a fragment does not translate cleanly.
                if meta.get("allow_percent"):
                    template = _("{cvar}: value '{value}' is not an integer or a percentage like 25%")
                else:
                    template = _("{cvar}: value '{value}' is not an integer")
                error(template.format(cvar=cvar, value=value))
                continue
            rng = meta["range"]
            # 0.8: ``allow_zero`` cvars (vg_fun_gravity) take 0 = off
            # next to their range; 1..99 is a gap the mod clamps away.
            if meta.get("allow_zero") and ivalue == 0:
                continue
            if rng and not (rng[0] <= ivalue <= rng[1]):
                if meta.get("allow_zero"):
                    # Separate full sentence: the plain range message
                    # would wrongly suggest that 0 is refused.
                    error(_("{cvar}: value {value} is neither 0 (off) nor in [{low}..{high}]").format(
                        cvar=cvar, value=ivalue, low=rng[0], high=rng[1],
                    ))
                else:
                    error(_("{cvar}: value {value} out of range [{low}..{high}]").format(
                        cvar=cvar, value=ivalue, low=rng[0], high=rng[1],
                    ))

        elif meta["type"] == "float":
            try:
                fvalue = float(value)
            except (TypeError, ValueError):
                error(_("{cvar}: value '{value}' is not a number").format(cvar=cvar, value=value))
                continue
            rng = meta["range"]
            if rng and not (rng[0] <= fvalue <= rng[1]):
                # :g formatting is applied to the values, not inside the
                # template, so the translated template stays plain.
                error(_("{cvar}: value {value} out of range [{low}..{high}]").format(
                    cvar=cvar, value=f"{fvalue:g}", low=f"{rng[0]:g}", high=f"{rng[1]:g}",
                ))

        elif meta["type"] == "bool":
            if value not in (0, 1, "0", "1"):
                error(_("{cvar}: bool must be 0 or 1, got '{value}'").format(cvar=cvar, value=value))

        elif meta["type"] == "bitmask":
            try:
                ivalue = int(value)
            except (TypeError, ValueError):
                error(_("{cvar}: value '{value}' is not an integer bitmask").format(cvar=cvar, value=value))
                continue
            mask = 0
            for flag in meta.get("flags") or []:
                mask |= flag["value"]
            # Imported lazily for the same reason as the database
            # loaders above (pydantic is not needed for this check).
            from .cvar_database import bitmask_problem
            problem = bitmask_problem(ivalue, mask)
            if problem:
                error(f"{cvar}: {problem}")

        elif meta["type"] == "string" and meta.get("format"):
            # 0.7: value formats of the admin cvars. The mod does not
            # refuse a bad value, it silently falls back (default file
            # name / admin log off / warnings never expire), so the
            # builder has to say it. Lazy import like bitmask_problem.
            from .admin_levels import (
                db_file_name,
                duration_seconds,
                history_duration_ok,
                safe_file_name,
            )
            fmt = meta["format"]
            text = str(value)
            if fmt == "duration":
                if duration_seconds(text) is None:
                    error(_("{cvar}: '{value}' is not a duration like 30m, 1h30m, 1d or perm").format(
                        cvar=cvar, value=text,
                    ))
            elif fmt == "duration_or_off":
                # 0.8 (vg_admin_historyexpire): the duration syntax plus
                # "off". Its own message, so the admin learns that "off"
                # is a legal spelling here (and only here).
                if not history_duration_ok(text):
                    error(_("{cvar}: '{value}' is not a duration like 30m, 12h, 90d, perm or off").format(
                        cvar=cvar, value=text,
                    ))
            elif fmt == "db_file_or_empty":
                # vg_progressdb (mod v0.15.0). Empty is legal (= no DB,
                # the mod then forces XP save / prestige / rating off and
                # says so in its log); anything else must pass the mod's
                # own name check, otherwise the same thing happens
                # silently from the admin's point of view.
                if text != "" and not db_file_name(text):
                    error(_("{cvar}: '{value}' is not a database file name the server accepts "
                            "(4-63 characters A-Z a-z 0-9 _ . -, no '/', no leading '.', "
                            "no '..', must end in .db)").format(cvar=cvar, value=text))
            elif fmt == "mod_file_or_empty" and text == "":
                pass  # empty = feature off (vg_adminlog)
            elif not safe_file_name(text):
                error(_("{cvar}: '{value}' is not a file name the server accepts "
                        "(1-63 characters A-Z a-z 0-9 _ . / -, relative, no '..', "
                        "no .pk3/.so/.dll/.dylib/.exe)").format(cvar=cvar, value=text))

        elif meta["type"] == "enum":
            options = meta["range"] or []
            if value not in options:
                error(_("{cvar}: value '{value}' not in {options}").format(
                    cvar=cvar, value=value, options=options,
                ))

    # ---- Cross-cvar checks -------------------------------------------------
    # Per-cvar ``requires`` declarations from cvars.yaml (Phase 3). This
    # replaced the hard-coded v0.1.0 warmup check; g_warmup now declares
    # ``requires: [{cvar: g_doWarmup, value: 1}]`` with the old message.
    issues.extend(check_requirements(values, cvars))

    # Phase 3: cvars marked ``deprecated: true`` that the config uses.
    issues.extend(check_deprecated(values, cvars))

    # 0.8: cvars VanguardMod release builds lack or ignore, when set.
    issues.extend(check_release(values, cvars))

    # 0.10.1: configs/defaultpublic.config (g_customConfig) silently
    # overriding values of this cfg at every map start.
    issues.extend(check_custom_config(values, cvars))

    # Top-level ``rules:`` (conflict / increasing). The v0.1.0
    # "sv_fps>=40 without g_antilag" check lives there now as rule
    # ``high-fps-without-antilag``, message unchanged.
    if rules is None:
        rules = list(_bundled_rules())
    issues.extend(check_rules(values, cvars, rules))

    return issues
