# G2Chat

A Python library for connecting LangGraph agents to WhatsApp Cloud API.
MIT licensed; Python 3.11+.
Install, import, and run it as `g2chat`.

## Quickstart

From this checkout, install the project with `python -m pip install .`.
Then try the sample order-support agent with no Meta account or model key.

<!-- quickstart -->
```sh
g2chat simulate "Where is order 1001?" "When will it arrive?"
g2chat dev
```
<!-- /quickstart -->

In the interactive session, ask about order **1001**, ask a follow-up, or
type `human` to try escalation. Type `/quit` to exit.

## Connect your graph

Run `g2chat init` in an empty directory. The generated app uses the sample
graph. Replace its `build_graph` import with your own graph factory, fill in
`.env`, and run `g2chat migrate` followed by
`uvicorn app:app --no-access-log`. See the [live test guide](docs/guides/whatsapp-live-test.md)
for Meta test-number setup and the [handoff guide](docs/guides/handoff.md) for operator
workflows.

G2Chat handles WhatsApp delivery and conversation state. Your application owns
agent behavior, tool side effects, and privacy obligations. Meta handles
business verification, template approval, and messaging charges.

## Development

See the [contributor guide](CONTRIBUTING.md) for setup and checks, the
[Python API reference](docs/reference/python-api.md) for supported imports,
and the [examples](examples/README.md) for runnable apps.
