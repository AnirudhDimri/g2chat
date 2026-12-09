"""Authenticated conversation views, takeover, and operator replies."""

import hashlib
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from g2chat.outbound.chunking import TEXT_LIMIT
from g2chat.outbound.window import window_open
from g2chat.settings import Settings
from g2chat.store.models import Conversation, InboundMessage, OutboundMessage, utc_now
from g2chat.store.repository import InboxRepository
from g2chat.worker.handoff import change_mode


class OperatorReply(BaseModel):
    text: str = Field(min_length=1, max_length=TEXT_LIMIT, pattern=r"\S")
    idempotency_key: str = Field(min_length=1, max_length=256, pattern=r"\S")


async def lock_conversation(
    session: AsyncSession, conversation_id: UUID, now: datetime
) -> Conversation:
    conversation = await session.scalar(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(updated_at=now)
        .returning(Conversation)
    )
    if conversation is None:
        raise HTTPException(404, "Conversation not found")
    if conversation.erasing:
        raise HTTPException(409, "Conversation erasure in progress")
    return conversation


def conversations_router(settings: Settings, inbox: InboxRepository) -> APIRouter:
    router = APIRouter(prefix="/conversations")

    @router.get("")
    async def list_conversations(
        mode: Literal["bot", "human", "paused"] | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> dict[str, list[dict[str, Any]]]:
        query = select(Conversation).where(Conversation.erasing.is_(False))
        if mode is not None:
            query = query.where(Conversation.mode == mode)
        async with inbox.sessions() as session:
            rows = await session.scalars(
                query.order_by(Conversation.updated_at.desc(), Conversation.id).limit(limit)
            )
            return {
                "items": [
                    {
                        "id": row.id,
                        "mode": row.mode,
                        "opted_out": row.opted_out,
                        "last_inbound_at": row.last_inbound_at,
                    }
                    for row in rows
                ]
            }

    @router.get("/{conversation_id}/messages")
    async def messages(
        conversation_id: UUID, limit: Annotated[int, Query(ge=1, le=200)] = 100
    ) -> dict[str, list[dict[str, Any]]]:
        async with inbox.sessions() as session:
            conversation = await session.get(Conversation, conversation_id)
            if conversation is None or conversation.erasing:
                raise HTTPException(404, "Conversation not found")
            incoming = await session.scalars(
                select(InboundMessage)
                .where(InboundMessage.conversation_id == conversation_id)
                .order_by(InboundMessage.wa_timestamp.desc(), InboundMessage.wa_message_id.desc())
                .limit(limit)
            )
            items = [
                {
                    "id": row.wa_message_id,
                    "direction": "inbound",
                    "at": row.wa_timestamp,
                    "text": row.text,
                    "kind": row.kind,
                    "status": row.status,
                }
                for row in incoming
            ]
            outgoing = await session.scalars(
                select(OutboundMessage)
                .where(OutboundMessage.conversation_id == conversation_id)
                .order_by(OutboundMessage.created_at.desc(), OutboundMessage.id.desc())
                .limit(limit)
            )
            items.extend(
                {
                    "id": str(row.id),
                    "direction": "outbound",
                    "at": row.created_at,
                    "text": row.body.get("text"),
                    "kind": row.kind,
                    "status": row.status,
                }
                for row in outgoing
            )
            items.sort(key=lambda item: (item["at"], item["direction"], item["id"]))
            return {"items": items[-limit:]}

    @router.post("/{conversation_id}/handoff")
    async def handoff(conversation_id: UUID) -> dict[str, str]:
        now = utc_now()
        async with inbox.sessions.begin() as session:
            conversation = await lock_conversation(session, conversation_id, now)
            await change_mode(session, settings, conversation, "human", "admin", now, [])
        return {"mode": "human"}

    @router.post("/{conversation_id}/resume")
    async def resume(conversation_id: UUID) -> dict[str, str]:
        now = utc_now()
        async with inbox.sessions.begin() as session:
            conversation = await lock_conversation(session, conversation_id, now)
            if conversation.mode != "bot" and (
                (conversation.lease_until is not None and conversation.lease_until > now)
                or await session.scalar(
                    select(
                        exists().where(
                            InboundMessage.conversation_id == conversation_id,
                            InboundMessage.status.in_(("pending", "processing")),
                        )
                    )
                )
            ):
                raise HTTPException(409, "Conversation has active inbound work; retry later")
            await change_mode(session, settings, conversation, "bot", "admin", now, [])
        return {"mode": "bot"}

    @router.post("/{conversation_id}/reply", status_code=202)
    async def reply(conversation_id: UUID, body: OperatorReply) -> dict[str, UUID]:
        now = utc_now()
        digest = hashlib.sha256(body.idempotency_key.encode()).hexdigest()
        key = f"operator:{conversation_id}:{digest}"
        async with inbox.sessions.begin() as session:
            conversation = await lock_conversation(session, conversation_id, now)
            existing = await session.scalar(
                select(OutboundMessage).where(OutboundMessage.dedupe_key == key)
            )
            if existing is not None:
                if existing.body.get("text") != body.text:
                    raise HTTPException(409, "Idempotency key already used with different text")
                return {"id": existing.id}
            if conversation.mode != "human" or conversation.opted_out or settings.pause_all:
                raise HTTPException(409, "Conversation is unavailable for operator replies")
            if not window_open(conversation.last_inbound_at, utc_now()):
                raise HTTPException(409, "WhatsApp customer service window is closed")
            message_id = uuid4()
            session.add(
                OutboundMessage(
                    id=message_id,
                    conversation_id=conversation_id,
                    dedupe_key=key,
                    kind="text",
                    body={"text": body.text},
                    purpose="operator",
                    created_at=now,
                )
            )
        return {"id": message_id}

    return router
