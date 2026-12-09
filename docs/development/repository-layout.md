# Repository layout

```text
src/g2chat/
  admin/            Operator API and authentication
  demo/             Order-status graph and offline CLI simulator
  gateway/          Inbound WhatsApp webhooks and signature verification
  outbound/         Outbox delivery, templates, and retry policy
  runners/          Agent interface and runner implementations
  store/            Persistence and packaged Alembic migrations
  testing/          Fake Graph API and signed test payload helpers
  worker/           Turn processing, limits, and handoff notifications
tests/
  unit/             Isolated behavior
  integration/      Database, API, and component behavior
  e2e/              End-to-end pipeline and crash recovery
examples/           Runnable example applications
docs/               Guides, reference, and development documentation
.github/workflows/  CI and release workflows
```

`src/g2chat/app.py` assembles the FastAPI application. `src/g2chat/cli.py`
defines the installed commands. Package metadata, tool configuration, and the
dependency lock live at the repository root.

Keep Alembic revisions under `src/g2chat/store/migrations/versions/` so the
installed wheel can run `g2chat migrate`.
