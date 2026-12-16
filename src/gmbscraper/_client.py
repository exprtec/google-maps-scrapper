"""Google Maps search and reviews over plain HTTP, read from the JSON Maps' own web app fetches."""

from __future__ import annotations

import html
import json
import math
import time
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import quote_plus

import httpx

from gmbscraper.models import MapsReview, MapsView, PlaceProfile
from gmbscraper.parsing import place_feature_id

SEARCH_URL = "https://www.google.com/search"
REVIEWS_URL = (
    "https://www.google.com/httpservice/web/PrivateLocalSearchUiDataService/GetLocalBoqProxy"
)
SEARCH_PAGE_SIZE = 20
# Google now and then drops a connection, errs, or answers oddly once; a refusal is never tried again.
TRIES = 3
# The fields Maps' web app asks a search for; without them Google returns ids but no details.
SEARCH_FIELDS = (
    f"!7i{SEARCH_PAGE_SIZE}!10b1!12m57!1m5!18b1!30b1!31m1!1b1!34e1!2m4!5m1!6e2!20e3!39b1!6m26!32i1!49b1!63m0!66b1"
    "!85b1!114b1!149b1!206b1!209b1!212b1!215b1!216b1!222b1!223b1!235b1!253b1!262b1!266b1!270b1"
    "!273b1!281b1!294b1!300b1!301b1!317b1!327m0!10b1!12b1!13b1!14b1!16b1!17m1!3e1!20m3!5e2!6b1"
    "!14b1!46m1!1b0!96b1!97m1!2b1!99b1!105m1!1b1!19m4!2m3!1i360!2i120!4i8!20m57!2m2!1i203!2i100"
    "!3m2!2i4!5b1!6m6!1m2!1i86!2i86!1m2!1i408!2i240!7m33!1m3!1e1!2b0!3e3!1m3!1e2!2b1!3e2!1m3!1e2"
    "!2b0!3e3!1m3!1e8!2b0!3e3!1m3!1e10!2b0!3e3!1m3!1e10!2b1!3e2!1m3!1e10!2b0!3e4!1m3!1e9!2b1!3e2"
    "!2b1!9b0!15m8!1m7!1m2!1m1!1e2!2m2!1i195!2i195!3i20!24m108!1m25!13m9!2b1!3b1!4b1!6i1!8b1!9b1"
    "!14b1!20b1!25b1!18m14!3b1!4b1!5b1!6b1!13b1!14b1!17b1!21b1!22b1!32b1!33m1!1b1!34b1!36e2!10m1"
    "!8e3!11m1!3e1!17b1!20m2!1e3!1e6!24b1!25b1!26b1!27b1!29b1!30m1!2b1!36b1!37b1!39m3!2m2!2i1!3i1"
    "!43b1!52b1!54m1!1b1!55b1!56m1!1b1!61m2!1m1!1e1!65m5!3m4!1m3!1m2!1i224!2i298!72m22!1m8!2b1"
    "!5b1!7b1!12m4!1b1!2b1!4m1!1e1!4b1!8m10!1m6!4m1!1e1!4m1!1e3!4m1!1e4"
    "!3sother_user_google_review_posts__and__hotel_and_vr_partner_review_posts!6m1!1e1!9b1!89b1"
    "!90m2!1m1!1e2!98m4!1b1!2b1!3b1!6b0!103b1!113b1!114m3!1b1!2m1!1b1!117b1!122m1!1b1!126b1!127b1"
    "!128m1!1b1!26m4!2m3!1i80!2i92!4i8!30m28!1m6!1m2!1i0!2i0!2m2!1i530!2i768!1m6!1m2!1i974!2i0"
    "!2m2!1i1024!2i768!1m6!1m2!1i0!2i0!2m2!1i1024!2i20!1m6!1m2!1i0!2i748!2m2!1i1024!2i768!34m19"
    "!2b1!3b1!4b1!6b1!8m6!1b1!3b1!4b1!5b1!6b1!7b1!9b1!12b1!14b1!20b1!23b1!25b1!26b1!31b1!37m1"
    "!1e81!42b1!49m10!3b1!6m2!1b1!2b1!7m2!1e3!2b1!8b1!9b1!10e2!50m3!2e2!3m1!3b1!61b1!67m3!7b1"
    "!10b1!14b1!69i807!77b1"
)
# An area is read as a 1366x900 map window at its zoom, the frame the browser scraper stored zooms in.
WINDOW_WIDTH, WINDOW_HEIGHT = 1366, 900
EQUATOR_METRES_PER_PIXEL_AT_ZOOM_0 = 156543.03392
# Measured on 38 places: that window frames a place this many zoom levels closer than Google's framing distance.
FRAMING_ZOOM_OFFSET = 1.89
# A window whose results are still inside it after this many pages holds more than Google lists; it splits.
WINDOW_PAGES = 10
MAX_SPLITS = 3
# The most reviews Google serves a page.
REVIEWS_PAGE_SIZE = 60
REVIEWS_NEWEST_FIRST = 2
XSSI_PREFIX = ")]}'"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)


class GoogleMapsBlockedError(RuntimeError):
    """Google refused the request: it is throttling this IP."""


class GoogleMapsFormatError(RuntimeError):
    """Google answered in a shape this package doesn't read: its format changed."""


class GoogleMapsClient:
    def __init__(self, http: httpx.Client, *, language: str, retry_delay: float = 2.0) -> None:
        self._http = http
        self._language = language
        self._retry_delay = retry_delay

    def search(self, query: str, *, limit: int = SEARCH_PAGE_SIZE) -> list[PlaceProfile]:
        """The first `limit` places Google Maps lists for the query, in its order."""
        if not 1 <= limit <= SEARCH_PAGE_SIZE:
            raise ValueError(f"limit must be 1 to {SEARCH_PAGE_SIZE}, not {limit}")
        return parse_search(self._search(query, ""))[:limit]

    def locate(self, query: str) -> MapsView | None:
        """Where Google Maps puts a place such as "Amberley, Canterbury, NZ", at the zoom it frames it."""
        data = self._search(query, "")
        frame = _at(data, 1, 0)
        if not (
            isinstance(frame, list)
            and len(frame) == 3
            and all(isinstance(v, int | float) for v in frame)
        ):
            return None
        distance, lng, lat = frame
        pin = _at(data, 0, 1, 0, 14, 9)
        if _at(pin, 2) is not None and _at(pin, 3) is not None:
            lat, lng = pin[2], pin[3]
        metres_per_pixel = EQUATOR_METRES_PER_PIXEL_AT_ZOOM_0 * math.cos(math.radians(lat))
        zoom = math.log2(metres_per_pixel * WINDOW_HEIGHT / distance) + FRAMING_ZOOM_OFFSET
        return MapsView(lat=lat, lng=lng, zoom=round(zoom))

    def search_area(self, query: str, area: MapsView) -> list[PlaceProfile]:
        """Every place Google Maps lists for the query in the area; a place name in it ranks the whole region."""
        found: dict[str, PlaceProfile] = {}
        self._search_window(query, area, found, splits=0)
        return list(found.values())

    def _search_window(
        self, query: str, window: MapsView, found: dict[str, PlaceProfile], *, splits: int
    ) -> None:
        half_lat, half_lng, height = _window_span(window)
        located = f"!4m12!1m3!1d{height}!2d{window.lng}!3d{window.lat}!2m3!1f0!2f0!3f0"
        located += f"!3m2!1i{WINDOW_WIDTH}!2i{WINDOW_HEIGHT}!4f13.1"
        full = True
        for page in range(WINDOW_PAGES):
            places = parse_search(self._search(query, located, offset=page * SEARCH_PAGE_SIZE))
            inside = [
                place
                for place in places
                if place.lat is not None
                and place.lng is not None
                and abs(float(place.lat) - window.lat) <= half_lat
                and abs(float(place.lng) - window.lng) <= half_lng
            ]
            for place in inside:
                found.setdefault(place.place_id, place)
            # Past the window's own places Google pads a page with ones further out.
            if len(places) < SEARCH_PAGE_SIZE or len(inside) < len(places) / 2:
                full = False
                break
        # A window always splits once: Google lists a quarter's places it leaves out of the whole.
        if splits == 0 or (full and splits < MAX_SPLITS):
            for lat_side in (-1, 1):
                for lng_side in (-1, 1):
                    quarter = MapsView(
                        lat=window.lat + lat_side * half_lat / 2,
                        lng=window.lng + lng_side * half_lng / 2,
                        zoom=window.zoom + 1,
                    )
                    self._search_window(query, quarter, found, splits=splits + 1)

    def _search(self, query: str, located: str, *, offset: int = 0) -> Any:
        # In a pb field `*` escapes, so `!` and `*` in the query are written as their escapes.
        escaped = query.replace("*", "*2A").replace("!", "*21")
        fields = SEARCH_FIELDS.replace(
            f"!7i{SEARCH_PAGE_SIZE}", f"!7i{SEARCH_PAGE_SIZE}!8i{offset}", 1
        )
        return self._get(
            SEARCH_URL,
            {
                "tbm": "map",
                "hl": self._language,
                "q": query,
                "pb": f"!1s{escaped}{located}{fields}",
            },
        )

    def reviews(
        self,
        maps_url: str,
        *,
        known_ids: Collection[str] = (),
        max_reviews: int | None = None,
    ) -> list[MapsReview]:
        """A place's reviews newest first, up to the first one in `known_ids`."""
        feature_id = place_feature_id(maps_url)
        if not feature_id:
            raise ValueError(f"no place feature id in {maps_url!r}")
        reviews: list[MapsReview] = []
        token = None
        while max_reviews is None or len(reviews) < max_reviews:
            data = self._get(
                REVIEWS_URL,
                {"hl": self._language, "reqpld": _reviews_request(feature_id, token)},
            )
            page, token = parse_reviews_page(data)
            for review in page:
                if review.external_id in known_ids:
                    return reviews[:max_reviews]
                reviews.append(review)
            # A place without reviews still answers with a next-page token.
            if not page or not token:
                break
        return reviews[:max_reviews]

    def _get(self, url: str, params: dict[str, str]) -> Any:
        for attempt in range(TRIES):
            last = attempt == TRIES - 1
            try:
                response = self._http.get(url, params=params)
            except httpx.TransportError:
                if last:
                    raise
            else:
                status = response.status_code
                if status in (403, 429) or "/sorry/" in response.headers.get("location", ""):
                    raise GoogleMapsBlockedError(f"Google refused {url} with {status}")
                if status < 500:
                    response.raise_for_status()
                    if response.text.startswith(XSSI_PREFIX):
                        return json.loads(response.text[len(XSSI_PREFIX) :])
                    if last:
                        raise GoogleMapsFormatError(f"{url} answered without its JSON prefix")
                elif last:
                    response.raise_for_status()
            time.sleep(self._retry_delay * 2**attempt)
        raise AssertionError("unreachable")


@contextmanager
def google_maps_client(
    *, language: str = "en", proxy: str | None = None
) -> Iterator[GoogleMapsClient]:
    """A Google Maps client that any number of threads can share."""
    with httpx.Client(
        headers={"user-agent": USER_AGENT, "accept-language": language},
        proxy=proxy,
        timeout=30,
    ) as http:
        yield GoogleMapsClient(http, language=language)


def parse_search(data: Any) -> list[PlaceProfile]:
    entries = _at(data, 0, 1)
    if not isinstance(entries, list):
        raise GoogleMapsFormatError("search answer has no result entries")
    # A query naming one business answers with that place; any other with a list of them.
    places = [_at(item, 14) for item in entries]
    places += [_at(item, 1) for item in _at(data, 64) or []]
    found: dict[str, PlaceProfile] = {}
    for place in places:
        feature_id = _at(place, 10)
        if isinstance(feature_id, str) and feature_id not in found:
            found[feature_id] = _place(place)
    return list(found.values())


def parse_reviews_page(data: Any) -> tuple[list[MapsReview], str | None]:
    block = _at(data, 1, 10)
    if not isinstance(block, list):
        raise GoogleMapsFormatError("reviews answer has no review block")
    return [_review(row) for row in _at(block, 2) or []], _at(block, 6)


def _place(place: list) -> PlaceProfile:
    feature_id = place[10]
    name = _at(place, 11) or ""
    rating = _at(place, 4, 7)
    lat, lng = _at(place, 9, 2), _at(place, 9, 3)
    return PlaceProfile(
        name=name,
        category=(_at(place, 13) or [""])[0],
        address=_at(place, 39) or "",
        phone=_at(place, 178, 0, 0) or "",
        website=_at(place, 7, 0) or "",
        rating=Decimal(str(rating)) if rating is not None else None,
        review_count=_at(place, 4, 8),
        maps_url=f"https://www.google.com/maps/place/{quote_plus(name)}/data=!4m2!3m1!1s{feature_id}",
        place_id=feature_id,
        lat=Decimal(str(lat)) if lat is not None else None,
        lng=Decimal(str(lng)) if lng is not None else None,
    )


def _window_span(window: MapsView) -> tuple[float, float, int]:
    """Half the window's height and width in degrees, and its height in metres."""
    metres_per_pixel = (
        EQUATOR_METRES_PER_PIXEL_AT_ZOOM_0 * math.cos(math.radians(window.lat)) / 2**window.zoom
    )
    height = WINDOW_HEIGHT * metres_per_pixel
    width = WINDOW_WIDTH * metres_per_pixel
    return (
        height / 110_574 / 2,
        width / (111_320 * math.cos(math.radians(window.lat))) / 2,
        round(height),
    )


def _review(row: list) -> MapsReview:
    external_id, stars, published_ms = _at(row, 5), _at(row, 1), _at(row, 2, 2)
    if not (isinstance(external_id, str) and stars in range(1, 6) and published_ms):
        raise GoogleMapsFormatError("review row has no id, stars or publish time")
    return MapsReview(
        external_id=external_id,
        stars=stars,
        username=_at(row, 3, 0) or "",
        text=html.unescape((_at(row, 27) or "").replace("<br>", "\n")).strip(),
        published_at=datetime.fromtimestamp(int(published_ms) / 1000, tz=UTC),
    )


def _reviews_request(feature_id: str, token: str | None) -> str:
    query = [None, REVIEWS_NEWEST_FIRST, *[None] * 7, REVIEWS_PAGE_SIZE, None, [feature_id]]
    query += [None] * 4 + [[1, 1, None, [[3], [4], [5], [6], [7]]], None, None, token]
    query += [None] * 3 + [0]
    return json.dumps([None, [*[None] * 9, query]], separators=(",", ":"))


def _at(value: Any, *path: int) -> Any:
    for index in path:
        if not isinstance(value, list) or index >= len(value):
            return None
        value = value[index]
    return value
