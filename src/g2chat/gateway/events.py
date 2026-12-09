"""Read messages and delivery receipts from WhatsApp webhooks."""

import hashlib
import json
import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)
MessageKind = Literal["text", "audio", "image", "document", "location", "interactive", "other"]


class InboundEvent(BaseModel):
    """Validated fields required for durable ingestion; raw data stays in storage."""

    model_config = ConfigDict(hide_input_in_errors=True)
    phone_number_id: str = Field(min_length=1)
    wa_id: str = Field(min_length=1)
    wa_message_id: str = Field(min_length=1)
    wa_timestamp: datetime
    kind: MessageKind
    text: str | None = None
    media_id: str | None = None
    raw: dict[str, Any]


class StatusEvent(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    id: str
    phone_number_id: str
    wa_message_id: str = Field(min_length=1)
    status: Literal["sent", "delivered", "read", "failed"]
    wa_timestamp: datetime
    tracker: str | None = None
    pricing: dict[str, Any] | None = None
    error_code: str | None = None


def _objects(value: object) -> Iterator[dict[str, Any]]:
    if isinstance(value, list):
        for item in cast(list[object], value):
            if isinstance(item, dict):
                yield cast(dict[str, Any], item)


def _message_updates(payload: object, phone_number_id: str) -> Iterator[dict[str, Any]]:
    """Yield the message updates addressed to this business phone number."""
    if not isinstance(payload, dict):
        logger.debug("Ignored unknown webhook envelope")
        return
    envelope = cast(dict[str, Any], payload)
    if envelope.get("object") != "whatsapp_business_account":
        logger.debug("Ignored unknown webhook envelope")
        return

    for entry in _objects(envelope.get("entry")):
        for change in _objects(entry.get("changes")):
            if change.get("field") != "messages":
                logger.debug("Ignored unknown webhook change")
                continue

            raw_update = change.get("value")
            if not isinstance(raw_update, dict):
                continue
            update = cast(dict[str, Any], raw_update)
            metadata = update.get("metadata")
            if not isinstance(metadata, dict):
                continue
            if cast(dict[str, Any], metadata).get("phone_number_id") == phone_number_id:
                yield update


def _read_timestamp(value: object) -> datetime:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Invalid WhatsApp timestamp")
    return datetime.fromtimestamp(int(value), UTC)


def _read_messages(update: dict[str, Any], phone_number_id: str) -> Iterator[InboundEvent]:
    for message in _objects(update.get("messages")):
        try:
            kind = message.get("type", "other")
            if kind not in {"text", "audio", "image", "document", "location", "interactive"}:
                kind = "other"

            raw_content = message.get(kind)
            content = cast(dict[str, Any], raw_content) if isinstance(raw_content, dict) else {}
            text = content.get("body") if kind == "text" else None
            media_id = content.get("id") if kind in {"audio", "image", "document"} else None

            event = InboundEvent.model_validate(
                {
                    "phone_number_id": phone_number_id,
                    "wa_id": message.get("from"),
                    "wa_message_id": message.get("id"),
                    "wa_timestamp": _read_timestamp(message.get("timestamp")),
                    "kind": kind,
                    "text": text,
                    "media_id": media_id,
                    "raw": message,
                }
            )
        except (ValueError, TypeError, OverflowError, OSError):
            logger.debug("Ignored malformed inbound event")
            continue
        yield event


def _read_statuses(update: dict[str, Any], phone_number_id: str) -> Iterator[StatusEvent]:
    for receipt in _objects(update.get("statuses")):
        try:
            timestamp = _read_timestamp(receipt.get("timestamp"))
            pricing = receipt.get("pricing")
            tracker = receipt.get("biz_opaque_callback_data")
            error = next(_objects(receipt.get("errors")), None)
            code = error.get("code") if error is not None else None

            # Keep the same fingerprint when Meta retries an identical receipt.
            fingerprint = hashlib.sha256(
                json.dumps(
                    [phone_number_id, receipt], sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest()
            event = StatusEvent.model_validate(
                {
                    "id": fingerprint,
                    "phone_number_id": phone_number_id,
                    "wa_message_id": receipt.get("id"),
                    "status": receipt.get("status"),
                    "wa_timestamp": timestamp,
                    "tracker": tracker if isinstance(tracker, str) else None,
                    "pricing": pricing if isinstance(pricing, dict) else None,
                    "error_code": str(code) if isinstance(code, (int, str)) else None,
                }
            )
        except (ValueError, TypeError, OverflowError, OSError):
            logger.debug("Ignored malformed status event")
            continue
        yield event


def parse_events(payload: object, phone_number_id: str) -> list[InboundEvent]:
    """Read incoming messages for the configured phone number."""
    events: list[InboundEvent] = []
    for update in _message_updates(payload, phone_number_id):
        events.extend(_read_messages(update, phone_number_id))
    return events


def parse_statuses(payload: object, phone_number_id: str) -> list[StatusEvent]:
    """Read delivery receipts for the configured phone number."""
    statuses: list[StatusEvent] = []
    for update in _message_updates(payload, phone_number_id):
        statuses.extend(_read_statuses(update, phone_number_id))
    return statuses


def parse_webhook_events(
    payload: object, phone_number_id: str
) -> tuple[list[InboundEvent], list[StatusEvent]]:
    """Read both event types from the same pass through the payload."""
    messages: list[InboundEvent] = []
    statuses: list[StatusEvent] = []
    for update in _message_updates(payload, phone_number_id):
        messages.extend(_read_messages(update, phone_number_id))
        statuses.extend(_read_statuses(update, phone_number_id))
    return messages, statuses
