from __future__ import annotations

from gmbscraper.parsing import place_feature_id


def test_place_feature_id_is_lowercased() -> None:
    url = "https://www.google.com/maps/place/Acme/data=!4m2!3m1!1s0x6D3B9415DE835667:0xBC1D16D2341DEA06"
    assert place_feature_id(url) == "0x6d3b9415de835667:0xbc1d16d2341dea06"
    assert place_feature_id("https://example.com") == ""
