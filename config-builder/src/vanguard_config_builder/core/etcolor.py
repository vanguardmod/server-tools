# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Split a text with Enemy Territory colour codes into coloured spans.

0.10.2, colour preview in the GUI. Python twin of the Go package
``internal/etcolor``; both follow the ETLegacy engine exactly:

* palette: ``g_color_table[32]`` in ``src/qcommon/q_math.c``;
* "is this a code": ``Q_IsColorString()`` in ``src/qcommon/q_shared.h``;
* index: ``ColorIndex(c) = (c - '0') & 31``;
* ``^*`` (COLOR_NULL) returns to the start colour (``SCR_DrawStringExt``).

Consequences pinned by the tests: ``^a`` == ``^A``, ``^q`` == ``^1``,
``^$`` == ``^D`` (light blue); ``^^`` is no code (one ``^`` is drawn and
the scan continues at the second); ``^`` before a space or at the end
is drawn. ``^`` + a non-ASCII character is a code in the engine, which
skips one byte and draws UTF-8 garbage; we take the colour from the
first UTF-8 byte and drop the whole character (cosmetic difference).
"""

from __future__ import annotations


def _rgb(r: float, g: float, b: float) -> str:
    """Float colour (as in q_math.c) -> "#rrggbb", rounded like Go."""
    return "#" + "".join(f"{int(c * 255 + 0.5):02x}" for c in (r, g, b))


#: g_color_table, index = ColorIndex(code character).
PALETTE: tuple[str, ...] = (
    _rgb(0.0, 0.0, 0.0), _rgb(1.0, 0.0, 0.0), _rgb(0.0, 1.0, 0.0), _rgb(1.0, 1.0, 0.0),
    _rgb(0.0, 0.0, 1.0), _rgb(0.0, 1.0, 1.0), _rgb(1.0, 0.0, 1.0), _rgb(1.0, 1.0, 1.0),
    _rgb(1.0, 0.5, 0.0), _rgb(0.5, 0.5, 0.5), _rgb(0.75, 0.75, 0.75), _rgb(0.75, 0.75, 0.75),
    _rgb(0.0, 0.5, 0.0), _rgb(0.5, 0.5, 0.0), _rgb(0.0, 0.0, 0.5), _rgb(0.5, 0.0, 0.0),
    _rgb(0.5, 0.25, 0.0), _rgb(1.0, 0.6, 0.1), _rgb(0.0, 0.5, 0.5), _rgb(0.5, 0.0, 0.5),
    _rgb(0.0, 0.5, 1.0), _rgb(0.5, 0.0, 1.0), _rgb(0.2, 0.6, 0.8), _rgb(0.8, 1.0, 0.8),
    _rgb(0.0, 0.4, 0.2), _rgb(1.0, 0.0, 0.2), _rgb(0.7, 0.1, 0.1), _rgb(0.6, 0.2, 0.0),
    _rgb(0.8, 0.6, 0.2), _rgb(0.6, 0.6, 0.2), _rgb(1.0, 1.0, 0.75), _rgb(1.0, 1.0, 0.5),
)

#: Start colour (and target of ``^*``): white, like console and chat.
DEFAULT = PALETTE[7]


def color_index(byte: int) -> int:
    """ColorIndex() of the engine on one byte value."""
    return (byte - ord("0")) & 31


def parse(text: str) -> list[tuple[str, str]]:
    """Return ``[(text, "#rrggbb"), ...]``; codes removed, equal colours merged."""
    data = text.encode("utf-8")
    out: list[tuple[str, str]] = []
    cur = DEFAULT
    buf = bytearray()

    def flush() -> None:
        if not buf:
            return
        piece = buf.decode("utf-8", errors="replace")
        if out and out[-1][1] == cur:
            out[-1] = (out[-1][0] + piece, cur)
        else:
            out.append((piece, cur))
        buf.clear()

    i = 0
    while i < len(data):
        b = data[i]
        nxt = data[i + 1] if i + 1 < len(data) else None
        # Q_IsColorString: "^" + a byte that is not "^", and either
        # non-ASCII (signed char < 0) or isgraph().
        if b == 0x5E and nxt is not None and nxt != 0x5E and (nxt >= 0x80 or 0x21 <= nxt <= 0x7E):
            new = DEFAULT if nxt == ord("*") else PALETTE[color_index(nxt)]
            if new != cur:
                flush()
                cur = new
            if nxt >= 0x80:
                # Skip the whole UTF-8 character (lead byte + continuations).
                j = i + 2
                while j < len(data) and 0x80 <= data[j] < 0xC0:
                    j += 1
                i = j
            else:
                i += 2
            continue
        buf.append(b)
        i += 1
    flush()
    return out


def strip(text: str) -> str:
    """The text without colour codes (what the game draws)."""
    return "".join(piece for piece, _ in parse(text))
