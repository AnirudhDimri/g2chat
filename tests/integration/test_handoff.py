"""Exercise durable takeover, signed notifications, and operator delivery."""

import asyncio
import hashlib
import hmac
import json
from datetime import timedelta
from typing import Any

import httpx
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph  # pyright: ignore[reportMissingTypeStubs]
from langgraph.prebuilt import ToolNode
from pydantic import HttpUrl, SecretStr
from sqlalchemy import select, update

from g2chat import G2Chat, Settings
from g2chat.outbound.sender import Sender
from g2chat.runners import AgentReply, EchoRunner, LangGraphRunner, escalate_to_human
from g2chat.store.models import (
    AuditEvent,
    Conversation,
    HandoffNotification,
    InboundMessage,
    OutboundMessage,
    utc_now,
)
from g2chat.testing.fake_graph_api import FakeGraphAPI
from g2chat.testing.payloads import message_payload, signed_payload
from g2chat.worker.handoff import HandoffNotifier
from g2chat.worker.loop import Worker


async def post_message(client: httpx.AsyncClient, text: str, message_id: str) -> None:
    body, headers = signed_payload(message_payload(text, message_id=message_id), "local-app-secret")
    assert (await client.post("/webhook", content=body, headers=headers)).status_code == 200


async def test_handoff_survives_restart_and_operator_replies_once(settings: Settings) -> None:
    settings = settings.model_copy(
        update={
            "admin_api_key": SecretStr("operator-key"),
            "wa_token": SecretStr("test-token"),
            "handoff_keywords": "person",
            "handoff_webhook_url": HttpUrl("https://hooks.example.test/handoff"),
            "handoff_webhook_secret": SecretStr("local-hook-secret"),
            "retry_backoff_seconds": 60,
        }
    )
    first = G2Chat(settings=settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=first.fastapi_app), base_url="http://test"
    ) as client:
        await post_message(client, " PERSON ", "keyword")
        assert await Worker(first.inbox, settings, EchoRunner()).run_once()
    await first.engine.dispose()

    restarted = G2Chat(settings=settings)
    graph = FakeGraphAPI()
    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=restarted.fastapi_app), base_url="http://test"
        ) as client,
        httpx.AsyncClient(transport=httpx.ASGITransport(app=graph.app)) as graph_client,
    ):
        assert (await client.get("/admin/conversations")).status_code == 401
        client.headers["Authorization"] = "Bearer operator-key"
        result = await client.get("/admin/conversations", params={"mode": "human"})
        conversation = result.json()["items"][0]
        path = f"/admin/conversations/{conversation['id']}"
        worker = Worker(restarted.inbox, settings, EchoRunner())
        sender = Sender(restarted.inbox, settings, graph_client)
        await post_message(client, "follow up", "human-1")
        await post_message(client, "still waiting", "human-2")
        assert await worker.run_once()
        assert not await sender.run_once()
        body = {"text": "I can help", "idempotency_key": "one"}
        results = await asyncio.gather(*(client.post(f"{path}/reply", json=body) for _ in range(2)))
        assert [result.status_code for result in results] == [202, 202]
        assert results[0].json() == results[1].json()
        assert (
            await client.post(f"{path}/reply", json={**body, "text": "different"})
        ).status_code == 409
        assert await sender.run_once()
        assert not await sender.run_once()
        assert graph.requests[0]["body"]["text"]["body"] == "I can help"
        history = (await client.get(f"{path}/messages")).json()["items"]
        assert {item["id"] for item in history if item["direction"] == "inbound"} == {
            "keyword",
            "human-1",
            "human-2",
        }
        async with restarted.inbox.sessions.begin() as session:
            await session.execute(
                update(Conversation).values(last_inbound_at=utc_now() - timedelta(days=2))
            )
        assert (
            await client.post(f"{path}/reply", json={**body, "idempotency_key": "two"})
        ).status_code == 409
        assert (await client.post(f"{path}/resume")).json() == {"mode": "bot"}
        await post_message(client, "bot again", "bot")
        assert await worker.run_once()
        assert await sender.run_once()
        assert graph.requests[1]["body"]["text"]["body"] == "bot again"
        assert (await client.post(f"{path}/handoff")).json() == {"mode": "human"}
        assert (await client.post(f"{path}/handoff")).json() == {"mode": "human"}

    async with restarted.inbox.sessions() as session:
        audits = list((await session.scalars(select(AuditEvent).order_by(AuditEvent.at))).all())
        assert [(event.actor, event.meta["to"]) for event in audits] == [
            ("user", "human"),
            ("admin", "bot"),
            ("admin", "human"),
        ]
        events = list(
            (
                await session.scalars(
                    select(HandoffNotification).order_by(HandoffNotification.next_attempt_at)
                )
            ).all()
        )
        assert [(row.body["event"], set(row.body["inbound_ids"])) for row in events] == [
            ("handoff", {"keyword"}),
            ("inbound", {"human-1", "human-2"}),
            ("handoff", set()),
        ]

    requests: list[tuple[dict[str, Any], str]] = []

    def hook(request: httpx.Request) -> httpx.Response:
        signature = hmac.new(b"local-hook-secret", request.content, hashlib.sha256).hexdigest()
        assert request.headers["X-Wagent-Signature-256"] == f"sha256={signature}"
        requests.append((json.loads(request.content), request.headers["Idempotency-Key"]))
        return httpx.Response(503 if len(requests) == 1 else 204)

    async with httpx.AsyncClient(transport=httpx.MockTransport(hook)) as client:
        notifier = HandoffNotifier(restarted.inbox, settings, client)
        assert await notifier.run_once()
        assert await notifier.run_once()
        assert await notifier.run_once()
        assert not await notifier.run_once()
        async with restarted.inbox.sessions.begin() as session:
            await session.execute(
                update(HandoffNotification)
                .where(HandoffNotification.next_attempt_at.is_not(None))
                .values(next_attempt_at=utc_now())
            )
        assert await notifier.run_once()
        assert not await notifier.run_once()
    assert requests[0] == requests[-1]
    assert requests[0][0]["event_id"] == requests[0][1]
    await restarted.engine.dispose()


async def test_langgraph_tool_transfers_without_sending_bot_text(settings: Settings) -> None:
    def factory(checkpointer: Any) -> Any:
        def model(_: MessagesState) -> dict[str, list[AIMessage]]:
            return {
                "messages": [
                    AIMessage(
                        content="This text should not go to WhatsApp.",
                        tool_calls=[
                            {
                                "name": "escalate_to_human",
                                "args": {"reason": "Needs specialist"},
                                "id": "transfer",
                            }
                        ],
                    )
                ]
            }

        graph: Any = StateGraph(MessagesState)
        graph.add_node("model", model)
        graph.add_node("tools", ToolNode([escalate_to_human]))
        graph.add_edge(START, "model")
        graph.add_edge("model", "tools")
        graph.add_edge("tools", END)
        return graph.compile(checkpointer=checkpointer)

    app = G2Chat(settings=settings)
    runner = LangGraphRunner(factory, escalation_tool=True)
    await runner.start(settings.database_url)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app.fastapi_app), base_url="http://test"
        ) as client:
            await post_message(client, "I need help", "tool")
        assert await Worker(app.inbox, settings, runner).run_once()
        async with app.inbox.sessions() as session:
            assert (await session.scalars(select(Conversation.mode))).one() == "human"
            assert (await session.scalars(select(InboundMessage.status))).one() == "done"
            assert (await session.scalars(select(AuditEvent.actor))).one() == "agent"
        fake = FakeGraphAPI()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=fake.app)) as client:
            assert not await Sender(app.inbox, settings, client).run_once()
    finally:
        await runner.aclose()
        await app.engine.dispose()


async def test_operator_takeover_fences_queued_and_running_bot_replies(settings: Settings) -> None:
    settings = settings.model_copy(update={"admin_api_key": SecretStr("operator-key")})
    app = G2Chat(settings=settings)
    worker = Worker(app.inbox, settings, EchoRunner())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.fastapi_app), base_url="http://test"
    ) as client:
        await post_message(client, "queued", "queued")
        assert await worker.run_once()
        await post_message(client, "running", "running")
        claim = await worker.queue.claim(utc_now())
        assert claim is not None and await worker.queue.preflight(claim, utc_now())
        path = f"/admin/conversations/{claim.conversation.id}"
        assert (await client.post(f"{path}/handoff")).status_code == 401
        client.headers["Authorization"] = "Bearer operator-key"
        assert (await client.post(f"{path}/handoff")).status_code == 200
        assert (await client.post(f"{path}/resume")).status_code == 409
        assert await worker.queue.complete(claim, AgentReply(text="late"), utc_now(), 1)
        assert (await client.post(f"{path}/resume")).status_code == 200
    async with app.inbox.sessions() as session:
        outbound = (await session.scalars(select(OutboundMessage))).one()
        assert (outbound.status, outbound.error_code) == ("failed", "human_takeover")
    await app.engine.dispose()
