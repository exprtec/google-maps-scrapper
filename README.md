# gmbscraper

A typed client for Google Maps over plain HTTP: area search, place lookup and
reviews, read from the JSON Google Maps' own web app fetches. No browser, no
Places API key.

- `locate("Amberley, Canterbury, NZ")`: where Google puts a place, and the zoom it frames it at; `None` when Google doesn't know it.
- `search_area("plumber", area)`: every place Google lists for a query inside an
  area, with name, categories, address, phone, website, rating, review count and
  coordinates. An area listing a page (20) or more of its own places splits into
  quarters, up to three times, as Google lists a wide area only in part; one search
  costs 1 request for a quiet area and at most 850 for a dense one.
- `search(query, limit=5)`: the top results for a query, for matching a known business.
- `reviews(maps_url)`: a place's reviews newest first, with exact publish times.

> **Status:** pre-1.0 (`0.x`); the API may still move before `1.0.0`.

## Install

```bash
pip install gmbscraper
```

## Quickstart

```python
from gmbscraper import google_maps_client

with google_maps_client() as maps:
    area = maps.locate("Rosebery, NSW, Australia")
    plumbers = maps.search_area("plumber", area)

    candidates = maps.search("Acme Plumbing 1 Main St, Sydney", limit=5)
    reviews = maps.reviews(candidates[0].maps_url, max_reviews=50)
    newer = maps.reviews(candidates[0].maps_url, known_ids={r.external_id for r in reviews})
```

## Design notes

- One client is safe to share across threads; a search page or a page of
  reviews is one request.
- `search_area` keeps only places inside the area. Name what you want in the
  query, not where: a place name in it makes Google rank the whole region.
- A refusal (403, 429 or a `/sorry/` redirect) raises `GoogleMapsBlockedError`
  at once. A dropped connection, a 5xx or an answer without its JSON is tried
  up to 3 times, then raises; an answer in a shape the client doesn't read
  raises `GoogleMapsFormatError`, which means Google changed its format.
- No proxy rotation; `google_maps_client` takes a `proxy=` URL if you need one.

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## License

MIT
