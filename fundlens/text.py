"""Small text helpers shared by ingest and matching code."""

import re

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def name_key(name: str) -> str:
    """Normalize a scheme name for exact joins across data sources.

    Lowercases, spells out '&' as 'and', and collapses punctuation/whitespace runs to one
    space. Example: "HDFC Large & Mid-Cap Fund" -> "hdfc large and mid cap fund".
    """
    lowered = name.lower().replace("&", " and ")
    return " ".join(_NON_ALNUM.sub(" ", lowered).split())
