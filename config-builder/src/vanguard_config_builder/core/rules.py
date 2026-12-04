# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Cross-cvar rule engine driven by ``data/cvars.yaml`` (Phase 3).

Two sources of rules are evaluated here:

* per-cvar ``requires`` declarations — "cvar A only has an effect while
  cvar B holds value V" (``check_requirements``);
* the top-level ``rules:`` list — ``conflict`` rules (warn when a set of
  conditions holds at once) and ``increasing`` rules (numeric cvars
  that must be strictly ordered) (``check_rules``).

It works on the legacy-shaped plain dicts (``CvarDatabase.as_legacy_dict()``
/ ``as_legacy_rules()``) because that is what the validator, GUI and
CLI already pass around.

Everything here is pure (no I/O, no tkinter) so the validator, the CLI
and the GUI hint can share one implementation and the headless test
suite can cover it.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from typing import Any

from .cvar_database import DEFAULT_INCREASING_MESSAGE, DEFAULT_REQUIREMENT_MESSAGE

# Operator symbol (as written in cvars.yaml) -> Python comparison.
_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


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


def check_deprecated(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[str]:
    """Warn about deprecated cvars that are actually in use.

    "In use" = active in the ``is_active`` sense (value differs from
    ``inactive_value`` / ``default``). The GUI always holds every cvar,
    so warning on mere presence would flag untouched defaults; a cfg
    that explicitly sets a deprecated cvar to a non-default value is
    what will break once the cvar is removed.
    """
    issues: list[str] = []
    for name, value in values.items():
        meta = cvars.get(name)
        # ``.get``: hand-built legacy tables predate the key.
        if not meta or not meta.get("deprecated"):
            continue
        if is_active(value, meta):
            issues.append(
                f"{name} is deprecated and may be removed in a future "
                f"VanguardMod release"
            )
    return issues


def format_requirement(req: dict[str, Any]) -> str:
    """Short human form of a requirement, e.g. ``vg_fun=1``.

    Shared by the GUI hint label, the tooltip and the CLI listing so
    the wording is identical everywhere.
    """
    return f"{req['cvar']}={req['value']}"


def _type_of(name: str, cvars: dict[str, dict[str, Any]]) -> str:
    """Type of cvar *name*, ``"string"`` for names missing from *cvars*.

    The loader guarantees rule references exist; the fallback only
    matters for hand-built tables in tests and scripts.
    """
    meta = cvars.get(name)
    return meta["type"] if meta else "string"


def condition_holds(
    cond: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> bool:
    """Evaluate one ``{cvar, op, value}`` condition against *values*.

    Missing or uncoercible values make the condition *not* hold. That
    keeps rules silent on config fragments and avoids a second warning
    for a value the type check already rejected — it also fixes the
    v0.1.0 crash where ``sv_fps "abc"`` hit an unguarded ``int()``.
    """
    name = cond["cvar"]
    if name not in values:
        return False
    cvar_type = _type_of(name, cvars)
    actual = normalize(values[name], cvar_type)
    expected = normalize(cond["value"], cvar_type)
    if actual is None or expected is None:
        return False
    return _OPS[cond["op"]](actual, expected)


def _check_conflict(
    rule: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[str]:
    """One warning when every condition of a ``conflict`` rule holds."""
    if not all(condition_holds(c, values, cvars) for c in rule["when"]):
        return []
    # Placeholders are the condition cvar names; all of them are
    # present in *values* here because every condition held.
    fields = {c["cvar"]: values[c["cvar"]] for c in rule["when"]}
    return [rule["message"].format(**fields)]


def _check_increasing(
    rule: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[str]:
    """One warning per adjacent out-of-order pair of an ``increasing`` rule.

    Only cvars present in *values* with a coercible number take part;
    the remaining ones are compared with their nearest present
    neighbour, so a cfg that sets only some thresholds is still checked
    as far as it goes.
    """
    present: list[tuple[str, Any, float]] = []
    for name in rule["cvars"]:
        if name not in values:
            continue
        number = normalize(values[name], _type_of(name, cvars))
        if number is None:
            continue
        present.append((name, values[name], number))

    template = rule.get("message") or DEFAULT_INCREASING_MESSAGE
    issues: list[str] = []
    # Adjacent pairs; ``strict=False`` because the second sequence is
    # deliberately one shorter (py3.10+ keyword, target is py310).
    for (lo_name, lo_raw, lo_num), (hi_name, hi_raw, hi_num) in zip(
        present, present[1:], strict=False,
    ):
        if not lo_num < hi_num:
            issues.append(template.format(
                lower=lo_name, lower_value=lo_raw,
                higher=hi_name, higher_value=hi_raw,
            ))
    return issues


# Rule kind (``kind:`` in cvars.yaml) -> evaluator. Adding a kind means
# a schema model in cvar_database.py plus one entry here.
_RULE_CHECKERS: dict[str, Callable[..., list[str]]] = {
    "conflict": _check_conflict,
    "increasing": _check_increasing,
}


def check_rules(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
    rules: list[dict[str, Any]],
) -> list[str]:
    """Evaluate the top-level ``rules`` list in YAML order.

    Args:
        values: Cvar name -> value (GUI state, parsed cfg, profile).
        cvars: Legacy cvar table, used for value types.
        rules: Plain-dict rules (``CvarDatabase.as_legacy_rules()``).

    Returns:
        Warning strings, rules in declaration order.
    """
    issues: list[str] = []
    for rule in rules:
        issues.extend(_RULE_CHECKERS[rule["kind"]](rule, values, cvars))
    return issues
