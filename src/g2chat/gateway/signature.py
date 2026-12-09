"""Verify the exact raw request bytes before parsing JSON."""

import re

from pywa.utils import webhook_updates_validator

_SIGNATURE_PATTERN = re.compile(r"sha256=[0-9a-f]{64}")


def verify_signature(body: bytes, header: str | None, app_secret: str) -> bool:
    """Check the header format, then verify the signature against the raw body."""
    if header is None or not _SIGNATURE_PATTERN.fullmatch(header):
        return False

    return webhook_updates_validator(
        app_secret=app_secret, request_body=body, x_hub_signature=header
    )
