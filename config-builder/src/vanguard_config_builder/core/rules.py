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

Every check returns ``Issue`` objects (strings with a ``severity``,
see ``core.issues``). Unmet ``requires`` and deprecated cvars are
always warnings — the config still works, a setting is just ignored or
living on borrowed time. Top-level rules carry their own severity
(``severity:`` in cvars.yaml, default per kind in
``DEFAULT_RULE_SEVERITY``).

Everything here is pure (no I/O, no tkinter) so the validator, the CLI
and the GUI hint can share one implementation and the headless test
suite can cover it.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from typing import Any

from ..i18n import _
from .cvar_database import (
    DEFAULT_INCREASING_MESSAGE,
    DEFAULT_REQUIREMENT_MESSAGE,
    DEFAULT_RULE_SEVERITY,
)
from .issues import SEVERITY_WARNING, Issue, Severity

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
        # Bitmasks are plain integers to the engine; compare them so.
        if cvar_type in ("bool", "int", "bitmask"):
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

    0.6: a cvar at its ``default`` also counts as inactive, even when
    ``inactive_value`` names another value. The default is what the
    server uses when the cfg does not mention the cvar, so leaving it
    there is not a setting the admin wasted. Without this, a fresh GUI
    (every field at its default) warned "g_warmup is set but
    g_doWarmup=0": g_warmup's source default is 60, an active warmup
    length, and g_doWarmup's is 0. ``inactive_value: 0`` still makes
    g_warmup 0 count as harmless.
    """
    current = normalize(value, meta["type"])
    if current is None:
        return False
    if current == normalize(meta["default"], meta["type"]):
        return False
    inactive = meta.get("inactive_value")
    if inactive is None:
        return True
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
) -> list[Issue]:
    """Return one warning per active cvar whose requirement is unmet.

    Always severity ``warning``: the dependent cvar is merely ignored
    by the mod while its prerequisite is off — nothing breaks, the
    admin just wastes a setting.

    Iterates *values* (not the whole table) so the warnings follow the
    order of the config, matching the per-cvar checks in the validator.
    """
    issues: list[Issue] = []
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
            # Translate the template (catalogue or default), then fill
            # it in: the German text may order the placeholders freely.
            template = _(req.get("message") or DEFAULT_REQUIREMENT_MESSAGE)
            issues.append(Issue(template.format(
                cvar=name,
                value=value,
                required_cvar=req["cvar"],
                required_value=req["value"],
                actual=values[req["cvar"]],
            ), SEVERITY_WARNING))
    return issues


def check_deprecated(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[Issue]:
    """Warn about deprecated cvars that are actually in use.

    Severity ``warning``: the cvar still works in the current mod
    release; the warning is advance notice, not a defect.

    "In use" = active in the ``is_active`` sense (value differs from
    ``inactive_value`` / ``default``). The GUI always holds every cvar,
    so warning on mere presence would flag untouched defaults; a cfg
    that explicitly sets a deprecated cvar to a non-default value is
    what will break once the cvar is removed.
    """
    issues: list[Issue] = []
    for name, value in values.items():
        meta = cvars.get(name)
        # ``.get``: hand-built legacy tables predate the key.
        if not meta or not meta.get("deprecated"):
            continue
        if is_active(value, meta):
            issues.append(Issue(
                _("{cvar} is deprecated and may be removed in a future "
                  "VanguardMod release").format(cvar=name),
                SEVERITY_WARNING,
            ))
    return issues


def release_note_text(release: dict[str, Any] | None) -> str | None:
    """Short line about release-build availability, or None (0.8).

    One wording for the GUI hint, the tooltip and ``list-cvars``; the
    texts match the manual's Appendix C marks (docs repo,
    tools/gen_reference.py RELEASE_MARK), so the builder and the manual
    say the same thing. *release* is the ``release`` dict of a cvar's
    legacy metadata.
    """
    if not release:
        return None
    status = release.get("status")
    if status == "unavailable":
        return _("Not available in VanguardMod release builds")
    if status == "no_effect":
        return _("No effect in VanguardMod release builds")
    if status == "partial":
        return _("Not available in the VanguardMod release build for {platforms}").format(
            platforms=", ".join(release.get("missing_on") or []))
    return None


def check_release(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[Issue]:
    """Warn about set cvars that VanguardMod release builds lack or ignore (0.8).

    "Set" in the ``is_active`` sense, like ``check_deprecated``: the GUI
    holds every cvar, and an untouched default is not written anyway
    (see ``cfg_generator``), so only a changed value is worth a word.
    A warning, not an error: a self-built server with the feature
    compiled in does use the value, and for ``partial`` cvars every
    other platform does too.
    """
    issues: list[Issue] = []
    for name, value in values.items():
        meta = cvars.get(name)
        # ``.get``: hand-built legacy tables predate the key.
        release = meta.get("release") if meta else None
        if not release or not is_active(value, meta):
            continue
        status = release.get("status")
        # Whole sentences per state instead of gluing a translated note
        # into a translated frame (word order differs in German).
        if status == "unavailable":
            msg = _("{cvar} is set, but VanguardMod release builds do not have it "
                    "(the server ignores it)").format(cvar=name)
        elif status == "no_effect":
            msg = _("{cvar} is set, but it has no effect in VanguardMod release builds").format(
                cvar=name)
        else:
            msg = _("{cvar} is set, but the VanguardMod release build for {platforms} "
                    "does not have it").format(
                cvar=name, platforms=", ".join(release.get("missing_on") or []))
        issues.append(Issue(msg, SEVERITY_WARNING))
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


def rule_severity(rule: dict[str, Any]) -> Severity:
    """Severity of a plain-dict *rule*: its ``severity`` or the kind default.

    Rules from the loader always carry ``severity`` (the pydantic model
    fills in the per-kind default). Hand-built dicts in tests and
    scripts may omit it — or pass ``None`` — and then get the same
    default the YAML would have given them.
    """
    return rule.get("severity") or DEFAULT_RULE_SEVERITY[rule["kind"]]


def _check_conflict(
    rule: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[Issue]:
    """One issue when every condition of a ``conflict`` rule holds."""
    if not all(condition_holds(c, values, cvars) for c in rule["when"]):
        return []
    # Placeholders are the condition cvar names; all of them are
    # present in *values* here because every condition held.
    fields = {c["cvar"]: values[c["cvar"]] for c in rule["when"]}
    return [Issue(_(rule["message"]).format(**fields), rule_severity(rule))]


def _check_increasing(
    rule: dict[str, Any],
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[Issue]:
    """One issue per adjacent out-of-order pair of an ``increasing`` rule.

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

    template = _(rule.get("message") or DEFAULT_INCREASING_MESSAGE)
    severity = rule_severity(rule)
    issues: list[Issue] = []
    # Adjacent pairs; ``strict=False`` because the second sequence is
    # deliberately one shorter (py3.10+ keyword, target is py310).
    for (lo_name, lo_raw, lo_num), (hi_name, hi_raw, hi_num) in zip(
        present, present[1:], strict=False,
    ):
        if not lo_num < hi_num:
            issues.append(Issue(template.format(
                lower=lo_name, lower_value=lo_raw,
                higher=hi_name, higher_value=hi_raw,
            ), severity))
    return issues


# Rule kind (``kind:`` in cvars.yaml) -> evaluator. Adding a kind means
# a schema model in cvar_database.py plus one entry here.
_RULE_CHECKERS: dict[str, Callable[..., list[Issue]]] = {
    "conflict": _check_conflict,
    "increasing": _check_increasing,
}


def check_rules(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
    rules: list[dict[str, Any]],
) -> list[Issue]:
    """Evaluate the top-level ``rules`` list in YAML order.

    Args:
        values: Cvar name -> value (GUI state, parsed cfg, profile).
        cvars: Legacy cvar table, used for value types.
        rules: Plain-dict rules (``CvarDatabase.as_legacy_rules()``).

    Returns:
        Issues (each with the rule's severity), rules in declaration
        order.
    """
    issues: list[Issue] = []
    for rule in rules:
        issues.extend(_RULE_CHECKERS[rule["kind"]](rule, values, cvars))
    return issues


# ---------------------------------------------------------------------------
# g_customConfig (0.10.1)
# ---------------------------------------------------------------------------
# ETLegacy's g_customConfig (engine default "defaultpublic", CVAR_ARCHIVE)
# names a file configs/<name>.config that the game loads in G_InitGame —
# i.e. on EVERY map start, long after server.cfg ran — and whose `set`
# lines silently replace what server.cfg said (g_config.c G_configSet).
# The official servers found it the hard way: the cup preset's class
# limits and g_doWarmup were back to the public values after the first
# map change. The presets now write g_customConfig "" (load nothing);
# this check warns when a cfg still lets a config run over its values.
#
# Contents of etmain/configs/defaultpublic.config as shipped with
# VanguardMod (the mod's copy, incl. its g_pronedelay "1" line), limited
# to cvars this catalogue knows, spelled the catalogue's way. Only this
# file is known; other names (legacy3, legacy6, a server's own) are not
# checked because their contents are unknown here. Keep in sync with the
# mod's file and with internal/rules/customconfig.go (the parity goldens
# catch a drift between the two tables).
CUSTOM_CONFIG_CVAR = "g_customConfig"
DEFAULTPUBLIC_CONFIG = "defaultpublic"
DEFAULTPUBLIC_VALUES: tuple[tuple[str, str], ...] = (
    ("g_altStopwatchMode", "0"),
    ("g_complaintlimit", "6"),
    ("g_ipcomplaintlimit", "3"),
    ("g_doWarmup", "0"),
    ("g_maxlives", "0"),
    ("g_teamForceBalance", "1"),
    ("g_noTeamSwitching", "0"),
    ("g_lms_teamForceBalance", "1"),
    ("g_voiceChatsAllowed", "5"),
    ("g_warmup", "30"),
    ("match_latejoin", "1"),
    ("match_timeoutcount", "0"),
    ("match_warmupDamage", "0"),
    ("team_maxplayers", "0"),
    ("team_nocontrols", "1"),
    ("sv_allowDownload", "1"),
    ("sv_floodProtect", "0"),
    ("sv_fps", "20"),
    ("vote_limit", "5"),
    ("team_riflegrenades", "1"),
    ("g_pronedelay", "1"),
    ("g_shove", "60"),
    ("g_antiwarp", "1"),
    ("g_fixedphysics", "1"),
    ("g_fixedphysicsfps", "125"),
    ("g_moverScale", "1.0"),
    ("skill_soldier", "20 50 90 140"),
    ("skill_medic", "20 50 90 140"),
    ("skill_fieldops", "20 50 90 140"),
    ("skill_engineer", "20 50 90 140"),
    ("skill_covertops", "20 50 90 140"),
    ("skill_battlesense", "20 50 90 140"),
    ("skill_lightweapons", "20 50 90 140"),
    ("team_maxSoldiers", "-1"),
    ("team_maxMedics", "-1"),
    ("team_maxEngineers", "-1"),
    ("team_maxFieldops", "-1"),
    ("team_maxCovertops", "-1"),
    ("team_maxMortars", "-1"),
    ("team_maxFlamers", "-1"),
    ("team_maxMachineguns", "-1"),
    ("team_maxRockets", "-1"),
    ("team_maxRiflegrenades", "-1"),
    ("team_maxAirstrikes", "0.0"),
    ("team_maxArtillery", "0.0"),
    ("team_maxLandmines", "10"),
)


def check_custom_config(
    values: dict[str, Any],
    cvars: dict[str, dict[str, Any]],
) -> list[Issue]:
    """Warn when configs/defaultpublic.config would override cfg values.

    The effective g_customConfig is the cfg's value or, when the cfg
    does not set it, the engine default "defaultpublic" (that is exactly
    the trap: a server.cfg without the line still loads the file). The
    name is compared case-insensitively (Windows servers open the file
    that way too).

    A cvar is reported when the cfg sets it to something that is neither
    its catalogue default nor the value the config file sets: those are
    the values the admin chose on purpose and will silently lose. A
    value equal to the default is skipped because the GUI hands *every*
    cvar to the validator, so an untouched form would otherwise list
    half the file. One warning per cfg, the cvars in config order.
    """
    if CUSTOM_CONFIG_CVAR not in cvars:
        return []
    name = str(values.get(CUSTOM_CONFIG_CVAR, cvars[CUSTOM_CONFIG_CVAR]["default"])).strip()
    if name.casefold() != DEFAULTPUBLIC_CONFIG:
        return []
    forced = dict(DEFAULTPUBLIC_VALUES)
    lost: list[str] = []
    for cvar, value in values.items():
        if cvar not in forced or cvar not in cvars:
            continue
        meta = cvars[cvar]
        current = normalize(value, meta["type"])
        if current is None:
            continue  # the type check already reports it
        if current == normalize(meta["default"], meta["type"]):
            continue
        if current == normalize(forced[cvar], meta["type"]):
            continue
        lost.append(cvar)
    if not lost:
        return []
    return [Issue(
        _("g_customConfig \"{config}\" loads configs/{config}.config at every map start and "
          "overrides {cvars} from this cfg; set g_customConfig \"\" to keep the cfg values").format(
            config=name, cvars=", ".join(lost),
        ),
        SEVERITY_WARNING,
    )]
