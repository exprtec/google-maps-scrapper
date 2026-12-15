from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass
class PlaceProfile:
    """Everything scraped off a single Google Maps place page."""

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


@dataclass(frozen=True)
class MapsView:
    lat: float
    lng: float
    zoom: int


@dataclass(frozen=True)
class SearchWindow:
    south: float
    west: float
    north: float
    east: float
    zoom: int
    label: str

    @property
    def center_lat(self) -> float:
        return (self.south + self.north) / 2

    @property
    def center_lng(self) -> float:
        return (self.west + self.east) / 2


@dataclass(frozen=True)
class MapsSearchLink:
    maps_url: str
    fallback_name: str
    search_rank: int | None
