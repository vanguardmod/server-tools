# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke <info@wahke.lu> (https://wahke.lu)
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Validate a values dict against the cvar schema.

Extracted from `main.py` during Phase 2 (M3). Since Phase 3 every
cross-cvar check is data-driven: per-cvar ``requires`` and the
top-level ``rules:`` list in ``cvars.yaml``, evaluated by
``core.rules``. This module only does the per-cvar type/range checks
and then delegates. (Severity levels are still a TODO.)

The validator returns a list of human-readable issue strings. Callers
decide how to surface them (the GUI renders them in the validation
panel; the CLI's ``validate`` subcommand prints them and exits non-zero
when the list is non-empty).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from .rules import check_deprecated, check_requirements, check_rules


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
) -> list[str]:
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

    Returns:
        Empty list when *values* is fully valid. Otherwise one short
        string per problem, suitable for direct rendering in a status
        panel or CLI output.
    """
    issues: list[str] = []

    for cvar, value in values.items():
        meta = cvars.get(cvar)
        if not meta:
            issues.append(f"unknown cvar: {cvar}")
            continue

        if meta["type"] == "int":
            try:
                ivalue = int(value)
            except (TypeError, ValueError):
                issues.append(f"{cvar}: value '{value}' is not an integer")
                continue
            rng = meta["range"]
            if rng and not (rng[0] <= ivalue <= rng[1]):
                issues.append(
                    f"{cvar}: value {ivalue} out of range "
                    f"[{rng[0]}..{rng[1]}]"
                )

        elif meta["type"] == "float":
            try:
                fvalue = float(value)
            except (TypeError, ValueError):
                issues.append(f"{cvar}: value '{value}' is not a number")
                continue
            rng = meta["range"]
            if rng and not (rng[0] <= fvalue <= rng[1]):
                issues.append(
                    f"{cvar}: value {fvalue:g} out of range "
                    f"[{rng[0]:g}..{rng[1]:g}]"
                )

        elif meta["type"] == "bool":
            if value not in (0, 1, "0", "1"):
                issues.append(f"{cvar}: bool must be 0 or 1, got '{value}'")

        elif meta["type"] == "enum":
            options = meta["range"] or []
            if value not in options:
                issues.append(
                    f"{cvar}: value '{value}' not in {options}"
                )

    # ---- Cross-cvar checks -------------------------------------------------
    # Per-cvar ``requires`` declarations from cvars.yaml (Phase 3). This
    # replaced the hard-coded v0.1.0 warmup check; g_warmup now declares
    # ``requires: [{cvar: g_doWarmup, value: 1}]`` with the old message.
    issues.extend(check_requirements(values, cvars))

    # Phase 3: cvars marked ``deprecated: true`` that the config uses.
    issues.extend(check_deprecated(values, cvars))

    # Top-level ``rules:`` (conflict / increasing). The v0.1.0
    # "sv_fps>=40 without g_antilag" check lives there now as rule
    # ``high-fps-without-antilag``, message unchanged.
    if rules is None:
        rules = list(_bundled_rules())
    issues.extend(check_rules(values, cvars, rules))

    return issues
