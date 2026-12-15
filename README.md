# gmbscraper

A typed, importable client and scraper for Google Maps / Google Business Profile data:
place search, place details, reviews, and parallel fan-out helpers.

- Search Google Maps and read place details (name, category, address, phone,
  website, rating, review count) over plain HTTP, without a browser or the
  official (paid, rate-limited) Places API.
- Read a place's reviews newest first over plain HTTP, with exact publish times.
- Adaptive quadrant search that recursively splits the map viewport to pull
  results beyond Google's ~120-per-query cap, while a split keeps finding new
  places.
- Thread-based fan-out helpers (`chunk_items`, `run_chunked`) for running
  multiple browser workers over a batch of items.

> **Status:** pre-1.0 (`0.x`). Extracted from duplicated scraping code across
> several internal projects; the API may still move before `1.0.0`.

Using this from another project (agent or human)? Read [`skills/SKILL.md`](skills/SKILL.md) first — it covers the API surface, parallel fan-out, and how to add this as a dependency before PyPI publication.

## Install

Not yet published to PyPI. Add it as a `uv` path dependency — see [`skills/SKILL.md`](skills/SKILL.md#installing-in-a-consuming-project) for the exact `pyproject.toml` snippet — then:

```bash
uv run playwright install --with-deps chromium
```

## Quickstart

```python
from gmbscraper import google_maps_browser, google_maps_client

with google_maps_client() as maps:
    # The first five results for a query, with their details
    candidates = maps.search("Acme Plumbing 1 Main St, Sydney", limit=5)

    # Reviews newest first; on a re-sync, pass the ids you already store to
    # stop at the first known review
    reviews = maps.reviews(candidates[0].maps_url, max_reviews=50)
    newer = maps.reviews(candidates[0].maps_url, known_ids={r.external_id for r in reviews})

with google_maps_browser() as maps:
    # Search + adaptive pagination
    links = maps.search_places_adaptive("plumbers", latitude=-33.87, longitude=151.21)

    # Scrape a single place page
    place = maps.scrape_place(links[0].maps_url, fallback_name=links[0].fallback_name)
    print(place.name, place.rating, place.review_count)
```

## Design notes

- `google_maps_client` reads the JSON Google Maps' own web app fetches, so a
  search or a page of reviews is one HTTP request. One client is safe to
  share across threads. It raises `GoogleMapsBlockedError` when Google
  refuses a request (throttling) and `GoogleMapsFormatError` when an answer
  isn't in the shape it reads, which means Google changed its format.
- `google_maps_browser` drives Chromium for what needs a map viewport:
  adaptive area search, geocoding and place pages. Its functions skip broken
  selectors rather than raising, returning a `PlaceProfile` with whatever
  fields could be read, since Google's markup changes without notice.
- Each browser launch gets a random desktop Chrome user agent unless you pass
  `user_agent=`.
- `GoogleMapsClient` tries a request up to 3 times when the connection drops,
  Google errs (5xx) or answers without its JSON; a refusal (403, 429 or a
  `/sorry/` redirect) raises `GoogleMapsBlockedError` at once. There's no proxy
  rotation; `google_maps_client` takes a `proxy=` URL if you need one.

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

See [`skills/references/development.md`](skills/references/development.md) for what is and isn't covered by the test suite.

## License

MIT
