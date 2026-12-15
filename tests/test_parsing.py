from __future__ import annotations

from decimal import Decimal

from gmbscraper.parsing import (
    extract_lat_lng,
    extract_place_id,
    is_generic_search_heading,
    normalize_text,
    parse_decimal,
    parse_int,
    parse_review_count_label,
    place_feature_id,
)


def test_normalize_text_collapses_whitespace() -> None:
    assert normalize_text("  Acme   Plumbing \n Pty Ltd  ") == "Acme Plumbing Pty Ltd"
    assert normalize_text(None) == ""


def test_parse_decimal() -> None:
    assert parse_decimal("4.5 stars") == Decimal("4.5")
    assert parse_decimal("4,5") == Decimal("4.5")
    assert parse_decimal("no rating") is None


def test_parse_int() -> None:
    assert parse_int("1,234 reviews") == 1234
    assert parse_int("") is None


def test_parse_review_count_label() -> None:
    assert parse_review_count_label("1,234 reviews") == 1234
    assert parse_review_count_label("4.5 (87)") == 87
    assert parse_review_count_label("no reviews yet") is None


def test_extract_place_id_prefers_cid() -> None:
    assert extract_place_id("https://maps.google.com/?cid=12345") == "12345"
    assert extract_place_id("https://maps.google.com/maps/place/x/@0,0/data=!0x1:0x2") == "0x1:0x2"
    assert extract_place_id("https://maps.google.com/") == ""


def test_extract_lat_lng() -> None:
    lat, lng = extract_lat_lng("https://www.google.com/maps/place/x/@-33.87,151.21,15z")
    assert lat == Decimal("-33.87")
    assert lng == Decimal("151.21")
    assert extract_lat_lng("no coords here") == (None, None)


def test_is_generic_search_heading() -> None:
    assert is_generic_search_heading("Results")
    assert not is_generic_search_heading("Acme Plumbing")


def test_place_feature_id() -> None:
    url = "https://www.google.com/maps/place/x/data=!4m6!3m5!1s0x3922691029581c13:0x1B3FF9D4247B4509!8m2"
    assert place_feature_id(url) == "0x3922691029581c13:0x1b3ff9d4247b4509"
    assert place_feature_id("https://maps.google.com/?cid=1963562652097266953") == ""
