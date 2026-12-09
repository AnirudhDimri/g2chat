# Contributing to G2Chat

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
these commands from the repository root. uv creates and uses `.venv`.

```sh
uv sync --locked --all-extras
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q
uv run mkdocs build --strict
uv build
```

Most tests use temporary SQLite databases and a fake WhatsApp API. To run
the PostgreSQL integration test, set `G2CHAT_TEST_POSTGRES_URL` to the
async SQLAlchemy URL for a disposable PostgreSQL test database. The test
applies migrations. GitHub CI supplies this database automatically.

Use `uv run pre-commit install` if you want lint and type checks to run
before local commits.

The [repository layout](docs/development/repository-layout.md) explains where
to put code, tests, and documentation. The [Python API reference](docs/reference/python-api.md)
lists the imports intended for application code. Follow the
[live WhatsApp test guide](docs/guides/whatsapp-live-test.md) for release
validation.
