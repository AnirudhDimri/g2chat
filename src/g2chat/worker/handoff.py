"""Persist mode changes and deliver signed handoff events from the database."""

import asyncio
import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from g2chat.settings import Settings
from g2chat.store.models import (
    AuditEvent,
    Conversation,
    HandoffNotification,
    OutboundMessage,
    utc_now,
)
from g2chat.store.repository import InboxRepository

logger = logging.getLogger(__name__)


def enqueue_notification(
    session: AsyncSession,
    settings: Settings,
    conversation: Conversation,
    now: datetime,
    event: str,
    inbound_ids: list[str],
) -> None:
    if settings.handoff_webhook_url is None:
        return
    event_id = uuid4()
    session.add(
        HandoffNotification(
            id=event_id,
            conversation_id=conversation.id,
            body={
                "event_id": str(event_id),
                "event": event,
                "conversation_id": str(conversation.id),
                "inbound_ids": inbound_ids,
                "occurred_at": now.isoformat(),
            },
            next_attempt_at=now,
        )
    )


async def change_mode(
    session: AsyncSession,
    settings: Settings,
    conversation: Conversation,
    mode: str,
    actor: str,
    now: datetime,
    inbound_ids: list[str],
) -> None:
    previous = conversation.mode
    if previous == mode:
        return
    conversation.mode = mode
    session.add(
        AuditEvent(
            conversation_id=conversation.id,
            type="mode_changed",
            actor=actor,
            at=now,
            meta={"from": previous, "to": mode},
        )
    )
    # Drop queued bot output at takeover so resume cannot revive a stale reply.
    if mode == "human":
        await session.execute(
            update(OutboundMessage)
            .where(
                OutboundMessage.conversation_id == conversation.id,
                OutboundMessage.status == "queued",
                OutboundMessage.purpose.not_in(("opt_out", "operator")),
            )
            .values(status="failed", error_code="human_takeover")
        )
        enqueue_notification(session, settings, conversation, now, "handoff", inbound_ids)


class HandoffNotifier:
    def __init__(self, inbox: InboxRepository, settings: Settings, client: httpx.AsyncClient):
        self.inbox = inbox
        self.settings = settings
        self.client = client

    async def run_once(self) -> bool:
        now = utc_now()
        url, secret = self.settings.handoff_webhook_url, self.settings.handoff_webhook_secret
        if url is None or secret is None:
            return False
        due = (
            HandoffNotification.next_attempt_at <= now,
            HandoffNotification.attempts < self.settings.send_max_attempts,
        )
        async with self.inbox.sessions() as session:
            event_id = await session.scalar(
                select(HandoffNotification.id)
                .where(*due)
                .order_by(HandoffNotification.next_attempt_at, HandoffNotification.id)
                .limit(1)
            )
        if event_id is None:
            return False
        async with self.inbox.sessions.begin() as session:
            event = await session.scalar(
                update(HandoffNotification)
                .where(HandoffNotification.id == event_id, *due)
                .values(
                    attempts=HandoffNotification.attempts + 1,
                    next_attempt_at=now + timedelta(seconds=self.settings.lease_seconds),
                )
                .returning(HandoffNotification)
            )
        if event is None:
            return False
        body = json.dumps(event.body, separators=(",", ":")).encode()
        signature = hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
        retry = True
        try:
            async with asyncio.timeout(self.settings.send_timeout_seconds):
                response = await self.client.post(
                    str(url),
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Wagent-Signature-256": f"sha256={signature}",
                        "Idempotency-Key": str(event.id),
                    },
                    follow_redirects=False,
                )
            retry = response.status_code in {408, 429} or response.status_code >= 500
        except (httpx.HTTPError, TimeoutError):
            pass
        next_attempt_at = None
        if retry and event.attempts < self.settings.send_max_attempts:
            delay = min(300, self.settings.retry_backoff_seconds * 2 ** min(event.attempts - 1, 20))
            next_attempt_at = utc_now() + timedelta(seconds=delay)
        async with self.inbox.sessions.begin() as session:
            await session.execute(
                update(HandoffNotification)
                .where(
                    HandoffNotification.id == event.id,
                    HandoffNotification.attempts == event.attempts,
                )
                .values(next_attempt_at=next_attempt_at)
            )
        return True

    async def serve(self) -> None:
        while True:
            try:
                if await self.run_once():
                    continue
            except Exception:
                logger.error("Handoff notification iteration failed")
            await asyncio.sleep(self.settings.worker_poll_seconds)
