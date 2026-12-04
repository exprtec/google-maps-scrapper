"""Playwright-based scraper for Google Maps / Google Business Profile listings and reviews."""

from gmbscraper._parallel import chunk_items, run_chunked
from gmbscraper._reviews import (
    GoogleLimitedViewError,
    GoogleReviewsUnavailableError,
    scrape_reviews,
)
from gmbscraper._scraper import BrowserStalledError, GoogleMapsScraper, google_maps_browser
from gmbscraper._version import __version__
from gmbscraper.models import (
    MapsReview,
    MapsSearchLink,
    MapsView,
    PlaceProfile,
    SearchWindow,
)
from gmbscraper.parsing import normalize_text

__all__ = [
    "BrowserStalledError",
    "GoogleLimitedViewError",
    "GoogleMapsScraper",
    "GoogleReviewsUnavailableError",
    "MapsReview",
    "MapsSearchLink",
    "MapsView",
    "PlaceProfile",
    "SearchWindow",
    "__version__",
    "chunk_items",
    "google_maps_browser",
    "normalize_text",
    "run_chunked",
    "scrape_reviews",
]
