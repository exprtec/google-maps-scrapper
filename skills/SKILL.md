---
name: gmbscraper
description: Google Maps / Google Business Profile scraping via the `gmbscraper` package. Use when writing or reviewing code that searches Google Maps for places, scrapes a place's details, or scrapes Google Maps reviews — in this repo or any project that depends on `gmbscraper` (e.g. reviewMonster, automation) — and when modifying gmbscraper's own scraper, parsing, or review internals.
---

# gmbscraper

Client and scraper for Google Maps / Google Business Profile data. No official API key, no Places API quota. Search and reviews go over plain HTTP; area search and place pages drive a real (stealth-configured) Chromium browser.

## Quick Reference

* Not on PyPI yet. Add it as a path (or git) dependency; see [Installing In A Consuming Project](#installing-in-a-consuming-project) below.
* Two entry points. `with google_maps_client() as maps:` yields a `GoogleMapsClient` (plain HTTP, one shared across threads) for search and reviews. `with google_maps_browser() as scraper:` yields a `GoogleMapsScraper` (Chromium, one per thread, see [Parallel Fan-out](references/parallel-fanout.md)) for area search, geocoding and place pages.
* Search: `scraper.search_places_adaptive(query, latitude=.., longitude=..)` → `list[MapsSearchLink]`. Handles Google's ~120-results-per-query cap by splitting the map viewport automatically; safe to use even when you don't expect a saturated result set. Pass the location's coordinates and zoom (from `scraper.locate("Amberley, NZ")` → `MapsView`, or zoom 12 by default): splitting then stays within that area instead of the (often region-wide) view Google picked for the seed query.
* Place detail: `scraper.scrape_place(url, fallback_name=..)` → `PlaceProfile`. Never raises — a selector miss just leaves that field blank, so check for empty strings, not exceptions.
* Top results for a query: `maps.search(query, limit=5)` → `list[PlaceProfile]` with every detail filled, at most 20. Deciding which result is a given business is the caller's job.
* Reviews: `maps.reviews(maps_url)` → `list[MapsReview]`, newest first, with `published_at`. A place with no reviews returns `[]`. Pass `known_ids=` (external ids you already store) on re-syncs: it returns only the reviews newer than the first known one.
* `GoogleMapsClient` raises `GoogleMapsBlockedError` when Google throttles the IP and `GoogleMapsFormatError` when Google changed its answer's format; stop the job on either.
* Pass `locale=` to `google_maps_browser` matching the business's country (`"en-AU"`, `"en-NZ"`, ...) — it changes the address/phone formatting Google renders.
* Every browser launch gets a random desktop Chrome user agent; pass `user_agent=` to `google_maps_browser` to pin one.
* Long-running jobs should pass `stall_timeout=` (seconds) to `google_maps_browser`: a call that stops making progress gets its browser killed and raises `BrowserStalledError`, and the next call relaunches the browser.
* Pages skip map tiles, photos and fonts (and the launched browser skips images), which halves Chromium's CPU. Don't scrape anything that needs them rendered.
* `GoogleMapsClient` retries a dropped connection, a 5xx or an answer without its JSON up to 3 times; a refusal is never retried. No proxy rotation; `google_maps_client(proxy=...)` takes one proxy URL — see [Limits](#limits).
* Package development (tests, lint, versioning): see [Development](references/development.md).

## Search, Then Scrape

```python
from gmbscraper import google_maps_browser

with google_maps_browser(locale="en-AU") as scraper:
    links = scraper.search_places_adaptive("plumbers", latitude=-33.87, longitude=151.21)
    for link in links:
        place = scraper.scrape_place(link.maps_url, fallback_name=link.fallback_name)
        print(place.name, place.rating, place.review_count)
```

`MapsSearchLink` has `maps_url`, `fallback_name`, and `search_rank` (`None` for links found via viewport-splitting rather than the original query). Dedup on `maps_url` — adaptive search can revisit the same place across overlapping quadrants.

## Reading Reviews

```python
from gmbscraper import google_maps_client

with google_maps_client() as maps:
    reviews = maps.reviews(place.maps_url, known_ids=stored_ids)
```

Each `MapsReview` has `external_id` (Google's stable review id), `stars`, `username`, `text` and `published_at` (exact, UTC). Pass `max_reviews=N` to stop early.

## Installing In A Consuming Project

Not published to PyPI yet, so add it as a `uv` path source rather than a version pin. From a project two directories under `Documents/Work/<project>/<subdir>` (matches both `automation/worker` and `reviewMonster/backend`):

```toml
# pyproject.toml
[project]
dependencies = ["gmbscraper"]

[tool.uv.sources]
gmbscraper = { path = "../../../open-source/google-maps-python" }
```

Then `uv sync`. Adjust the relative path if your project sits at a different depth. `automation/worker/pyproject.toml` has a working example to copy from.

If your project also needs Playwright's browser binary (it almost certainly does, since gmbscraper only declares the `playwright` Python package): `uv run playwright install --with-deps chromium`. Check whether the target repo's Dockerfile already runs this for its own Playwright usage before adding a second install step.

## Limits

* No backoff on refusal and no proxy rotation. A throttled `GoogleMapsClient` request raises `GoogleMapsBlockedError` at once; the browser's search/place-detail path has no such detection, and a throttled browser search silently returns thin/empty results. If you need resilience against sustained blocking at scale, that's a paid API's job (Outscraper, SerpApi), not this package's.
