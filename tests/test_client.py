from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from gmbscraper import (
    GoogleMapsBlockedError,
    GoogleMapsClient,
    GoogleMapsFormatError,
    MapsView,
    google_maps_client,
)

FEATURE_ID = "0x6d3b9415de835667:0xbc1d16d2341dea06"
MAPS_URL = f"https://www.google.com/maps/place/Acme/data=!4m2!3m1!1s{FEATURE_ID}"


def place(feature_id: str, name: str) -> list:
    fields: list = [None] * 179
    fields[4] = [None] * 7 + [4.9, 22]
    fields[7] = ["https://acme.example/", "acme.example"]
    fields[9] = [None, None, -41.33, 173.18]
    fields[10] = feature_id
    fields[11] = name
    fields[13] = ["Auto upholsterer", "Manufacturer"]
    fields[39] = "44 Beach Road, Richmond 7020, New Zealand"
    fields[178] = [["+64 3 544 6352"]]
    return fields


def review(review_id: str, published_ms: int) -> list:
    fields: list = [None] * 28
    fields[1] = 5
    fields[2] = ["a year ago", None, str(published_ms)]
    fields[3] = ["Rebecca"]
    fields[5] = review_id
    fields[27] = "Great awning.<br>Thanks &amp; well done"
    return fields


def answer(body: object) -> httpx.Response:
    return httpx.Response(200, text=")]}'\n" + json.dumps(body))


def client(handler) -> GoogleMapsClient:
    return GoogleMapsClient(
        httpx.Client(transport=httpx.MockTransport(handler)), language="en", retry_delay=0
    )


def answers(*responses: httpx.Response | Exception):
    """A handler giving these answers in turn, and the requests it got."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        given = responses[len(requests) - 1]
        if isinstance(given, Exception):
            raise given
        return given

    return handler, requests


def test_search_reads_a_single_place_answer() -> None:
    body = [["Acme 44 Beach Road", [[*[None] * 14, place(FEATURE_ID.upper(), "Acme")]]]]
    [found] = client(lambda request: answer(body)).search("Acme 44 Beach Road")
    assert (found.name, found.category, found.phone) == (
        "Acme",
        "Auto upholsterer",
        "+64 3 544 6352",
    )
    assert (found.rating, found.review_count) == (Decimal("4.9"), 22)
    assert (found.website, found.place_id) == ("https://acme.example/", FEATURE_ID)
    assert found.address == "44 Beach Road, Richmond 7020, New Zealand"
    assert (found.lat, found.lng) == (Decimal("-41.33"), Decimal("173.18"))
    assert FEATURE_ID in found.maps_url


def test_search_reads_a_list_answer_in_order_up_to_the_limit() -> None:
    body: list = [["plumber Taupo", []], *[None] * 64]
    body[64] = [[None, place(f"0x1:0x{n}", f"Place {n}")] for n in range(4)]
    found = client(lambda request: answer(body)).search("plumber Taupo", limit=3)
    assert [p.name for p in found] == ["Place 0", "Place 1", "Place 2"]


def test_search_reads_a_list_answer_without_entries() -> None:
    body: list = [
        ["North Yorkshire Council Bainbridge, Leyburn, DL8 3HF", None, None, 1],
        *[None] * 64,
    ]
    body[64] = [
        [None, place("0x1:0x1", "Bainbridge")],
        [None, place("0x1:0x2", "Richmondshire District Council")],
    ]
    found = client(lambda request: answer(body)).search(body[0][0])
    assert [p.name for p in found] == ["Bainbridge", "Richmondshire District Council"]


def test_search_escapes_the_query_inside_its_field_mask() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(parse_qs(urlparse(str(request.url)).query))
        return answer([["Fix*It Now!", []]])

    assert client(handler).search("Fix*It Now!") == []
    assert seen["q"] == ["Fix*It Now!"]
    assert seen["pb"][0].startswith("!1sFix*2AIt Now*21!7i20")


def test_reviews_pages_until_a_known_review() -> None:
    pages = {
        None: ([review("r1", 1740968132601), review("r2", 1730968132601)], "next"),
        "next": ([review("r3", 1720968132601), review("r4", 1710968132601)], "after"),
    }
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        token = json.loads(parse_qs(urlparse(str(request.url)).query)["reqpld"][0])[1][9][19]
        requested.append(token)
        rows, next_token = pages[token]
        return answer([None, [*[None] * 10, [None, None, rows, None, None, None, next_token]]])

    reviews = client(handler).reviews(MAPS_URL, known_ids={"r3"})
    assert [r.external_id for r in reviews] == ["r1", "r2"]
    assert requested == [None, "next"]
    first = reviews[0]
    assert first.text == "Great awning.\nThanks & well done"
    assert first.published_at == datetime(2025, 3, 3, 2, 15, 32, 601000, tzinfo=UTC)


def test_reviews_of_a_place_without_any() -> None:
    body = [None, [*[None] * 10, [None, None, None, None, None, None, "token"]]]
    assert client(lambda request: answer(body)).reviews(MAPS_URL) == []


def test_reviews_need_a_feature_id() -> None:
    with pytest.raises(ValueError):
        client(lambda request: answer([])).reviews("https://maps.google.com/?cid=1")


def test_a_refused_request_is_blocked() -> None:
    with pytest.raises(GoogleMapsBlockedError):
        client(lambda request: httpx.Response(429)).search("x")
    sorry = httpx.Response(302, headers={"location": "https://www.google.com/sorry/index"})
    with pytest.raises(GoogleMapsBlockedError):
        client(lambda request: sorry).search("x")


def test_an_unknown_answer_is_a_format_change() -> None:
    with pytest.raises(GoogleMapsFormatError):
        client(lambda request: httpx.Response(200, text="<html>")).search("x")
    with pytest.raises(GoogleMapsFormatError):
        client(lambda request: answer([None])).search("x")
    with pytest.raises(GoogleMapsFormatError):
        client(lambda request: answer([None, []])).reviews(MAPS_URL)
    row = review("r1", 1740968132601)
    row[5] = None
    page = [None, [*[None] * 10, [None, None, [row]]]]
    with pytest.raises(GoogleMapsFormatError):
        client(lambda request: answer(page)).reviews(MAPS_URL)


def test_search_limit_is_one_page() -> None:
    with pytest.raises(ValueError):
        client(lambda request: answer([])).search("x", limit=21)


EMPTY_SEARCH = [["x", []]]


@pytest.mark.parametrize(
    "odd",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(503),
        httpx.ConnectError("reset"),
    ],
)
def test_one_odd_answer_is_tried_again(odd) -> None:
    handler, requests = answers(odd, answer(EMPTY_SEARCH))
    assert client(handler).search("x") == []
    assert len(requests) == 2


def test_an_odd_answer_every_try_is_a_format_change() -> None:
    handler, requests = answers(*[httpx.Response(200, text="<html>")] * 3)
    with pytest.raises(GoogleMapsFormatError):
        client(handler).search("x")
    assert len(requests) == 3


def test_a_refusal_is_not_tried_again() -> None:
    handler, requests = answers(httpx.Response(429), answer(EMPTY_SEARCH))
    with pytest.raises(GoogleMapsBlockedError):
        client(handler).search("x")
    assert len(requests) == 1


def located_place(feature_id: str, lat: float, lng: float) -> list:
    fields = place(feature_id, feature_id)
    fields[9] = [None, None, lat, lng]
    return fields


def list_answer(places: list) -> httpx.Response:
    body: list = [["x", []], *[None] * 63, [[None, p] for p in places]]
    return answer(body)


def pb_value(request: httpx.Request, key: str) -> str | None:
    pb = parse_qs(urlparse(str(request.url)).query)["pb"][0]
    _, found, rest = pb.partition(f"!{key}")
    return rest.split("!", 1)[0] if found else None


def test_locate_reads_the_pin_and_framing() -> None:
    pin = [*[None] * 14, located_place("0x1:0x2", -43.1576, 172.7301)]
    body = [["Amberley", [pin]], [[46571.9, 172.747, -43.1518], [0, 0, 0], [1024, 768], 13.1]]
    view = client(lambda request: answer(body)).locate("Amberley, Canterbury, NZ")
    assert (view.lat, view.lng, view.zoom) == (-43.1576, 172.7301, 13)


def test_locate_without_a_pin_is_none() -> None:
    body = [["Kindred, FL, US", [[]]], [[3611499.2, -81.375, 27.876], [0, 0, 0], [1024, 768], 13.1]]
    assert client(lambda request: answer(body)).locate("Kindred, FL, US") is None


@pytest.mark.parametrize("frame", [None, [0, 172.7, -43.1], ["x", 172.7, -43.1]])
def test_locate_without_a_framing_is_a_format_change(frame) -> None:
    with pytest.raises(GoogleMapsFormatError):
        client(lambda request: answer([["x", []], [frame]])).locate("Nowhere")


def test_a_view_is_searched_at_the_camera_distance_google_frames_it_at() -> None:
    view = MapsView(lat=-33.9, lng=151.2, zoom=13)
    assert MapsView.framed(view.lat, view.lng, view.camera_distance) == view


def test_search_area_keeps_places_inside_a_quiet_area_in_one_request() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        lat, lng = float(pb_value(request, "3d")), float(pb_value(request, "2d"))
        here = located_place(f"0x{len(requests)}:0x1", lat, lng)
        shared = located_place("0xa:0xb", -33.9, 151.2)
        far = located_place("0xf:0xf", lat + 5, lng + 5)
        return list_answer([here, shared, far])

    found = client(handler).search_area("plumber", MapsView(lat=-33.9, lng=151.2, zoom=13))
    assert len(requests) == 1
    assert pb_value(requests[0], "8i") is None
    assert {p.place_id for p in found} == {"0x1:0x1", "0xa:0xb"}


def test_search_area_pages_and_splits_a_full_window_up_to_the_caps() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        lat, lng = float(pb_value(request, "3d")), float(pb_value(request, "2d"))
        offset = int(pb_value(request, "8i") or 0)
        return list_answer(
            [located_place(f"0x{lat}{lng}{offset}{i}:0x1", lat, lng) for i in range(20)]
        )

    client(handler).search_area("plumber", MapsView(lat=-33.9, lng=151.2, zoom=12))
    assert len(requests) == (1 + 4 + 16 + 64) * 10
    assert [int(pb_value(r, "8i") or 0) for r in requests[:10]] == list(range(0, 200, 20))


def own_then_padding(area: MapsView, own_per_page: list[int]):
    """The area's pages: so many of its own places, the rest outside it; its quarters answer empty."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        page = int(pb_value(request, "8i") or 0) // 20
        if int(pb_value(request, "1d") or 0) != area.camera_distance or page >= len(own_per_page):
            return list_answer([])
        own = own_per_page[page]
        return list_answer(
            [located_place(f"0x{page}{i}:0x1", area.lat, area.lng) for i in range(own)]
            + [located_place(f"0x{page}{i}:0x2", area.lat + 5, area.lng) for i in range(20 - own)]
        )

    return handler, requests


@pytest.mark.parametrize(
    ("own_per_page", "requests_made"),
    [([20, 3], 2 + 4), ([15, 5, 20], 2 + 4), ([5, 20], 1)],
    ids=["list ends early", "padded", "quiet"],
)
def test_search_area_splits_a_window_listing_a_page_of_its_own(own_per_page, requests_made) -> None:
    area = MapsView(lat=-33.9, lng=151.2, zoom=12)
    handler, requests = own_then_padding(area, own_per_page)
    client(handler).search_area("plumber", area)
    assert len(requests) == requests_made


def test_the_client_keeps_no_cookies() -> None:
    request = httpx.Request("GET", "https://www.google.com/search")
    response = httpx.Response(
        200, headers={"set-cookie": "NID=1; Domain=.google.com; Path=/"}, request=request
    )
    with google_maps_client() as maps:
        maps._http.cookies.extract_cookies(response)
        assert not maps._http.cookies


def test_a_view_holds_what_its_half_span_reaches() -> None:
    view = MapsView(-33.87, 151.21, 12)
    half_lat, half_lng = view.half_span
    assert view.contains(view.lat + half_lat * 0.999, view.lng - half_lng * 0.999)
    assert not view.contains(view.lat + half_lat * 1.001, view.lng)
