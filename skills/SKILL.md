---
name: gmbscraper
description: Google Maps / Google Business Profile scraping via the `gmbscraper` package. Use when writing or reviewing code that searches Google Maps for places, scrapes a place's details, or scrapes Google Maps reviews — in this repo or any project that depends on `gmbscraper` (e.g. reviewMonster, automation) — and when modifying gmbscraper's own scraper, parsing, or review internals.
---

# gmbscraper

Playwright-based scraper for Google Maps / Google Business Profile data. No official API key, no Places API quota — it drives a real (stealth-configured) Chromium browser against maps.google.com.

## Quick Reference

* Not on PyPI yet. Add it as a path (or git) dependency; see [Installing In A Consuming Project](#installing-in-a-consuming-project) below.
* Everything flows through one object: `with google_maps_browser() as scraper:` yields a `GoogleMapsScraper`. Open one per thread if you fan out — see [Parallel Fan-out](references/parallel-fanout.md).
* Search: `scraper.search_places_adaptive(query, latitude=.., longitude=..)` → `list[MapsSearchLink]`. Handles Google's ~120-results-per-query cap by splitting the map viewport automatically; safe to use even when you don't expect a saturated result set. Pass the location's coordinates and zoom (from `scraper.locate("Amberley, NZ")` → `MapsView`, or zoom 12 by default): splitting then stays within that area instead of the (often region-wide) view Google picked for the seed query.
* Place detail: `scraper.scrape_place(url, fallback_name=.., rank=..)` → `PlaceProfile`. Never raises — a selector miss just leaves that field blank, so check for empty strings, not exceptions.
* No matching: whether a place is a given business depends on the caller's records and rules, so it stays in the caller. Search, scrape the candidates, and decide there; see [Finding A Known Business](#finding-a-known-business).
* Reviews: `scraper.scrape_reviews(maps_url)` → `list[MapsReview]`. Unlimited by default (`max_reviews=None`) — this is the one call that raises: `GoogleReviewsUnavailableError` when there's no reviews UI to open at all (blocked/limited view, or truly zero reviews); the limited view raises the `GoogleLimitedViewError` subclass. Pass `known_ids=` (resolved external ids you already store) on re-syncs: scrolling stops at the first known review.
* Pass `locale=` to `google_maps_browser` matching the business's country (`"en-AU"`, `"en-NZ"`, ...) — it changes the address/phone formatting Google renders, which downstream parsing assumes.
* Every browser launch gets a random desktop Chrome user agent; pass `user_agent=` to `google_maps_browser` to pin one.
* Long-running jobs should pass `stall_timeout=` (seconds) to `google_maps_browser`: a call that stops making progress gets its browser killed and raises `BrowserStalledError`, and the next call relaunches the browser.
* Pages skip map tiles, photos and fonts (and the launched browser skips images), which halves Chromium's CPU. Don't scrape anything that needs them rendered.
* No retry/backoff/proxy rotation is built in. This is a DOM scraper, not an anti-block service — see [Limits](#limits).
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

## Finding A Known Business

gmbscraper returns what Google shows; your code decides which result, if any, is the business. Search near its address, then scrape the top few candidates and check each against your records:

```python
from gmbscraper import google_maps_browser

with google_maps_browser() as scraper:
    page = scraper.new_page()
    try:
        scraper.open_search(page, "Acme Plumbing 1 Main St, Sydney")
        links = scraper.collect_place_links(page, 5)
    finally:
        page.close()
    for rank, (url, fallback_name) in enumerate(links, start=1):
        place = scraper.scrape_place(url, fallback_name=fallback_name, rank=rank)
        ...  # compare place.phone / place.website / place.name with your own records
```

Match on values from your own records only. A phone or website copied in from an earlier Google match proves nothing about who owns the business.

## Scraping Reviews

```python
from gmbscraper import GoogleReviewsUnavailableError, google_maps_browser

with google_maps_browser() as scraper:
    try:
        reviews = scraper.scrape_reviews(place.maps_url)
    except GoogleReviewsUnavailableError:
        reviews = []
```

Each `MapsReview` has `stars`, `username`, `text`, `date_text` (raw), `date` (resolved ISO string, `""` if unparseable), and `external_id` — call `.resolved_external_id()` instead of reading `.external_id` directly when you need a stable dedup key, since Google omits the id on some cards and the method falls back to a content hash.

Pass `max_reviews=N` to stop early once you have enough; omitting it scrapes everything reachable (bounded by an idle-scroll cutoff, not a hard count).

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

* No retry/backoff and no proxy rotation. Google will eventually throttle a browser that scrapes hard enough from one IP; `is_limited_maps_view`-style detection exists only inside review scraping (surfaced as `GoogleReviewsUnavailableError`), not on the search/place-detail path — a throttled search silently returns thin/empty results rather than raising. If you need resilience against sustained blocking at scale, that's a paid API's job (Outscraper, SerpApi), not this package's.
