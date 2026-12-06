# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 wahke
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
"""Find cvars by name, description or label (0.9.1, "Find cvar" / Ctrl+F).

Why this exists: the owner could not find ``vg_fun_tyranny`` in 0.9.0.
The cvar was never hidden — it sits on the "Fun Mode" page — but that
page holds 199 cvars in catalogue order, and the tyranny switch is the
~140th of them, roughly 8000 px (a dozen screen heights) down a single
scroll area. An admin looking for "the admin fun commands" also tends
to look on the "Server Admin" page first. A long list with no way to
search is not "discoverable", so the GUI gets a search that looks at
every category at once and jumps straight to the row.

The matcher is kept here, display-free, so the headless test suite can
pin it down (tkinter is stubbed there) and so the planned Go rewrite
has one small, documented reference to copy.

Matching rules (all case-insensitive, whitespace-separated terms must
*all* occur somewhere in the cvar's searchable text — "fun slap" finds
the slap cvars, not every cvar containing "fun"):

* the cvar name,
* its English description and, when the German catalogue has one, the
  German description — both languages always, whatever the UI language
  is, because admins often know the English cvar wording from forums,
* the labels a row shows: enum options, bitmask flag labels, the
  ``zero_label``, and the (English + German) category label.

Ranking: name hits first (exact name, then name prefix, then name
substring), then everything else, each group in catalogue order. That
keeps "tyranny" → ``vg_fun_tyranny`` as the very first result.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

# Rank buckets; lower sorts first. Named so tests and readers can see
# the order without decoding magic numbers.
RANK_EXACT_NAME = 0
RANK_NAME_PREFIX = 1
RANK_NAME_SUBSTRING = 2
RANK_TEXT = 3


def searchable_texts(
    name: str,
    meta: Mapping[str, Any],
    catalogue: Mapping[str, str],
    category_labels: Mapping[str, str] | None = None,
) -> list[str]:
    """Every text of one cvar the search looks at, English and German.

    Args:
        name: The cvar name.
        meta: Its catalogue entry (``CVARS[name]``).
        catalogue: English -> German messages (``i18n.load_catalogue
            ("de")``); an empty mapping simply means "English only".
        category_labels: Category id -> English label, so a search for
            "Fun Mode" or "Spaßmodus" also lists the cvars of that page.

    Returns:
        Plain strings (not lower-cased; the caller folds them).
    """
    english: list[str] = [str(meta.get("description") or "")]
    rng = meta.get("range")
    if meta.get("type") == "enum" and isinstance(rng, list):
        # Enum options are shown verbatim in the combobox.
        english.extend(str(option) for option in rng)
    for flag in meta.get("flags") or []:
        label = flag.get("label") if isinstance(flag, Mapping) else None
        if label:
            english.append(str(label))
    if meta.get("zero_label"):
        english.append(str(meta["zero_label"]))
    if category_labels:
        cat_label = category_labels.get(str(meta.get("category", "")))
        if cat_label:
            english.append(cat_label)
    texts = [name, *english]
    # German twin of every English text that has one; unknown texts
    # (a user-edited cvars.yaml) just stay English-only.
    texts.extend(catalogue[t] for t in english if t and t in catalogue)
    return texts


def search_cvars(
    query: str,
    cvars: Mapping[str, Mapping[str, Any]],
    catalogue: Mapping[str, str] | None = None,
    categories: Iterable[tuple[str, str]] | None = None,
) -> list[str]:
    """Names of the cvars matching *query*, best matches first.

    Args:
        query: What the admin typed. Empty / blank -> no results (the
            dialog shows nothing rather than all ~600 cvars).
        cvars: The cvar table (``CVARS``), in catalogue order.
        catalogue: English -> German messages; ``None`` = English only.
        categories: ``CATEGORIES`` (id, English label) pairs, so the
            category label is searchable too.

    Returns:
        Matching cvar names, ranked as described in the module docstring.
    """
    terms = query.casefold().split()
    if not terms:
        return []
    catalogue = catalogue or {}
    cat_labels = dict(categories or [])
    hits: list[tuple[int, int, str]] = []
    for order, (name, meta) in enumerate(cvars.items()):
        haystack = "\n".join(searchable_texts(name, meta, catalogue, cat_labels)).casefold()
        if not all(term in haystack for term in terms):
            continue
        folded = name.casefold()
        # The name rank only looks at the first term: with "fun slap"
        # the admin is clearly not typing a cvar name.
        first = terms[0]
        if len(terms) == 1 and folded == first:
            rank = RANK_EXACT_NAME
        elif folded.startswith(first):
            rank = RANK_NAME_PREFIX
        elif first in folded:
            rank = RANK_NAME_SUBSTRING
        else:
            rank = RANK_TEXT
        hits.append((rank, order, name))
    hits.sort()
    return [name for _rank, _order, name in hits]
