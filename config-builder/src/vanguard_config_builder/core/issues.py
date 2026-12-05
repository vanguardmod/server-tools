# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Validation issues with a severity (``error`` / ``warning``).

Up to v0.3.0 the validator returned plain strings and every caller
treated every string the same: ``validate`` and ``generate --strict``
exited 2 even for soft hints such as "g_warmup is ignored while
g_doWarmup=0". Server admins could not tell "this config is broken"
from "this config is unusual", and CI pipelines failed on hints.

Each issue now carries a severity:

``error``
    The config is broken: the engine/mod will reject, clamp or
    misinterpret a value, or a rule whose violation produces broken game
    behaviour fired (e.g. out-of-order falldamage thresholds make a
    damage band unreachable). Fails ``validate`` / ``generate``.
``warning``
    The config works but is probably not what the admin meant (unmet
    ``requires``, a deprecated cvar in use, a ``conflict`` rule, a cvar
    the database doesn't know). Printed, but does not fail unless
    ``--warnings-as-errors`` is given.

Design choice — ``Issue`` subclasses ``str``: every existing caller
(GUI, CLI, tests, third-party scripts) handles the validator result as
a list of strings (``"out of range" in issue``, ``issues == [...]``,
``"\\n".join(issues)``). Making the issue *be* its message keeps all of
that working unchanged, while new code reads ``issue.severity``. A
dataclass would have forced every caller to switch to ``issue.message``
at once for no gain.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from ..i18n import _

# The two severities. ``Literal`` so pydantic models (``cvars.yaml``
# rule ``severity:``) and type checkers share one definition.
Severity = Literal["error", "warning"]
SEVERITY_ERROR: Severity = "error"
SEVERITY_WARNING: Severity = "warning"
# Display/sort order: errors first, they are what blocks a deploy.
SEVERITIES: tuple[Severity, ...] = (SEVERITY_ERROR, SEVERITY_WARNING)


class Issue(str):
    """One validation finding: the human-readable message plus severity.

    Behaves exactly like the message string (equality, ``in``, joining,
    printing) — see the module docstring for why. ``str`` subclasses
    cannot declare non-empty ``__slots__``, so ``severity`` lives in the
    instance ``__dict__``; issues are few, the overhead is irrelevant.
    """

    severity: Severity

    def __new__(cls, message: str, severity: Severity = SEVERITY_ERROR) -> Issue:
        """Create an issue; *severity* defaults to ``error``.

        The default is ``error`` (not ``warning``) so an issue whose
        origin forgot to classify it fails loudly rather than slipping
        through CI as a mere hint.
        """
        if severity not in SEVERITIES:
            # Guard against typos in hand-built rule dicts; the YAML
            # loader already restricts the value via ``Severity``.
            raise ValueError(f"unknown severity {severity!r}, expected one of {SEVERITIES}")
        obj = super().__new__(cls, message)
        obj.severity = severity
        return obj

    def __getnewargs__(self) -> tuple[str, Severity]:  # type: ignore[override]
        """Keep ``copy``/``pickle`` from dropping the severity.

        ``str.__getnewargs__`` returns only the text, so a copied issue
        would be rebuilt with the default severity.
        """
        return (str(self), self.severity)

    def __repr__(self) -> str:
        """Show the severity in reprs (pytest diffs, debugging)."""
        return f"Issue({str(self)!r}, {self.severity!r})"

    @property
    def message(self) -> str:
        """The plain message text (a real ``str``, not an ``Issue``)."""
        return str(self)

    @property
    def is_error(self) -> bool:
        """Shorthand for ``severity == "error"``."""
        return self.severity == SEVERITY_ERROR

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form used by ``validate --format json``."""
        return {"severity": self.severity, "message": str(self)}


def severity_of(issue: str) -> Severity:
    """Severity of *issue*; plain strings count as ``error``.

    Lets the GUI/CLI render lists that may still contain bare strings
    (e.g. from third-party code calling the renderer directly) with the
    same fail-loud default as ``Issue``.
    """
    return getattr(issue, "severity", SEVERITY_ERROR)


# The helpers are named ``errors_only`` / ``warnings_only`` rather than
# ``errors`` / ``warnings`` so ``from .issues import ...`` can't shadow
# the stdlib ``warnings`` module in an importing file.
def errors_only(issues: Iterable[str]) -> list[str]:
    """The issues with severity ``error``, in their original order."""
    return [i for i in issues if severity_of(i) == SEVERITY_ERROR]


def warnings_only(issues: Iterable[str]) -> list[str]:
    """The issues with severity ``warning``, in their original order."""
    return [i for i in issues if severity_of(i) == SEVERITY_WARNING]


def sort_by_severity(issues: Iterable[str]) -> list[str]:
    """Errors first, then warnings; stable within each group.

    Stable so the per-group order still follows the config (the
    validator emits issues in config order).
    """
    return errors_only(issues) + warnings_only(issues)


def is_failure(issues: Iterable[str], warnings_as_errors: bool = False) -> bool:
    """Whether *issues* should fail a CLI run (exit 2).

    Args:
        issues: Validator output.
        warnings_as_errors: ``--warnings-as-errors`` — any issue fails.

    Returns:
        ``True`` if there is at least one error, or at least one issue
        of any severity when *warnings_as_errors* is set.
    """
    items = list(issues)
    if warnings_as_errors:
        return bool(items)
    return bool(errors_only(items))


def summarize(issues: Iterable[str]) -> str:
    """Count line such as ``"1 error, 2 warnings"`` (CLI + GUI status)."""
    items = list(issues)
    n_err = len(errors_only(items))
    n_warn = len(warnings_only(items))
    # Proper singular/plural: this text is shown to admins verbatim.
    # One template per plural form (English and German both have just
    # singular/plural), translated as whole phrases so German can use
    # "1 Fehler, 2 Warnungen".
    err = (_("{n} error") if n_err == 1 else _("{n} errors")).format(n=n_err)
    warn = (_("{n} warning") if n_warn == 1 else _("{n} warnings")).format(n=n_warn)
    return f"{err}, {warn}"
