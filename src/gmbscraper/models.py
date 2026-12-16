from __future__ import annotations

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


@dataclass(frozen=True)
class MapsView:
    lat: float
    lng: float
    zoom: int
