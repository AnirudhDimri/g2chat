# Python API

Import the application and settings from `g2chat`. Import runners and
the runner contract from `g2chat.runners`.

```python
from g2chat import G2Chat, Settings
from g2chat.runners import LangGraphRunner

from my_agent import build_graph

runner = LangGraphRunner(build_graph)
app = G2Chat(settings=Settings(), runner=runner).fastapi_app
```

`build_graph` is your function. It receives a LangGraph checkpointer and
returns a compiled graph. The default runner sends the incoming messages to
the graph as a single human message and uses the last AI message as the
reply. Use `input_mapper` and `output_mapper` for a different graph state.

| Import | Purpose |
| --- | --- |
| `G2Chat` | Create the FastAPI integration. Access the ASGI app through `.fastapi_app`. |
| `Settings` | Read configuration from environment variables and `.env`. |
| `LangGraphRunner` | Connect a graph and persist conversation state through a checkpointer. |
| `HttpRunner` | Send a signed turn to a remote agent over HTTPS. |
| `EchoRunner` | Echo incoming text for local tests. |
| `AgentRunner`, `TurnContext`, `AgentReply` | Implement a custom async runner with `run(ctx)`. |
| `escalate_to_human` | Register the LangGraph handoff tool and enable it on the runner. |

Apply the schema with `g2chat migrate` before running the app. See the
[configuration reference](configuration.md) for environment variables and the
[quickstart](../guides/quickstart.md) for local setup.
