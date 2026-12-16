# Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

The tests run `_client.py` against a mocked transport. The live answer shapes are verified by running it against Google.

`src/gmbscraper/_version.py` is the single source of truth for the version. Releases are built with `uv build` and published to PyPI with `uv publish`.
