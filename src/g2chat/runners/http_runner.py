"""Call a remote agent with a signed JSON turn."""

import hashlib
import hmac
import json
from typing import Any

import httpx
from pydantic import BaseModel, Field

from g2chat.runners.base import AgentReply, TurnContext


class RemoteReply(BaseModel):
    text: str | None = None
    handoff: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class HttpRunner:
    def __init__(self, url: str, secret: str, *, client: httpx.AsyncClient | None = None) -> None:
        endpoint = httpx.URL(url)
        if endpoint.scheme != "https" or not endpoint.host or endpoint.userinfo:
            raise ValueError("HttpRunner requires an HTTPS endpoint without URL credentials")
        if not secret.strip():
            raise ValueError("HttpRunner requires a signing secret")
        self.url = endpoint
        self._secret = secret.encode()
        self._client = client

    async def run(self, ctx: TurnContext) -> AgentReply:
        body = json.dumps(
            {
                "turn_id": ctx.turn_id,
                "thread_id": ctx.thread_id,
                "wa_id": ctx.wa_id,
                "window_open": ctx.window_open,
                "now": ctx.now.isoformat(),
                "messages": [
                    {
                        "id": message.wa_message_id,
                        "kind": message.kind,
                        "text": message.text,
                        "media_id": message.media_id,
                        "timestamp": message.wa_timestamp.isoformat(),
                    }
                    for message in ctx.messages
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
        signature = hmac.new(self._secret, body, hashlib.sha256).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "X-Wagent-Signature-256": f"sha256={signature}",
            "Idempotency-Key": ctx.turn_id,
        }
        if self._client is None:
            async with httpx.AsyncClient() as client:
                response = await client.post(self.url, content=body, headers=headers)
        else:
            response = await self._client.post(
                self.url, content=body, headers=headers, follow_redirects=False
            )
        response.raise_for_status()
        reply = RemoteReply.model_validate_json(response.content)
        return AgentReply(text=reply.text, handoff=reply.handoff, meta=reply.meta)
