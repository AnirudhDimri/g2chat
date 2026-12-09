"""Run from the checkout with uvicorn examples.order_status.app:app."""

from g2chat import G2Chat
from g2chat.demo.order_status import build_graph
from g2chat.runners import LangGraphRunner

app = G2Chat(runner=LangGraphRunner(build_graph, escalation_tool=True)).fastapi_app
