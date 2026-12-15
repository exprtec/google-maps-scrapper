from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, urlparse

CID_PATTERN = re.compile(r"[?&]cid=([0-9]+)")
PLACE_ID_PATTERN = re.compile(r"(0x[a-fA-F0-9]+:0x[a-fA-F0-9]+)")
LAT_LNG_PATTERN = re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)")
GENERIC_SEARCH_HEADINGS = frozenset({"results", "search results"})


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def parse_decimal(value: Any) -> Decimal | None:
    raw = normalize_text(value).replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", raw)
    if not match:
        return None
    try:
        return Decimal(match.group(0))
    except InvalidOperation:
        return None


def parse_int(value: Any) -> int | None:
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    return int(digits) if digits else None


def parse_review_count_label(value: Any) -> int | None:
    raw = normalize_text(value).lower()
    match = re.fullmatch(r"([0-9][0-9,]*)\s+reviews?", raw)
    if match:
        return parse_int(match.group(1))
    match = re.fullmatch(r"\d(?:\.\d)?\s+\(([0-9][0-9,]*)\)", raw)
    if match:
        return parse_int(match.group(1))
    match = re.search(r"\b([0-9][0-9,]*)\s+reviews?\b", raw)
    if match:
        return parse_int(match.group(1))
    return None


def extract_place_id(url: str) -> str:
    cid_match = CID_PATTERN.search(url or "")
    if cid_match:
        return cid_match.group(1)
    id_match = PLACE_ID_PATTERN.search(url or "")
    return id_match.group(1) if id_match else ""


def place_feature_id(url: str) -> str:
    """The `0x…:0x…` feature id Google uses for a place in Maps and Search URLs."""
    match = PLACE_ID_PATTERN.search(url or "")
    return match.group(1).lower() if match else ""


def extract_lat_lng(url: str) -> tuple[Decimal | None, Decimal | None]:
    match = LAT_LNG_PATTERN.search(url or "")
    if not match:
        return None, None
    return parse_decimal(match.group(1)), parse_decimal(match.group(2))


def unwrap_google_redirect(url: str) -> str:
    """The target of a google.com/url?q=... link; any other URL unchanged."""
    parsed = urlparse(url)
    if parsed.hostname and "google." in parsed.hostname and parsed.path == "/url":
        query = parse_qs(parsed.query)
        for key in ("q", "url"):
            if query.get(key):
                return query[key][0]
    return url


def is_generic_search_heading(value: str) -> bool:
    return normalize_text(value).lower() in GENERIC_SEARCH_HEADINGS
