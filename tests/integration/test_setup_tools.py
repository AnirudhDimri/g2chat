"""Verify the remote runner contract and read-only deployment diagnostics."""

import hashlib
import hmac
import json
from typing import Any

import httpx
from pydantic import SecretStr

from g2chat import Settings
from g2chat.doctor import check_setup
from g2chat.runners import HttpRunner, TurnContext
from g2chat.store.models import InboundMessage, utc_now


async def test_http_runner_signs_payload_and_preserves_retry_key() -> None:
    now = utc_now()
    message = InboundMessage(
        wa_message_id="wamid.local",
        wa_timestamp=now,
        kind="text",
        text="Café",
        raw={"omitted": True},
    )
    ctx = TurnContext("test-thread", "test-sender", [message], True, now)
    requests: list[bytes] = []

    def agent(request: httpx.Request) -> httpx.Response:
        signature = hmac.new(b"local-secret", request.content, hashlib.sha256).hexdigest()
        assert request.headers["X-Wagent-Signature-256"] == f"sha256={signature}"
        assert request.headers["Idempotency-Key"] == ctx.turn_id
        payload: dict[str, Any] = json.loads(request.content)
        assert payload["thread_id"] == "test-thread" and payload["window_open"] is True
        assert payload["messages"] == [
            {
                "id": "wamid.local",
                "kind": "text",
                "text": "Café",
                "media_id": None,
                "timestamp": now.isoformat(),
            },
        ]
        requests.append(request.content)
        return httpx.Response(200, json={"handoff": True, "meta": {"ticket": "a"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(agent)) as client:
        runner = HttpRunner("https://agent.example.test/run", "local-secret", client=client)
        reply = await runner.run(ctx)
        assert reply.handoff and reply.meta == {"ticket": "a"}
        assert await runner.run(ctx) == reply
    assert requests[0] == requests[1]


async def test_doctor_checks_migrated_database_and_read_only_http(settings: Settings) -> None:
    settings = settings.model_copy(
        update={
            "wa_token": SecretStr("test-meta-token"),
            "wa_callback_url": "https://callback.example.test/webhook",
            "wa_waba_id": "test-waba",
            "out_of_window_policy": "template",
            "fallback_template_name": "fallback",
        }
    )

    def transport(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        if request.url.host == "callback.example.test":
            assert "Authorization" not in request.headers
            assert request.url.params["hub.verify_token"] == "local-verify-token"
            return httpx.Response(200, text=request.url.params["hub.challenge"])
        assert request.url.host == "graph.facebook.com"
        assert request.headers["Authorization"] == "Bearer test-meta-token"
        if request.url.path.endswith("/message_templates"):
            return httpx.Response(
                200,
                json={"data": [{"name": "fallback", "language": "en_US", "status": "APPROVED"}]},
            )
        return httpx.Response(200, json={"id": settings.wa_phone_id})

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        assert await check_setup(settings, client) == [
            ("Database", "PASS", ""),
            ("Meta token", "PASS", ""),
            ("Webhook", "PASS", ""),
            ("Template", "PASS", ""),
        ]
