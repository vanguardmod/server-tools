# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Read, check and write the admin levels file (``vg_adminlevels.cfg``).

The VanguardMod admin system (mod ``docs/ADMIN.md``) keeps its level
definitions in a plain text file in the mod's home directory: a version
line ``# vg_adminlevels 1`` and one ``[level]`` section per level with
the keys ``level``, ``name``, ``greeting``, ``letters`` and ``flags``.
This module is the config builder's model of that file, used by the
GUI's level editor and the ``admin-levels`` CLI subcommand.

Everything here mirrors the mod's own parser in
``src/game/g_vg_admin_core.c`` (``vg_AdminDB_ParseLine``,
``vg_Admin_ParseFlags``, ``vg_AdminDB_WriteLevels``) so that what the
builder accepts is exactly what the server will load:

* only a ``#`` at the start of a line is a comment (no inline comments:
  a greeting may contain ``#``);
* keys are case-insensitive, unknown keys and unknown sections are
  skipped (forward compatibility);
* ``letters`` is applied first, then ``flags``; ``*`` grants everything
  except ``immune`` and ``leveledit`` (mod v0.16.0); ``-`` (letters) /
  ``-name`` (flags) removes;
* a later section with the same ``level`` replaces the earlier one in
  the mod — here that is reported as an error, because it is never what
  the author meant.

What this module never touches: the admin **database**
(``vg_admin.db``, admins/bans/mutes/warnings). The server writes it on
every change; a tool writing it would race the server and lose data.

Pure Python, no Tk: the CLI and the tests use it headless.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..i18n import N_, _
from .issues import SEVERITY_ERROR, SEVERITY_WARNING, Issue

# ---------------------------------------------------------------------------
# Format constants (from g_vg_admin_core.h / docs/ADMIN.md)
# ---------------------------------------------------------------------------
# First line the mod writes; it marks the format version. The mod's
# parser treats it as a comment, so a file without it still loads —
# the builder only warns.
VERSION_LINE = "# vg_adminlevels 1"
# File name the mod uses when vg_adminlevels is unset or unsafe
# (VG_ADMIN_DEF_LEVELS in g_vg_admin.c).
DEFAULT_FILENAME = "vg_adminlevels.cfg"
# Limits of the mod's fixed-size buffers. Longer values are cut by the
# mod, so the builder reports them instead of letting text vanish.
MAX_LEVELS = 32               # VG_ADMIN_MAX_LEVELS
LEVEL_MAX = 999999            # VG_ADMIN_LEVEL_MAX (highest level number)
NAME_MAX = 39                 # VG_ADMIN_LEVELNAME_MAX - 1 (NUL)
GREETING_MAX = 127            # VG_ADMIN_GREETING_MAX - 1
FLAGS_MAX = 255               # VG_ADMIN_FLAGS_MAX - 1, letters and flags
# The mod reads a line into a 512-byte buffer (VG_ADMIN_LINE_MAX);
# anything after 511 characters is lost.
LINE_MAX = 511

# Permission names and letters, in the mod's order (vg_admin_perms[] in
# g_vg_admin_core.c; table "Permission names and letters" in
# docs/ADMIN.md). The order is also the order of the checkboxes in the
# GUI and of the names in a written ``flags`` line.
PERMISSIONS: tuple[tuple[str, str], ...] = (
    ("help", "h"),
    ("admintest", "a"),
    ("time", "t"),
    ("listplayers", "i"),
    ("kick", "k"),
    ("ban", "b"),
    ("permban", "P"),
    ("unban", "u"),
    ("showbans", "B"),
    ("mute", "m"),
    ("warn", "w"),
    ("put", "p"),
    ("spec999", "S"),
    ("setlevel", "s"),
    ("levlist", "l"),
    ("readconfig", "G"),
    ("lock", "K"),
    ("shuffle", "f"),
    ("swap", "W"),
    ("restart", "r"),
    ("map", "M"),
    ("nextmap", "n"),
    ("cancelvote", "c"),
    ("passvote", "V"),
    ("rename", "R"),
    # Admin phase 2 (vanguard#54): the mod appends them after "rename"
    # and before "immune", with letters that were still free (F finger,
    # sE en, A dmin chat, T ell the admins = report). A server older
    # than phase 2 reports these four as unknown tokens and ignores them.
    ("finger", "F"),
    ("seen", "E"),
    ("adminchat", "A"),
    ("report", "T"),
    # Mod v0.13.0 fun-mode commands (g_vg_fun_admin.c): appended after
    # "report", before "immune". Only "*" grants them by default; they
    # also need vg_fun 1 and vg_fun_tyranny 1 on the server.
    ("slap", "x"),
    ("fling", "y"),
    ("launch", "L"),
    ("throw", "o"),
    ("pip", "j"),
    ("pop", "O"),
    ("burn", "U"),
    ("lol", "D"),
    # Mod v0.14.0 (vanguard#90): Omni-bot control (!bot add/kick, bot
    # count, difficulty). Appended after the fun commands, before
    # "immune"; like them only "*" grants it by default (levels 4 and
    # 5), so the default levels below need no change. A pre-v0.14.0
    # server reports "bot" as an unknown token and ignores it.
    # Mod v0.14.0 (vanguard#92): weapon wars and insanity switches,
    # fun mode only; X = crossed swords, N = iNsanity. Same position as
    # in the mod's table (g_vg_admin_core.c: war, insanity, bot, immune),
    # so a written flags line lists the names in the mod's order. Only
    # "*" grants them by default; a pre-v0.14.0 server ignores them.
    ("war", "X"),
    ("insanity", "N"),
    ("bot", "I"),
    # Mod v0.16.0: server banners (!banner, admin menu BANNERS page;
    # d = display) and the level editor (!level, LEVELS page; C =
    # Configure levels). Same position as in the mod's table, before
    # "immune". "banner" is part of "*"; "leveledit" is NOT (like
    # immune: rewriting the permission table is the owner's decision),
    # so the mod's default gives it to level 5 only. A pre-v0.16.0
    # server reports both as unknown tokens and ignores them.
    ("banner", "d"),
    ("leveledit", "C"),
    ("immune", "!"),
)
PERMISSION_NAMES: tuple[str, ...] = tuple(name for name, _letter in PERMISSIONS)
# ``*`` grants everything except this one (so a broad grant can never
# make a level untouchable by accident, docs/ADMIN.md).
IMMUNE = "immune"
# Mod v0.16.0: ``*`` does not grant the level editor either
# (vg_Admin_PermInStar in g_vg_admin_core.c).
LEVELEDIT = "leveledit"
# Permissions ``*`` leaves out, in table order.
NOT_IN_STAR: tuple[str, ...] = (LEVELEDIT, IMMUNE)
_BY_NAME = {name.lower(): name for name in PERMISSION_NAMES}
# Letters are case-sensitive (b = ban, B = showbans).
_BY_LETTER = {letter: name for name, letter in PERMISSIONS}

# What each permission grants, shown next to its checkbox. N_() marks
# them for the German catalogue; the GUI translates them when shown.
PERMISSION_LABELS: dict[str, str] = {
    "help": N_("!help: list allowed commands"),
    "admintest": N_("!admintest: announce your level"),
    "time": N_("!time: server time"),
    "listplayers": N_("!listplayers: slots, levels, short ids"),
    "kick": N_("!kick a player"),
    "ban": N_("!ban with a duration"),
    "permban": N_("!ban without a duration (permanent)"),
    "unban": N_("!unban a local ban"),
    "showbans": N_("!showbans: list local bans"),
    "mute": N_("!mute / !unmute"),
    "warn": N_("!warn a player"),
    "put": N_("!put a player into a team"),
    "spec999": N_("!spec999: move 999-ping players to spectators"),
    "setlevel": N_("!setlevel: promote / demote players"),
    "levlist": N_("!levlist / !levinfo"),
    "readconfig": N_("!readconfig: reload levels and database"),
    "lock": N_("!lock / !unlock the teams"),
    "shuffle": N_("!shuffle the teams"),
    "swap": N_("!swap the teams"),
    "restart": N_("!restart the map"),
    "map": N_("!map: change the map"),
    "nextmap": N_("!nextmap: advance the rotation"),
    "cancelvote": N_("!cancelvote"),
    "passvote": N_("!passvote"),
    "rename": N_("!rename a player"),
    # Phase 2 rights; wording follows "Commands (phase 2)" in the mod's
    # docs/ADMIN.md. adminchat is also the right to *receive* reports.
    "finger": N_("!finger: level, aliases, warnings, mute and ban of a player"),
    "seen": N_("!seen: when a name was last on the server"),
    "adminchat": N_("!ac / /ac admin chat; also receives player reports"),
    "report": N_("!report a player to the online admins"),
    # v0.13.0 fun commands (fun mode + vg_fun_tyranny only).
    "slap": N_("!slap: a little damage and a push (fun mode)"),
    "fling": N_("!fling a player in a random direction (fun mode)"),
    "launch": N_("!launch a player into the air (fun mode)"),
    "throw": N_("!throw a player forward (fun mode)"),
    "pip": N_("!pip: harmless sparks at a player's feet (fun mode)"),
    "pop": N_("!pop: knock a player's helmet off (fun mode)"),
    "burn": N_("!burn: set a player on fire (fun mode)"),
    "lol": N_("!lol: a player drops live grenades (fun mode)"),
    # v0.14.0 (vanguard#90).
    # v0.14.0 (vanguard#92), fun mode only.
    "war": N_("!war: show or set the weapon war (fun mode)"),
    "insanity": N_("!insanity: list or switch the insanity features: instant spawn, unlimited ammo, cams, ... (fun mode)"),
    "bot": N_("!bot: Omni-bot control (add/kick bots, bot count, difficulty)"),
    # v0.16.0.
    "banner": N_("!banner: edit the rotating server banners (admin menu BANNERS page)"),
    "leveledit": N_("!level: edit the admin levels in game (admin menu LEVELS page; not part of *)"),
    "immune": N_("immune: only the console can target this level"),
}


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
@dataclass
class AdminLevel:
    """One ``[level]`` section, with the texts as written in the file.

    ``letters`` and ``flags`` are kept verbatim (not only the resolved
    permission set) so validating or re-writing a hand-made file does
    not silently rewrite the author's notation.
    """

    level: int
    name: str = ""
    greeting: str = ""
    letters: str = ""
    flags: str = ""
    # 1-based line of the ``[level]`` header in a parsed file; 0 for
    # levels made in the GUI. Only used to point messages at the line.
    line: int = field(default=0, compare=False)

    def permissions(self) -> set[str]:
        """The permission names this level grants (unknown tokens ignored)."""
        return resolve_permissions(self.letters, self.flags)[0]

    def set_permissions(self, perms: set[str]) -> None:
        """Replace letters/flags with a canonical ``flags`` line for *perms*.

        Used by the GUI checkboxes: whatever notation the level had, it
        is rewritten as permission names (unambiguous, see
        docs/ADMIN.md "Why two keys"); ``letters`` is cleared so the
        two keys cannot disagree.
        """
        self.letters = ""
        self.flags = canonical_flags(perms)


def default_levels() -> list[AdminLevel]:
    """The six levels the mod writes when the levels file is missing.

    Copied from ``vg_AdminDB_DefaultLevels`` (g_vg_admin_core.c) and the
    "Default levels" table in docs/ADMIN.md. Each level repeats the
    lower levels' flags instead of inheriting them, like the mod does:
    levels are independent in the format. Names and greetings stay
    English — they are what players read in game, and the mod's own
    defaults are English.
    """
    # Phase 2 (vanguard#54) template: "report" for everybody (a player
    # must be able to call an admin), "seen" from Regular on (only names
    # and a date), "finger" and "adminchat" from Moderator on (finger
    # shows warnings and aliases; adminchat also receives the reports).
    # Levels 3-5 grow only by what they inherit from Moderator. The
    # strings are the mod's own, token for token and in its order, so a
    # written default file matches the one the server writes.
    base = "help admintest time report"
    regular = base + " listplayers seen"
    moderator = regular + " kick mute warn put spec999 showbans finger adminchat"
    admin = (moderator + " ban unban lock shuffle swap restart map nextmap"
             " cancelvote passvote rename levlist")
    return [
        AdminLevel(0, "Guest", "", "", base),
        AdminLevel(1, "Regular", "", "", regular),
        AdminLevel(2, "Moderator", "^3Moderator ^7[n] ^3has connected", "", moderator),
        AdminLevel(3, "Admin", "^3Admin ^7[n] ^3has connected", "", admin),
        AdminLevel(4, "Senior Admin", "^3Senior Admin ^7[n] ^3has connected", "", "*"),
        # v0.16.0: the owner also gets the level editor (not part of *).
        AdminLevel(5, "Server Owner", "^3Server Owner ^7[n] ^3has connected", "", "* immune leveledit"),
    ]


# ---------------------------------------------------------------------------
# Permissions: letters + flags -> set (vg_Admin_ParseFlags)
# ---------------------------------------------------------------------------
def resolve_permissions(letters: str, flags: str) -> tuple[set[str], list[str]]:
    """Resolve the two permission keys like the mod does.

    Args:
        letters: the ``letters =`` text (one character per permission,
            ``*`` = all but immune and leveledit, everything after ``-``
            is removed).
        flags: the ``flags =`` text (names separated by blanks or
            commas, ``*`` = all but immune and leveledit, ``-name``
            removes).

    Returns:
        ``(permissions, unknown)``: the granted permission names and
        the tokens the mod would report as unknown and ignore.
    """
    perms: set[str] = set()
    unknown: list[str] = []
    all_but_immune = {n for n in PERMISSION_NAMES if n not in NOT_IN_STAR}

    # 1. letters, left to right. A '-' switches to "remove" for the
    #    rest of the string (the mod never switches back).
    grant = True
    for ch in letters or "":
        if ch in " \t":
            continue
        if ch == "-":
            grant = False
            continue
        if ch == "*":
            perms = perms | all_but_immune if grant else perms - all_but_immune
            continue
        name = _BY_LETTER.get(ch)
        if name is None:
            unknown.append(ch)
            continue
        if grant:
            perms.add(name)
        else:
            perms.discard(name)

    # 2. flags, left to right; names are case-insensitive in the mod
    #    (vg_admin_stricmp), separators are blanks, tabs and commas.
    for tok in re.split(r"[\s,]+", flags or ""):
        if not tok:
            continue
        grant = True
        name_tok = tok
        # "-name" removes; a lone "-" is an unknown token (as in the mod).
        if tok.startswith("-") and len(tok) > 1:
            grant = False
            name_tok = tok[1:]
        if name_tok == "*":
            perms = perms | all_but_immune if grant else perms - all_but_immune
            continue
        name = _BY_NAME.get(name_tok.lower())
        if name is None:
            unknown.append(tok)
            continue
        if grant:
            perms.add(name)
        else:
            perms.discard(name)
    return perms, unknown


def canonical_flags(perms: set[str]) -> str:
    """Shortest readable ``flags`` text that grants exactly *perms*.

    ``*`` when every permission ``*`` covers is granted (that is how
    the mod's own defaults spell levels 4 and 5), followed by the extras
    ``*`` leaves out (``leveledit``, ``immune``) in table order;
    otherwise the names in the table order, so diffs between two files
    stay small.
    """
    others = [n for n in PERMISSION_NAMES if n not in NOT_IN_STAR]
    if all(n in perms for n in others):
        return " ".join(["*"] + [n for n in PERMISSION_NAMES if n in NOT_IN_STAR and n in perms])
    return " ".join(n for n in PERMISSION_NAMES if n in perms)


def letters_of(perms: set[str]) -> str:
    """The letter string for *perms* (shown in the GUI for reference)."""
    return "".join(letter for name, letter in PERMISSIONS if name in perms)


def format_greeting(template: str, player: str, level_name: str) -> str:
    """Fill ``[n]`` (player name) and ``[l]`` (level name) like the mod.

    vg_Admin_FormatGreeting only knows these two placeholders; any other
    ``[x]`` stays as it is. Used for the GUI's greeting preview.
    """
    return re.sub(
        r"\[([nl])\]",
        lambda m: player if m.group(1) == "n" else level_name,
        template,
    )


# ---------------------------------------------------------------------------
# Parsing (vg_AdminDB_ParseLine for the [level] section)
# ---------------------------------------------------------------------------
@dataclass
class ParseResult:
    """Levels read from a file plus what the parser had to complain about."""

    levels: list[AdminLevel]
    issues: list[Issue]
    has_version_line: bool


# Characters the mod's sanitiser replaces in names and greetings
# (vg_Admin_Sanitize): they would end a quoted server command, separate
# console commands, or break info strings / log lines.
_SANITIZED = {'"': "'", ";": ",", "\\": "/"}


def parse_levels(text: str) -> ParseResult:
    """Parse the text of a levels file.

    Never raises on bad content: like the mod, a broken line is reported
    and skipped and the rest loads. Problems that make the mod drop a
    level (no valid ``level =``) are errors; things it silently skips
    (unknown keys/sections) are warnings.
    """
    levels: list[AdminLevel] = []
    issues: list[Issue] = []
    # State of the open [level] section (None = not in a level section).
    cur: AdminLevel | None = None
    cur_valid = False
    in_section = False   # inside any section (also unknown ones)
    first_line = ""

    def report(line_no: int, template: str, severity: str, **kw: object) -> None:
        # One template for the prefix with the translated message as a
        # value, instead of gluing two translated fragments together.
        issues.append(Issue(
            _("line {line}: {message}").format(line=line_no, message=_(template).format(**kw)),
            severity,
        ))

    def commit() -> None:
        # Close the open [level]; mirrors vg_admin_commit: without a
        # valid level number the record is dropped.
        nonlocal cur
        if cur is not None:
            if cur_valid:
                levels.append(cur)
            else:
                report(cur.line, N_("[level] without a valid 'level =' is dropped by the server"),
                       SEVERITY_ERROR)
        cur = None

    for line_no, raw in enumerate(text.splitlines(), start=1):
        if line_no == 1:
            first_line = raw.strip()
        if len(raw) > LINE_MAX:
            report(line_no, N_("line longer than {max} characters; the server cuts it"),
                   SEVERITY_ERROR, max=LINE_MAX)
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("["):
            commit()
            end = s.find("]")
            if end < 0:
                report(line_no, N_("broken section header"), SEVERITY_ERROR)
                in_section = False
                continue
            section = s[1:end].strip().lower()
            in_section = True
            if section == "level":
                cur = AdminLevel(level=0, line=line_no)
                cur_valid = False
            elif section in ("admin", "ban", "mute", "warn"):
                # Records of the admin *database* in the levels file:
                # the mod's parser would even load them, but they belong
                # in vg_admin.db, which the server manages.
                report(line_no, N_("[{section}] belongs in the admin database (vg_admin.db), "
                                   "not in the levels file"),
                       SEVERITY_WARNING, section=section)
            else:
                report(line_no, N_("unknown section [{section}] is ignored"),
                       SEVERITY_WARNING, section=section)
            continue
        if "=" not in s:
            report(line_no, N_("line without '=' is ignored"), SEVERITY_WARNING)
            continue
        if not in_section:
            report(line_no, N_("key outside of a section is ignored"), SEVERITY_WARNING)
            continue
        if cur is None:
            continue   # key of an unknown / database section
        key, value = s.split("=", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "level":
            if re.fullmatch(r"\d+", value) and int(value) <= LEVEL_MAX:
                cur.level = int(value)
                cur_valid = True
            else:
                report(line_no, N_("invalid level number '{value}' (0..{max})"),
                       SEVERITY_ERROR, value=value, max=LEVEL_MAX)
        elif key == "name":
            cur.name = value
        elif key == "greeting":
            cur.greeting = value
        elif key == "letters":
            cur.letters = value
        elif key == "flags":
            cur.flags = value
        else:
            report(line_no, N_("unknown key '{key}' is ignored"), SEVERITY_WARNING, key=key)
    commit()

    return ParseResult(levels, issues, first_line == VERSION_LINE)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_levels(levels: list[AdminLevel]) -> list[Issue]:
    """Check a level list for what the mod would reject, cut or ignore.

    Errors: duplicate level numbers, numbers out of range, more than 32
    levels, unknown permission tokens, texts longer than the mod's
    buffers. Warnings: characters the mod replaces, an empty name, no
    level 0 (everybody without an admin record is level 0; without a
    definition they have no commands at all).
    """
    issues: list[Issue] = []

    def where(lvl: AdminLevel) -> str:
        # "level 3" plus the file line when the level came from a file.
        if lvl.line:
            return _("level {level} (line {line})").format(level=lvl.level, line=lvl.line)
        return _("level {level}").format(level=lvl.level)

    def add(lvl: AdminLevel, template: str, severity: str, **kw: object) -> None:
        issues.append(Issue(
            # Pure punctuation around two translated parts: no template.
            f"{where(lvl)}: " + _(template).format(**kw),
            severity,
        ))

    if len(levels) > MAX_LEVELS:
        issues.append(Issue(
            _("{count} levels defined; the server loads at most {max}").format(
                count=len(levels), max=MAX_LEVELS),
            SEVERITY_ERROR,
        ))
    seen: dict[int, AdminLevel] = {}
    for lvl in levels:
        if not 0 <= lvl.level <= LEVEL_MAX:
            add(lvl, N_("level number must be between 0 and {max}"), SEVERITY_ERROR, max=LEVEL_MAX)
        if lvl.level in seen:
            add(lvl, N_("level number is used twice; the server keeps only the later one"),
                SEVERITY_ERROR)
        seen[lvl.level] = lvl
        if not lvl.name.strip():
            add(lvl, N_("level has no name (shown by !levlist and !admintest)"), SEVERITY_WARNING)
        for key, value, limit in (
            ("name", lvl.name, NAME_MAX),
            ("greeting", lvl.greeting, GREETING_MAX),
            ("letters", lvl.letters, FLAGS_MAX),
            ("flags", lvl.flags, FLAGS_MAX),
        ):
            if len(value) > limit:
                add(lvl, N_("{key} is longer than {max} characters; the server cuts it"),
                    SEVERITY_ERROR, key=key, max=limit)
        for key, value in (("name", lvl.name), ("greeting", lvl.greeting)):
            bad = sorted({c for c in value if c in _SANITIZED or ord(c) < 0x20 or ord(c) == 0x7F})
            if bad:
                add(lvl, N_("{key} contains characters the server replaces: {chars}"),
                    SEVERITY_WARNING, key=key, chars=" ".join(repr(c) for c in bad))
        _perms, unknown = resolve_permissions(lvl.letters, lvl.flags)
        if unknown:
            # An error even though the mod only ignores them: a typo in
            # a permission means the level does not get a right its
            # author meant to give (or keeps one meant to be removed).
            add(lvl, N_("unknown permission(s): {tokens}"), SEVERITY_ERROR,
                tokens=" ".join(unknown))
    if levels and 0 not in seen:
        issues.append(Issue(
            _("no level 0 defined: players without an admin record get no commands at all"),
            SEVERITY_WARNING,
        ))
    return issues


def check_file(text: str) -> tuple[list[AdminLevel], list[Issue]]:
    """Parse *text* and validate the result; parse issues come first."""
    result = parse_levels(text)
    issues = list(result.issues)
    if not result.has_version_line:
        issues.insert(0, Issue(
            _("first line is not '{line}' (the server still loads the file)").format(
                line=VERSION_LINE),
            SEVERITY_WARNING,
        ))
    issues.extend(validate_levels(result.levels))
    return result.levels, issues


# ---------------------------------------------------------------------------
# Writing (vg_AdminDB_WriteLevels)
# ---------------------------------------------------------------------------
def write_levels(levels: list[AdminLevel]) -> str:
    """Render *levels* in the mod's own file layout.

    Same header and ``key = value`` lines as the file the mod writes,
    levels sorted by number (the mod sorts on load too). English only:
    the file is read by the server and shared between communities,
    like the generated server.cfg.
    """
    out = [
        VERSION_LINE,
        "# VanguardMod admin levels (docs/ADMIN.md). Edit freely, then run",
        "# !readconfig or change the map. letters: one letter per permission;",
        "# flags: permission names. '*' = everything except immune and",
        "# leveledit, '-name' (or '-' before letters) removes. [n] in a",
        "# greeting is the player's name, [l] the level name. Permission",
        "# table: docs/ADMIN.md.",
        "# Written by the VanguardMod Config Builder.",
    ]
    for lvl in sorted(levels, key=lambda lv: lv.level):
        out += [
            "",
            "[level]",
            f"level = {lvl.level}",
            f"name = {lvl.name}",
            f"greeting = {lvl.greeting}",
            f"letters = {lvl.letters}",
            f"flags = {lvl.flags}",
        ]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Value formats of the admin cvars (used by core.validator)
# ---------------------------------------------------------------------------
# One duration group: digits + unit (s/m/h/d/w, case-insensitive).
_DURATION_RE = re.compile(r"(?:\d+[smhdwSMHDW])+")
# Upper bound of vg_Admin_ParseDuration (VG_ADMIN_DURATION_MAX, 10 years).
DURATION_MAX = 10 * 365 * 24 * 3600
_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def duration_seconds(value: str) -> int | None:
    """Seconds of a duration like ``1d`` / ``1h30m``; 0 for perm; None if invalid.

    Mirrors vg_Admin_ParseDuration: ``perm``, ``permanent`` and ``0``
    mean "never"; otherwise every group needs digits *and* a unit (a
    bare ``7`` is refused on purpose: minutes or days?), the total must
    be above 0 and at most 10 years.
    """
    v = value.strip() if isinstance(value, str) else str(value)
    if v.lower() in ("perm", "permanent") or v == "0":
        return 0
    if not _DURATION_RE.fullmatch(v):
        return None
    total = sum(int(n) * _UNIT[u.lower()] for n, u in re.findall(r"(\d+)([A-Za-z])", v))
    if total <= 0 or total > DURATION_MAX:
        return None
    return total


def history_duration_ok(value: str) -> bool:
    """Whether *value* is valid for ``vg_admin_historyexpire`` (0.8).

    Same duration syntax as :func:`duration_seconds` (``perm``/``0`` =
    keep forever), plus ``off`` = no name history at all. Mirrors the
    mod (admin phase 2, g_vg_admin.c): ``vg_Admin_HistoryOn`` compares
    the raw string with ``off`` case-insensitively (Q_stricmp, no
    trimming, so ``off`` must stand alone), everything else goes through
    vg_Admin_ParseDuration. An invalid value is not refused by the mod
    either: it silently keeps the history forever, which is exactly the
    kind of quiet fallback the validator exists to report.
    """
    v = value if isinstance(value, str) else str(value)
    if v.lower() == "off":
        return True
    return duration_seconds(v) is not None


# Extensions the engine refuses to write (it aborts the whole server,
# FS_CheckFilenameIsMutable), see vg_Admin_SafeFileName.
_BAD_EXT = (".pk3", ".so", ".dll", ".dylib", ".exe")


def db_file_name(name: str) -> bool:
    """Whether the mod accepts *name* for vg_progressdb (mod v0.15.0).

    Mirrors G_DB_ValidFileName (src/game/g_db.c): 4..63 characters of
    ``[A-Za-z0-9_.-]`` (MAX_QPATH 64 incl. the terminator), not starting
    with ``.``, no ``..``, ending in ``.db`` (any case). No ``/``: the
    file always lives directly in fs_homepath/<fs_game>/. The empty
    value is handled by the caller (it is legal: "no database").
    Lives here next to safe_file_name because both mirror a mod-side
    file-name guard and share the validator branch.
    """
    if not 4 <= len(name) <= 63:
        return False
    if name[0] == "." or ".." in name:
        return False
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        return False
    return name.lower().endswith(".db")


def safe_file_name(name: str) -> bool:
    """Whether the mod accepts *name* for vg_adminlevels/vg_admindb/vg_adminlog.

    Mirrors vg_Admin_SafeFileName: 1..63 characters of
    ``[A-Za-z0-9_./-]``, relative, no ``..``, not starting with ``.``,
    not ending with ``/``, no library/pk3 extension. An unsafe value
    makes the mod fall back to the default name (log: switch off).
    """
    if not 1 <= len(name) <= 63:
        return False
    if name[0] in "/." or ".." in name or name.endswith("/"):
        return False
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
        return False
    return not name.lower().endswith(_BAD_EXT)
