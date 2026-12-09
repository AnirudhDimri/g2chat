"""Run from the repo root: uvicorn examples.clinic_booking.app:app."""

from g2chat import G2Chat, Settings
from g2chat.runners import LangGraphRunner

from .agent import build_graph

app = G2Chat(
    settings=Settings(),  # pyright: ignore[reportCallIssue]
    runner=LangGraphRunner(build_graph),
).fastapi_app
