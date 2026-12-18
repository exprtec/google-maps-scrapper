from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass
class PlaceProfile:
    """A place as Google Maps lists it in a search."""

    name: str = ""
    category: str = ""
    address: str = ""
    phone: str = ""
    website: str = ""
    rating: Decimal | None = None
    review_count: int | None = None
    maps_url: str = ""
    place_id: str = ""
    lat: Decimal | None = None
    lng: Decimal | None = None


@dataclass(frozen=True)
class MapsReview:
    external_id: str
    stars: int
    username: str
    text: str
    published_at: datetime


# Maps' web app shows a 1366x900 window; Google's `!1d` is the camera distance that frames it.
WINDOW_WIDTH, WINDOW_HEIGHT = 1366, 900
EQUATOR_METRES_PER_PIXEL_AT_ZOOM_0 = 156543.03392
# Measured on 38 places: Google's camera distance is this many zoom levels beyond the window's height.
CAMERA_ZOOM_OFFSET = 1.89


@dataclass(frozen=True)
class MapsView:
    lat: float
    lng: float
    zoom: int

    @classmethod
    def framed(cls, lat: float, lng: float, camera_distance: float) -> MapsView:
        height = WINDOW_HEIGHT * _metres_per_pixel(lat, 0)
        return cls(lat, lng, round(math.log2(height / camera_distance) + CAMERA_ZOOM_OFFSET))

    @property
    def camera_distance(self) -> int:
        return round(self._height * 2**CAMERA_ZOOM_OFFSET)

    def contains(self, lat: float, lng: float) -> bool:
        half_lat, half_lng = self.half_span
        return abs(lat - self.lat) <= half_lat and abs(lng - self.lng) <= half_lng

    def quarters(self) -> list[MapsView]:
        half_lat, half_lng = self.half_span
        return [
            MapsView(self.lat + dy * half_lat / 2, self.lng + dx * half_lng / 2, self.zoom + 1)
            for dy in (-1, 1)
            for dx in (-1, 1)
        ]

    @property
    def half_span(self) -> tuple[float, float]:
        """Degrees of latitude and longitude from the view's centre to its edges."""
        width = self._height * WINDOW_WIDTH / WINDOW_HEIGHT
        return self._height / 110_574 / 2, width / (111_320 * math.cos(math.radians(self.lat))) / 2

    @property
    def _height(self) -> float:
        return WINDOW_HEIGHT * _metres_per_pixel(self.lat, self.zoom)


def _metres_per_pixel(lat: float, zoom: int) -> float:
    return EQUATOR_METRES_PER_PIXEL_AT_ZOOM_0 * math.cos(math.radians(lat)) / 2**zoom
