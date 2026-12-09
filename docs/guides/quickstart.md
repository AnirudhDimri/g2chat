# Quickstart

Install from this checkout with `python -m pip install .` in a Python 3.11+
environment. Try the bundled LangGraph order-support agent locally.

```sh
g2chat simulate "Where is order 1001?" "When will it arrive?"
g2chat dev
```

The simulator signs a fake WhatsApp webhook, applies the bundled migrations
to a temporary SQLite database, runs the graph, and captures the reply in
a fake Meta API. One session shares one LangGraph thread. Ask about order
1001, then ask a follow-up without repeating the order number. Type `human`
to try handoff or `/quit` to exit.

To connect your own graph, run `g2chat init` in an empty directory and replace
the generated sample import with your graph factory. Configure the credentials
in `.env` and run these commands in the same directory.

```sh
g2chat migrate
uvicorn app:app --no-access-log
```

See [configuration](../reference/configuration.md) and the [real-device test](whatsapp-live-test.md)
for the Meta setup and callback verification.
