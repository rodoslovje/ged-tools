"""Slovenian collation shared by all tools.

Uses ICU (PyICU) instead of the C library's locale, whose sl_SI collation
differs between macOS and Linux (and may be missing altogether). ICU gives the
same order everywhere: c < č < d, s < š < t, z < ž, case and accents as
lower-level differences.

    from collation import sort_key
    names.sort(key=sort_key)
"""

import icu

_COLLATOR = icu.Collator.createInstance(icu.Locale("sl_SI"))


def sort_key(s: str | None) -> bytes:
    """Sort key for ``s`` under Slovenian collation (None sorts as "")."""
    return _COLLATOR.getSortKey(s or "")
