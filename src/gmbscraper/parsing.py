from __future__ import annotations

import re

FEATURE_ID_PATTERN = re.compile(r"(0x[a-fA-F0-9]+:0x[a-fA-F0-9]+)")


def place_feature_id(url: str) -> str:
    """The `0x…:0x…` feature id Google uses for a place in Maps and Search URLs."""
    match = FEATURE_ID_PATTERN.search(url or "")
    return match.group(1).lower() if match else ""
