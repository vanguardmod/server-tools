# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Cross-cvar rules driven by ``data/cvars.yaml`` (Phase 3).

This module evaluates the per-cvar ``requires`` declarations: "cvar A
only has an effect while cvar B holds value V". It works on the
legacy-shaped cvar dicts (``CvarDatabase.as_legacy_dict()``) because
that is what the validator, GUI and CLI already pass around.

Everything here is pure (no I/O, no tkinter) so the validator, the CLI
and the GUI hint can share one implementation and the headless test
suite can cover it.
"""

from __future__ import annotations

from typing import Any

from .cvar_database import DEFAULT_REQUIREMENT_MESSAGE


def normalize(value: Any, cvar_type: str) -> Any:
    """Coerce *value* to the canonical Python type for *cvar_type*.

    Values reach the rules from three places with different types: the
    GUI (``IntVar`` ints, ``StringVar`` strings for floats), parsed cfg
    files (already coerced, but unknown/garbage stays a string) and
    profiles (YAML scalars). Comparing ``"38.75"`` with ``38.75`` must
    be equal, so every comparison goes through this function.

    Returns:
        ``int`` for bool/int, ``float`` for float, ``str`` otherwise —
        or ``None`` when the value can't be coerced. Callers treat
        ``None`` as "unknown, don't judge": the per-cvar type check
        already reports the bad value, a second cross-cvar warning
        about the same typo would only be noise.
    """
    try:
        if cvar_type in ("bool", "int"):
            # ``float()`` first so "1.0" from a hand-edited cfg counts
            # as 1; ``int(float(...))`` rejects "abc" with ValueError.
            as_float = float(value)
            if not as_float.is_integer():
                return None
            return int(as_float)
        if cvar_type == "float":
            return float(value)
    except (TypeError, ValueError):
        return None
    return str(value)


def is_active(value: Any, meta: dict[str, Any]) -> bool:
    """Whether a cvar described by *meta* and set to *value* actually changes server behaviour.

    A cvar sitting at its ``inactive_value`` (``default`` unless the
    YAML overrides it) does nothing, so an unmet requirement is
    harmless and must not produce a warning. Uncoercible values count
    as inactive for the same "don't double-report" reason as in
    ``normalize``.
    """
    inactive = meta.get("inactive_value")
    if inactive is None:
        inactive = meta["default"]
    current = normalize(value, meta["type"])
    if current is None:
        return False
    return current != normalize(inactive, meta["type"])


def requirement_met(
    req: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> bool | None:
    """Evaluate one ``requires`` entry against *values*.

    Returns:
        ``True`` / ``False`` when the required cvar is present in
        *values*, ``None`` when it is absent. Absent means "unknown":
        server configs are often layered (``exec`` of a base cfg that
        sets ``vg_fun``), so a fragment that omits the switch is not
        necessarily wrong. This also preserves the v0.1.0 warmup rule,
        which only fired when ``g_doWarmup`` was explicitly 0.
    """
    required_cvar = req["cvar"]
    if required_cvar not in values:
        return None
    target_meta = cvars.get(required_cvar)
    # Unknown target can't happen with a loaded database (the loader
    # checks references) but can with hand-built tables; compare as
    # strings then.
    target_type = target_meta["type"] if target_meta else "string"
    actual = normalize(values[required_cvar], target_type)
    return actual == normalize(req["value"], target_type)


def check_requirements(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[str]:
    """Return one warning per active cvar whose requirement is unmet.

    Iterates *values* (not the whole table) so the warnings follow the
    order of the config, matching the per-cvar checks in the validator.
    """
    issues: list[str] = []
    for name, value in values.items():
        meta = cvars.get(name)
        # ``.get`` with a default: hand-built legacy tables (tests,
        # third-party scripts) predate the ``requires`` key.
        if not meta or not meta.get("requires"):
            continue
        if not is_active(value, meta):
            continue
        for req in meta["requires"]:
            if requirement_met(req, values, cvars) is not False:
                continue
            template = req.get("message") or DEFAULT_REQUIREMENT_MESSAGE
            issues.append(template.format(
                cvar=name,
                value=value,
                required_cvar=req["cvar"],
                required_value=req["value"],
                actual=values[req["cvar"]],
            ))
    return issues


def format_requirement(req: dict[str, Any]) -> str:
    """Short human form of a requirement, e.g. ``vg_fun=1``.

    Shared by the GUI hint label, the tooltip and the CLI listing so
    the wording is identical everywhere.
    """
    return f"{req['cvar']}={req['value']}"
