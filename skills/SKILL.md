---
name: gmbscraper
description: Google Maps search, place lookup and reviews via the `gmbscraper` package. Use when writing or reviewing code that searches Google Maps for places in an area, matches a business to its Google Maps place, or reads Google Maps reviews — in this repo or any project that depends on `gmbscraper` (e.g. automation) — and when modifying gmbscraper itself.
---

# gmbscraper

A plain-HTTP client for Google Maps. No browser, no API key.

## Quick Reference

* Install from PyPI: `gmbscraper>=0.6,<0.7`.
* One entry point: `with google_maps_client() as maps:` yields a `GoogleMapsClient`; share one across threads.
* `maps.locate("Amberley, Canterbury, NZ")` → the place's pin as `MapsView(lat, lng, zoom)` at the zoom Google frames it, or `None` when Google doesn't know the place.
* `maps.search_area(query, area)` → `list[PlaceProfile]`, every place listed for the query inside the area, deduped. Put only what in the query ("plumber"), never where ("plumber Rosebery"): a place name makes Google rank the whole region.
* `maps.search(query, limit=5)` → the top results, at most 20. Deciding which is a given business is the caller's job.
* `maps.reviews(maps_url, known_ids=…, max_reviews=…)` → `list[MapsReview]`, newest first, up to the first known id.
* `GoogleMapsBlockedError`: Google refused (throttling); stop the job. `GoogleMapsFormatError`: Google changed its answer's format; stop the job. Dropped connections, 5xx and odd answers are already retried 3 times.
* Development: see [Development](references/development.md).
