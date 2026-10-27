from __future__ import annotations


def normalize_name(name: str) -> str:
    """Return a case-insensitive key with collapsed internal whitespace."""
    return " ".join(name.split()).casefold()
