"""Exercise the local WhatsApp pipeline without external services."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from langsmith import tracing_context  # pyright: ignore[reportUnknownVariableType]
from pydantic import SecretStr

from g2chat import G2Chat, Settings
from g2chat.demo.order_status import build_graph
from g2chat.outbound.sender import Sender
from g2chat.runners import LangGraphRunner
from g2chat.store.migrate import upgrade_database
from g2chat.testing.fake_graph_api import FakeGraphAPI
from g2chat.testing.payloads import message_payload, signed_payload
from g2chat.worker.loop import Worker


class Simulator:
    def __init__(
        self, client: httpx.AsyncClient, worker: Worker, sender: Sender, graph: FakeGraphAPI
    ) -> None:
        self.client = client
        self.worker = worker
        self.sender = sender
        self.graph = graph

    async def send(self, text: str) -> list[str]:
        payload = message_payload(text)
        body, headers = signed_payload(payload, "local-simulator-secret")
        response = await self.client.post("/webhook", content=body, headers=headers)
        response.raise_for_status()
        # A developer's global tracing settings should not send simulator prompts.
        with tracing_context(enabled=False):
            await self.worker.run_once()
        start = len(self.graph.requests)
        while await self.sender.run_once():
            pass
        return [item["body"]["text"]["body"] for item in self.graph.requests[start:]]


@asynccontextmanager
async def local_simulator() -> AsyncGenerator[Simulator]:
    with TemporaryDirectory(prefix="g2chat-") as directory:
        path = Path(directory, "simulator.db").as_posix()
        # Fixed local credentials keep this command independent of .env and Meta.
        settings = Settings.model_construct(
            database_url=f"sqlite+aiosqlite:///{path}",
            wa_phone_id="123456789",
            wa_app_secret=SecretStr("local-simulator-secret"),
            wa_verify_token=SecretStr("local-simulator-token"),
            wa_token=SecretStr("test-token"),
            debounce_ms=0,
        )
        await asyncio.to_thread(upgrade_database, settings.database_url)
        app = G2Chat(settings)
        runner = LangGraphRunner(build_graph, escalation_tool=True)
        graph = FakeGraphAPI()
        try:
            await runner.start(settings.database_url)
            async with (
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app.fastapi_app), base_url="http://local"
                ) as inbound,
                httpx.AsyncClient(transport=httpx.ASGITransport(app=graph.app)) as outbound,
            ):
                yield Simulator(
                    inbound,
                    Worker(app.inbox, settings, runner),
                    Sender(app.inbox, settings, outbound),
                    graph,
                )
        finally:
            await runner.aclose()
            await app.engine.dispose()
