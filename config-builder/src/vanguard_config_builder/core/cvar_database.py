# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Load and validate the externalized cvar database.

The cvar database lives in ``data/cvars.yaml`` (next to this package)
and is the single source of truth for which cvars VanguardMod knows
about, what types they have, what their defaults are, and how the GUI
should render them.

This module:
  1. Defines the pydantic v2 schema for the YAML file
     (``CvarsFileV1``).
  2. Provides a ``load_cvar_database()`` function that reads the YAML,
     validates it, and returns a ``CvarDatabase`` object.
  3. Wraps pydantic's ``ValidationError`` in a friendlier
     ``CvarDatabaseError`` so the GUI/CLI can render multi-line
     error messages without leaking raw stack traces.

The schema is versioned via the top-level ``schema_version: 1`` key so
future schema changes (e.g. an enum option label scheme) can be added
without breaking older bundled YAMLs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

# 0.6.1: C-accelerated safe loader (libyaml), see _yaml.py.
from .._yaml import safe_load as _yaml_load

# i18n: the two default message templates below are marked with ``N_``
# (collected into the German catalogue) and translated where they are
# rendered (core/rules.py). Schema/load errors elsewhere in this module
# stay English on purpose: they are aimed at whoever edits cvars.yaml,
# and the YAML itself is English.
from ..i18n import N_, _

# Severity vocabulary shared with the validator (rule ``severity:``).
from .issues import SEVERITY_ERROR, SEVERITY_WARNING, Severity


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class CvarDatabaseError(Exception):
    """Raised when the cvar database YAML is missing, unparseable, or
    fails schema validation. Users should see this message; the
    underlying pydantic error is attached to ``__cause__`` for
    debugging.
    """


# ---------------------------------------------------------------------------
# Schema models (pydantic v2)
# ---------------------------------------------------------------------------
# Placeholders a ``requires[*].message`` template may use. Kept in one
# place so the loader (which test-renders every template) and the
# validator (which renders it for real) can't drift apart.
REQUIREMENT_MESSAGE_FIELDS = (
    "cvar", "value", "required_cvar", "required_value", "actual",
)

# Fallback wording when a requirement declares no ``message``.
DEFAULT_REQUIREMENT_MESSAGE = N_(
    "{cvar} is set but {required_cvar}={actual} — {cvar} will be ignored "
    "(requires {required_cvar}={required_value})"
)


class Requirement(BaseModel):
    """One entry of a cvar's ``requires`` list (Phase 3).

    Declares that the owning cvar only has an effect while another cvar
    holds a specific value — e.g. ``g_warmup`` needs ``g_doWarmup=1``,
    every ``vg_fun_*`` cvar needs ``vg_fun=1``. The validator warns when
    the owning cvar is *active* (see ``_CvarBase.inactive_value``) but
    the requirement is not met; the GUI shows the requirement as a hint.
    """

    model_config = ConfigDict(extra="forbid")

    # Name of the cvar that must hold ``value``. Checked against the
    # database at load time (must exist, must not be the owner itself).
    cvar: str
    # Required value. Type-checked at load time against the referenced
    # cvar's type (bool 0/1, int/float within range, enum option).
    # ``bool`` is listed so pydantic keeps YAML ``true`` as a bool (its
    # smart union would otherwise coerce it to 1) and ``value_problem``
    # can reject it with a clear "must be 0 or 1" message.
    value: bool | int | float | str
    # Optional custom warning text; a ``str.format`` template that may
    # use the placeholders in ``REQUIREMENT_MESSAGE_FIELDS``. Exists so
    # established wordings (the v0.1.0 warmup warning) survive the move
    # from hard-coded Python into YAML unchanged.
    message: str | None = None


# Availability states of ``release.status`` (0.8). Same words as the
# ``release`` object of the manual's reference.json (docs repo,
# tools/gen_reference.py release_status()), minus "yes": a cvar that is
# fully available simply has no ``release`` key.
RELEASE_STATUSES = ("unavailable", "partial", "no_effect")


class ReleaseNote(BaseModel):
    """What VanguardMod *release builds* do with an ETLegacy cvar (0.8).

    The mod's release workflows build the game module without some
    optional ETLegacy features (Lua, the skill rating, prestige, the
    SQLite layer, Omni-Bot on linux-armv7, debug-only code). The cvars
    of those features are then missing (``unavailable``: the server
    does not know them), present but stubbed (``no_effect``), or missing
    on some platforms only (``partial`` + ``missing_on``). The builder
    marks them in the GUI, does not write them at their default, and
    warns when one is set. Source of truth is the manual's
    reference.json; ``tests/data/release_status.json`` is its synced
    snapshot and the tests keep cvars.yaml equal to it.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["unavailable", "partial", "no_effect"]
    # Platform names as the mod's release legs call them
    # ("linux-armv7"); required for "partial", empty otherwise.
    missing_on: list[str] = Field(default_factory=list)
    # Build switch or stub behind it ("FEATURE_LUA", "g_xp_saver_stub.c");
    # shown in the tooltip for admins who build the mod themselves.
    reason: str = ""

    @model_validator(mode="after")
    def _platforms_only_for_partial(self) -> ReleaseNote:
        if self.status == "partial" and not self.missing_on:
            raise ValueError("release status 'partial' needs missing_on")
        if self.status != "partial" and self.missing_on:
            raise ValueError(f"missing_on only makes sense with 'partial', not {self.status!r}")
        return self


class _CvarBase(BaseModel):
    """Fields shared by every cvar regardless of type."""

    model_config = ConfigDict(extra="forbid")

    category: str
    description: str
    archive: bool = True
    secret: bool = False
    # VanguardMod release that introduced the cvar; display-only.
    since_version: str | None = None
    deprecated: bool = False
    # 0.8: availability in VanguardMod release builds, see ReleaseNote.
    # None = available everywhere (the normal case).
    release: ReleaseNote | None = None
    # Phase 3: cross-cvar prerequisites, see ``Requirement``. Empty list
    # = the cvar is always in effect.
    requires: list[Requirement] = Field(default_factory=list)
    # Phase 3: the value at which this cvar "does nothing", so leaving
    # it there while a requirement is unmet is harmless and not worth a
    # warning. ``None`` means "use ``default``" — right for vg_fun_*
    # whose defaults are the engine values. g_warmup overrides it with
    # 0 because its default (30) is itself an active warmup length.
    # (``bool`` in the union for the same reason as ``Requirement.value``.)
    inactive_value: bool | int | float | str | None = None


class BoolCvar(_CvarBase):
    """A boolean cvar — value is 0 or 1 (game engine convention)."""

    type: Literal["bool"]
    default: int

    @model_validator(mode="after")
    def _default_is_zero_or_one(self) -> BoolCvar:
        if self.default not in (0, 1):
            raise ValueError(f"bool default must be 0 or 1, got {self.default!r}")
        return self


class IntCvar(_CvarBase):
    """An integer cvar with optional range and quick-select hints."""

    type: Literal["int"]
    default: int
    range: tuple[int, int] | None = None
    common_values: list[int] | None = None
    # ETLegacy's team_max* limits also accept a percentage of the team
    # ("25%" rounds up, "25%-" rounds down; see G_IsWeaponDisabled in
    # the game source). With ``allow_percent: true`` the validator
    # accepts those strings next to plain integers and the GUI uses a
    # free-text field instead of a spinbox. The default stays a plain
    # int, so the flag changes nothing for configs that use numbers.
    allow_percent: bool = False
    # 0.8: "0 = off, otherwise lo..hi" (vg_fun_gravity: 0 or 100..1600).
    # The mod clamps 1..lo-1 up to lo, so those values are a gap the
    # validator reports, while 0 stays legal (and may be the default)
    # without widening ``range`` to [0, hi] and losing that check. The
    # GUI spinbox then starts at 0.
    allow_zero: bool = False

    @model_validator(mode="after")
    def _check_range(self) -> IntCvar:
        if self.range is not None:
            lo, hi = self.range
            if lo > hi:
                raise ValueError(f"range[0]={lo} is greater than range[1]={hi}")
            if self.allow_zero and self.default == 0:
                return self
            if not (lo <= self.default <= hi):
                raise ValueError(
                    f"default {self.default} outside range [{lo}..{hi}]"
                )
        return self


class FloatCvar(_CvarBase):
    """A floating-point cvar (multipliers, thresholds) with optional range."""

    type: Literal["float"]
    default: float
    range: tuple[float, float] | None = None
    common_values: list[float] | None = None

    @model_validator(mode="after")
    def _check_range(self) -> FloatCvar:
        if self.range is not None:
            lo, hi = self.range
            if lo > hi:
                raise ValueError(f"range[0]={lo} is greater than range[1]={hi}")
            if not (lo <= self.default <= hi):
                raise ValueError(
                    f"default {self.default} outside range [{lo}..{hi}]"
                )
        return self


class StringCvar(_CvarBase):
    """A free-form string cvar (server name, password, MOTD, ...)."""

    type: Literal["string"]
    default: str
    # 0.7 (admin system): optional value format the validator checks.
    # A string cvar is otherwise free text; these formats exist because
    # the mod silently falls back (to its default file name, or to
    # "warnings never expire") on a bad value, which an admin only
    # notices much later. See core/admin_levels.py for the rules.
    #   duration      -- "30m", "1h30m", "1d", "perm"/"0" (vg_admin_warnexpire)
    #   duration_or_off -- the same plus "off" (0.8, vg_admin_historyexpire:
    #                    "off" = no name history at all)
    #   mod_file      -- file name the mod accepts (vg_adminlevels, vg_admindb)
    #   mod_file_or_empty -- same, empty allowed (= off, vg_adminlog)
    #   db_file_or_empty -- plain SQLite file name ending in .db, or
    #                    empty (0.15 mod / vg_progressdb). Stricter than
    #                    mod_file: no "/" at all, because the mod refuses
    #                    any path so the cvar can never point at another
    #                    file (e.g. the engine's etl.db). A bad value
    #                    does not fall back, it disables XP save,
    #                    prestige and skill rating; hence its own check.
    format: Literal["duration", "duration_or_off", "mod_file", "mod_file_or_empty",
                    "db_file_or_empty"] | None = None
    # 0.10.2: the value is shown in game with ET colour codes (^1 red,
    # ^7 white, ...): server name, MOTD lines, server messages. The GUI
    # draws a live preview in the game's colours for these; the value
    # itself is not checked (any text is legal).
    color_codes: bool = False


class EnumOption(BaseModel):
    """A single option in an enum cvar's allowed-values list."""

    model_config = ConfigDict(extra="forbid")

    value: str
    label: str


class EnumCvar(_CvarBase):
    """An enum cvar — value is one of a fixed list of strings."""

    type: Literal["enum"]
    default: str
    options: list[EnumOption]

    @model_validator(mode="after")
    def _default_in_options(self) -> EnumCvar:
        if not self.options:
            raise ValueError("enum cvar must declare at least one option")
        valid = {o.value for o in self.options}
        if self.default not in valid:
            raise ValueError(
                f"default '{self.default}' is not in options {sorted(valid)}"
            )
        return self


class BitFlag(BaseModel):
    """One bit of a bitmask cvar: its numeric value and a label."""

    model_config = ConfigDict(extra="forbid")

    # The bit's value as the engine sees it (1, 2, 4, 8, ...). Stored
    # as the value rather than the bit index because that is what
    # admins add up in a cfg and what the ETLegacy docs list.
    value: int
    label: str


class BitmaskCvar(_CvarBase):
    """An integer cvar whose value is a sum of independent flags.

    ETLegacy uses these for many server switches (g_misc, g_protect,
    sv_protect, omnibot_flags, ...). Modelling them as a plain int
    would leave the admin to add up powers of two by hand; with the
    flag list the GUI renders one checkbox per bit and the validator
    rejects bits the engine does not know.
    """

    type: Literal["bitmask"]
    default: int
    flags: list[BitFlag]
    # Optional meaning of the value 0 when it is not simply "nothing
    # selected" — e.g. vg_fun_*_classes, where 0 means "all classes".
    # Shown in the tooltip and next to the checkboxes.
    zero_label: str | None = None

    @property
    def mask(self) -> int:
        """All declared bits OR-ed together (the largest legal value)."""
        out = 0
        for flag in self.flags:
            out |= flag.value
        return out

    @model_validator(mode="after")
    def _check_flags(self) -> BitmaskCvar:
        if not self.flags:
            raise ValueError("bitmask cvar must declare at least one flag")
        seen: set[int] = set()
        for flag in self.flags:
            # A flag must be a single bit; 3 would overlap 1 and 2 and
            # make the checkbox state ambiguous.
            if flag.value <= 0 or flag.value & (flag.value - 1):
                raise ValueError(f"flag value {flag.value} is not a power of two")
            if flag.value in seen:
                raise ValueError(f"duplicate flag value {flag.value}")
            seen.add(flag.value)
        if self.default < 0 or self.default & ~self.mask:
            raise ValueError(
                f"default {self.default} uses bits outside the declared flags "
                f"(mask {self.mask})"
            )
        return self


# Discriminated union — pydantic dispatches on the ``type`` field.
Cvar = Annotated[
    BoolCvar | IntCvar | FloatCvar | StringCvar | EnumCvar | BitmaskCvar,
    Field(discriminator="type"),
]


def bitmask_problem(value: int, mask: int) -> str | None:
    """Describe why *value* is not a legal bitmask for *mask*, or None.

    Shared by the loader (``value_problem``) and the validator so both
    word the error the same way.
    """
    if value < 0:
        # Translated: the validator shows this text to the admin too.
        return _("bitmask value must not be negative, got {value}").format(value=value)
    unknown = value & ~mask
    if unknown:
        return _("value {value} sets unknown bit(s) {unknown} (known bits: mask {mask})").format(
            value=value, unknown=unknown, mask=mask,
        )
    return None


def value_problem(cvar: _CvarBase, value: Any) -> str | None:
    """Describe why *value* is not a legal value for *cvar*, or None.

    Used by the loader to type-check values that the YAML author writes
    *about* a cvar elsewhere (``requires[*].value``, ``inactive_value``)
    with the same rules the cvar's own ``default`` must satisfy.
    """
    if isinstance(cvar, BoolCvar):
        # Reject YAML ``true``/``false`` and floats explicitly: the
        # engine convention is the integers 0 and 1, like ``default``.
        if isinstance(value, (bool, float)) or value not in (0, 1):
            return f"bool value must be 0 or 1, got {value!r}"
    elif isinstance(cvar, (IntCvar, FloatCvar)):
        # ``bool`` is an int subclass in Python; YAML ``true`` must not
        # sneak through as 1.
        numeric = (int,) if isinstance(cvar, IntCvar) else (int, float)
        if isinstance(value, bool) or not isinstance(value, numeric):
            return f"{cvar.type} value expected, got {value!r}"
        # allow_zero (0.8): 0 = off is legal next to the range, so an
        # inactive_value / requires value of 0 must pass here too.
        if isinstance(cvar, IntCvar) and cvar.allow_zero and value == 0:
            return None
        if cvar.range is not None and not (cvar.range[0] <= value <= cvar.range[1]):
            return f"value {value} outside range [{cvar.range[0]}..{cvar.range[1]}]"
    elif isinstance(cvar, EnumCvar):
        valid = [o.value for o in cvar.options]
        if value not in valid:
            return f"value {value!r} is not in options {valid}"
    elif isinstance(cvar, BitmaskCvar):
        # Same "no YAML true" rule as int, then the bit check.
        if isinstance(value, bool) or not isinstance(value, int):
            return f"bitmask value expected, got {value!r}"
        return bitmask_problem(value, cvar.mask)
    elif isinstance(cvar, StringCvar) and not isinstance(value, str):
        return f"string value expected, got {value!r}"
    return None


class Category(BaseModel):
    """A cvar category for grouping in the GUI."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    order: int


# ---------------------------------------------------------------------------
# Cross-cvar rules (Phase 3) — the top-level ``rules:`` list
# ---------------------------------------------------------------------------
# Comparison operators a condition may use. Ordering operators are only
# allowed on numeric cvars (bool/int/float); the loader enforces that.
ComparisonOp = Literal["==", "!=", "<", "<=", ">", ">="]
ORDERING_OPS = ("<", "<=", ">", ">=")

# Placeholders an ``increasing`` rule's message template may use.
INCREASING_MESSAGE_FIELDS = ("lower", "lower_value", "higher", "higher_value")

# Severity a rule gets when its YAML entry has no ``severity:`` key.
#
# * ``conflict`` -> warning: conflict rules describe *unusual*
#   combinations (e.g. 40+ server fps with antilag off). The server
#   runs fine; the admin may have a reason. Rules describing a truly
#   broken combination can opt in with ``severity: error``.
# * ``increasing`` -> error: increasing rules exist for thresholds the
#   mod evaluates as consecutive bands; an out-of-order pair makes a
#   band unreachable, i.e. the game behaves wrongly. Opt out with
#   ``severity: warning`` for purely cosmetic orderings.
#
# Read by the pydantic defaults below and by ``core.rules`` for
# hand-built rule dicts without the key, so both paths agree.
DEFAULT_RULE_SEVERITY: dict[str, Severity] = {
    "conflict": SEVERITY_WARNING,
    "increasing": SEVERITY_ERROR,
}

# Fallback wording for an ``increasing`` rule without ``message``.
DEFAULT_INCREASING_MESSAGE = N_(
    "{higher} ({higher_value}) must be greater than {lower} ({lower_value})"
)


class Condition(BaseModel):
    """One ``cvar <op> value`` test inside a ``conflict`` rule."""

    model_config = ConfigDict(extra="forbid")

    cvar: str
    op: ComparisonOp
    # ``bool`` first in the union so YAML true/false stays a bool and
    # is rejected by ``value_problem`` (see ``Requirement.value``).
    value: bool | int | float | str


class _RuleBase(BaseModel):
    """Fields shared by every rule kind."""

    model_config = ConfigDict(extra="forbid")

    # Stable identifier, unique within the file. Not shown to users;
    # it makes rules addressable in docs, tests and future overrides.
    id: str
    # Free-text rationale for maintainers (why the rule exists). Not
    # rendered anywhere — YAML comments would do, but a field survives
    # tooling that round-trips the file.
    description: str | None = None


class ConflictRule(_RuleBase):
    """Warn when ALL conditions hold at once.

    Example: ``sv_fps >= 40`` together with ``g_antilag == 0``. A
    condition whose cvar is missing from the config, or whose value
    can't be coerced, counts as "not holding" — so the rule stays
    silent rather than guessing (same policy as ``requires``).
    """

    kind: Literal["conflict"]
    # ``error`` fails validate/generate, ``warning`` (default) is only
    # reported; see ``DEFAULT_RULE_SEVERITY`` for the reasoning.
    severity: Severity = DEFAULT_RULE_SEVERITY["conflict"]
    when: list[Condition] = Field(min_length=1)
    # Warning text; a ``str.format`` template whose placeholders are
    # the names of the cvars in ``when`` (rendered with their values).
    message: str


class IncreasingRule(_RuleBase):
    """Warn when numeric cvars are not strictly increasing in list order.

    Used for the vg_fun falldamage landing thresholds, which the mod
    evaluates as consecutive bands (short < 10 < 15 < 25 < 50 < die);
    an out-of-order pair makes a band unreachable. Cvars missing from
    the config are skipped and their neighbours compared directly.
    """

    kind: Literal["increasing"]
    # Default ``error``: an out-of-order threshold breaks game
    # behaviour (see ``DEFAULT_RULE_SEVERITY``).
    severity: Severity = DEFAULT_RULE_SEVERITY["increasing"]
    cvars: list[str] = Field(min_length=2)
    # Template with ``INCREASING_MESSAGE_FIELDS`` placeholders; one
    # warning is emitted per out-of-order adjacent pair.
    message: str | None = None


# Discriminated union over ``kind`` — same pattern as ``Cvar``.
Rule = Annotated[ConflictRule | IncreasingRule, Field(discriminator="kind")]


def _check_template(where: str, template: str, fields: tuple[str, ...]) -> None:
    """Test-render a message template so placeholder typos fail at load.

    Shared by ``requires[*].message`` and the ``rules`` messages.
    Without it an unknown ``{placeholder}`` would only blow up (with a
    KeyError) the first time the warning fires — possibly in a CI run
    long after the YAML was edited.
    """
    try:
        template.format(**{f: "x" for f in fields})
    except (KeyError, IndexError, ValueError) as exc:
        raise ValueError(
            f"{where}: bad message template {template!r} "
            f"(allowed placeholders: {', '.join(fields)})"
        ) from exc


class CvarsFileV1(BaseModel):
    """Top-level schema for a v1 cvars.yaml file."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    categories: list[Category]
    cvars: dict[str, Cvar]
    # Phase 3, optional: cross-cvar rules. Additive, so files without
    # the key stay valid and ``schema_version`` stays 1.
    rules: list[Rule] = Field(default_factory=list)
    # Optional, additive: cvars that exist in ETLegacy / VanguardMod but
    # cannot (or must not) be set from a server.cfg, mapped to the
    # reason — read-only status cvars (CVAR_ROM), command-line-only
    # ones (CVAR_INIT registered by the engine before any cfg runs),
    # cheat-protected debug cvars and per-server secrets. They are not
    # editable in the GUI; the validator turns the generic "unknown
    # cvar" warning for them into a specific "has no effect" warning
    # so an admin understands why the line does nothing.
    not_configurable: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_consistency(self) -> CvarsFileV1:
        # Every cvar's category must point at a declared category.
        cat_ids = {c.id for c in self.categories}
        for name, cvar in self.cvars.items():
            if cvar.category not in cat_ids:
                raise ValueError(
                    f"cvar '{name}' references unknown category "
                    f"'{cvar.category}' (declared categories: "
                    f"{sorted(cat_ids)})"
                )
        # Category ids must be unique.
        if len(cat_ids) != len(self.categories):
            raise ValueError("duplicate category id in `categories` list")
        # A cvar is either configurable (in ``cvars``) or not; listing
        # it in both would make the validator contradict the GUI.
        both = sorted(set(self.not_configurable) & set(self.cvars))
        if both:
            raise ValueError(
                f"cvar(s) listed in both `cvars` and `not_configurable`: {both}"
            )
        self._check_requirements()
        self._check_rules()
        return self

    def _check_rules(self) -> None:
        """Cross-check the top-level ``rules`` list against ``cvars``."""
        seen: set[str] = set()
        for rule in self.rules:
            where = f"rule '{rule.id}'"
            if rule.id in seen:
                raise ValueError(f"duplicate rule id '{rule.id}'")
            seen.add(rule.id)
            if isinstance(rule, ConflictRule):
                for cond in rule.when:
                    target = self.cvars.get(cond.cvar)
                    if target is None:
                        raise ValueError(f"{where} references unknown cvar '{cond.cvar}'")
                    # "<" on a string / enum has no sensible meaning
                    # for server values; refuse it rather than compare
                    # lexicographically.
                    if cond.op in ORDERING_OPS and target.type not in ("bool", "int", "float"):
                        raise ValueError(
                            f"{where}: operator '{cond.op}' needs a numeric cvar, "
                            f"'{cond.cvar}' is {target.type}"
                        )
                    problem = value_problem(target, cond.value)
                    if problem:
                        raise ValueError(f"{where}: {cond.cvar} {cond.op} {cond.value!r}: {problem}")
                _check_template(where, rule.message, tuple(c.cvar for c in rule.when))
            else:  # IncreasingRule
                if len(set(rule.cvars)) != len(rule.cvars):
                    raise ValueError(f"{where}: cvars list contains duplicates")
                for name in rule.cvars:
                    target = self.cvars.get(name)
                    if target is None:
                        raise ValueError(f"{where} references unknown cvar '{name}'")
                    if target.type not in ("int", "float"):
                        raise ValueError(
                            f"{where}: '{name}' is {target.type}, increasing "
                            f"rules need int or float cvars"
                        )
                if rule.message is not None:
                    _check_template(where, rule.message, INCREASING_MESSAGE_FIELDS)

    def _check_requirements(self) -> None:
        """Cross-check every ``requires`` / ``inactive_value`` entry.

        Done here (file level) rather than on the cvar model because
        the checks need the *other* cvars: the referenced name must
        exist and the required value must fit that cvar's type.
        """
        for name, cvar in self.cvars.items():
            if cvar.inactive_value is not None:
                problem = value_problem(cvar, cvar.inactive_value)
                if problem:
                    raise ValueError(
                        f"cvar '{name}': inactive_value {problem}"
                    )
            for req in cvar.requires:
                if req.cvar == name:
                    raise ValueError(f"cvar '{name}' requires itself")
                target = self.cvars.get(req.cvar)
                if target is None:
                    raise ValueError(
                        f"cvar '{name}' requires unknown cvar '{req.cvar}'"
                    )
                problem = value_problem(target, req.value)
                if problem:
                    raise ValueError(
                        f"cvar '{name}' requires {req.cvar}={req.value!r}: "
                        f"{problem}"
                    )
                if req.message is not None:
                    _check_template(
                        f"cvar '{name}' requires", req.message,
                        REQUIREMENT_MESSAGE_FIELDS,
                    )
        self._check_requirement_cycles()

    def _check_requirement_cycles(self) -> None:
        """Reject circular ``requires`` chains (a -> b -> a).

        A cycle can never be satisfied in a meaningful way and would
        make the GUI hint chain confusing, so fail fast at load time.
        Classic three-colour DFS over the requires graph.
        """
        graph = {n: [r.cvar for r in c.requires] for n, c in self.cvars.items()}
        state: dict[str, int] = {}  # 1 = on the DFS stack, 2 = finished

        def visit(node: str, path: list[str]) -> None:
            state[node] = 1
            for nxt in graph.get(node, []):
                if state.get(nxt) == 1:
                    cycle = " -> ".join([*path, node, nxt])
                    raise ValueError(f"circular requires chain: {cycle}")
                if state.get(nxt) is None:
                    visit(nxt, [*path, node])
            state[node] = 2

        for node in graph:
            if state.get(node) is None:
                visit(node, [])


# ---------------------------------------------------------------------------
# Public surface
# ---------------------------------------------------------------------------
class CvarDatabase:
    """Loaded, validated cvar database.

    Wraps the pydantic model with a small accessor surface that the
    GUI and tests can use without depending on pydantic types.
    """

    def __init__(self, model: CvarsFileV1) -> None:
        self._model = model

    @property
    def categories(self) -> list[Category]:
        """Categories sorted by their declared ``order`` field."""
        return sorted(self._model.categories, key=lambda c: c.order)

    @property
    def cvars(self) -> dict[str, Cvar]:
        """Mapping of cvar name to validated cvar model, in YAML order."""
        return self._model.cvars

    @property
    def rules(self) -> list[Rule]:
        """Cross-cvar rules in YAML order (Phase 3)."""
        return self._model.rules

    @property
    def not_configurable(self) -> dict[str, str]:
        """Name -> reason for cvars that cannot be set from a cfg."""
        return dict(self._model.not_configurable)

    def as_legacy_rules(self) -> list[dict[str, Any]]:
        """Rules as plain dicts, the shape ``core.rules`` evaluates.

        Mirrors ``as_legacy_dict``: the validator works on plain data
        so callers (tests, scripts) can hand-build rule lists without
        importing pydantic models.
        """
        return [rule.model_dump() for rule in self._model.rules]

    def __len__(self) -> int:
        return len(self._model.cvars)

    def __contains__(self, name: object) -> bool:
        return name in self._model.cvars

    def __getitem__(self, name: str) -> Cvar:
        return self._model.cvars[name]

    def as_legacy_dict(self) -> dict[str, dict[str, Any]]:
        """Render the database into the v0.1.0 inline ``CVARS`` shape.

        Used during M5 to keep the GUI and the smoke tests working
        unchanged while we swap out the data source. Once the GUI is
        repackaged in M9 and reads cvars directly via the typed
        accessors, this method can go.

        The shape per cvar:
            {
                "type":        "bool" | "int" | "float" | "string" | "enum"
                               | "bitmask",
                "default":     <typed default>,
                "range":       (lo, hi) for int/float / list[str] for enum / None,
                "category":    str,
                "description": str,
                "archive":     bool,
                "secret":      bool,
                "since_version": str | None,
                "deprecated":  bool,
                "release":     {"status", "missing_on", "reason"} | None
                               (0.8, see ReleaseNote),
                "options":     [{"value", "label"}, ...] for enum / None,
                "requires":    [{"cvar", "value", "message"}, ...],
                "inactive_value": value | None,
                "flags":       [{"value", "label"}, ...] for bitmask / None,
                "zero_label":  str | None (bitmask only),
                "allow_percent": bool (int only, else False),
                "allow_zero":  bool (int only, else False; 0.8: 0 = off
                               is valid next to ``range``),
                "format":      str | None (string only: duration /
                               duration_or_off / mod_file /
                               mod_file_or_empty / db_file_or_empty,
                               0.7/0.8/0.15 mod),
                "color_codes": bool (string only, else False; 0.10.2:
                               show a colour preview),
            }

        ``since_version``, ``deprecated``, ``options``, ``requires`` and
        ``inactive_value`` were added in Phase 3 (tooltips, requirement
        checks); older consumers ignore them. ``flags``, ``zero_label``
        and ``allow_percent`` came with the ETLegacy cvar import (0.6):
        for a bitmask ``range`` is ``(0, mask)`` so range-aware callers
        keep working, ``flags`` carries the labelled bits.
        """
        out: dict[str, dict[str, Any]] = {}
        for name, cvar in self._model.cvars.items():
            entry: dict[str, Any] = {
                "type": cvar.type,
                "default": cvar.default,
                "category": cvar.category,
                "description": cvar.description,
                "archive": cvar.archive,
                "secret": cvar.secret,
                # Phase 3: tooltip / listing metadata. Plain values (no
                # pydantic objects) so the dict stays JSON-friendly.
                "since_version": cvar.since_version,
                "deprecated": cvar.deprecated,
                # 0.8: release-build availability as a plain dict.
                "release": cvar.release.model_dump() if cvar.release else None,
                "options": None,
                # Phase 3 cross-cvar prerequisites, consumed by
                # ``core.rules`` (validator) and the GUI hint.
                "requires": [req.model_dump() for req in cvar.requires],
                "inactive_value": cvar.inactive_value,
                # Bitmask / percent extras (0.6); neutral values for
                # every other type so consumers can read them blindly.
                "flags": None,
                "zero_label": None,
                "allow_percent": False,
                "allow_zero": False,
                # String value format (0.7, admin cvars); None = free text.
                "format": None,
                # 0.10.2: ET colour codes in the value (GUI preview).
                "color_codes": False,
            }
            if isinstance(cvar, IntCvar):
                entry["range"] = cvar.range
                entry["allow_percent"] = cvar.allow_percent
                entry["allow_zero"] = cvar.allow_zero
            elif isinstance(cvar, FloatCvar):
                entry["range"] = cvar.range
            elif isinstance(cvar, StringCvar):
                entry["range"] = None
                entry["format"] = cvar.format
                entry["color_codes"] = cvar.color_codes
            elif isinstance(cvar, BitmaskCvar):
                # (0, mask): every legal value lies in it, so code that
                # only knows "int with range" still checks something
                # sensible; the exact bit check uses ``flags``.
                entry["range"] = (0, cvar.mask)
                entry["flags"] = [
                    {"value": flag.value, "label": flag.label}
                    for flag in cvar.flags
                ]
                entry["zero_label"] = cvar.zero_label
            elif isinstance(cvar, EnumCvar):
                # Legacy shape: `range` is the flat list of valid values
                # (no labels). Labels are richer info that v0.1.0 didn't
                # have; the GUI in M9+ will read ``cvar.options`` directly.
                entry["range"] = [opt.value for opt in cvar.options]
                # The labelled options feed the GUI tooltip, which shows
                # "value = label" per line.
                entry["options"] = [
                    {"value": opt.value, "label": opt.label}
                    for opt in cvar.options
                ]
            else:
                entry["range"] = None
            out[name] = entry
        return out


def load_cvar_database(path: Path) -> CvarDatabase:
    """Read *path* and return a validated ``CvarDatabase``.

    Raises:
        CvarDatabaseError: when the file is missing, unparseable as
            YAML, or fails schema validation. The original exception
            is chained via ``__cause__`` for debugging.
    """
    if not path.is_file():
        raise CvarDatabaseError(f"cvar database not found: {path}")

    try:
        raw = _yaml_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CvarDatabaseError(f"cvar database is not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise CvarDatabaseError(
            f"cvar database root must be a mapping, got {type(raw).__name__}"
        )

    try:
        model = CvarsFileV1.model_validate(raw)
    except ValidationError as exc:
        raise CvarDatabaseError(
            f"cvar database failed schema validation:\n{exc}"
        ) from exc

    return CvarDatabase(model)


# ---------------------------------------------------------------------------
# Convenience: locate the bundled cvars.yaml
# ---------------------------------------------------------------------------
def default_database_path() -> Path:
    """Path to the bundled ``data/cvars.yaml``.

    Resolves both the source/editable install case (file next to the
    package) and the PyInstaller bundle case (``sys._MEIPASS``
    extraction). The dispatch lives in
    ``vanguard_config_builder._resources``.
    """
    from .._resources import cvars_yaml_path
    return cvars_yaml_path()
