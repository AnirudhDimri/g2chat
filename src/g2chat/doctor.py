"""Read-only checks for a configured G2Chat deployment."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

import httpx

from g2chat.settings import Settings
from g2chat.store.repository import InboxRepository, create_engine


async def check_setup(settings: Settings, client: httpx.AsyncClient) -> list[tuple[str, str, str]]:
    base = f"https://graph.facebook.com/{settings.wa_api_version}"
    headers = (
        {"Authorization": f"Bearer {settings.wa_token.get_secret_value()}"}
        if settings.wa_token
        else {}
    )

    async def phone_access() -> bool:
        response = await client.get(
            f"{base}/{settings.wa_phone_id}", params={"fields": "id"}, headers=headers
        )
        data: Any = response.json()
        return response.is_success and data.get("id") == settings.wa_phone_id

    async def webhook() -> bool:
        challenge = uuid4().hex
        url = httpx.URL(settings.wa_callback_url or "")
        if url.scheme != "https" or not url.host or url.userinfo:
            return False
        response = await client.get(
            url,
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": settings.wa_verify_token.get_secret_value(),
                "hub.challenge": challenge,
            },
            follow_redirects=False,
        )
        return response.status_code == 200 and response.text == challenge

    async def template() -> bool:
        params = {"fields": "name,language,status", "name": settings.fallback_template_name or ""}
        seen: set[str] = set()
        while True:
            response = await client.get(
                f"{base}/{settings.wa_waba_id}/message_templates", params=params, headers=headers
            )
            if not response.is_success:
                return False
            page: Any = response.json()
            if any(
                item.get("name") == settings.fallback_template_name
                and item.get("language") == settings.fallback_template_lang
                and item.get("status") == "APPROVED"
                for item in page.get("data", [])
            ):
                return True
            paging = page.get("paging", {})
            cursor = paging.get("cursors", {}).get("after")
            if not paging.get("next") or not isinstance(cursor, str) or cursor in seen:
                return False
            seen.add(cursor)
            params["after"] = cursor

    async def database() -> bool:
        engine = create_engine(settings.database_url)
        try:
            await InboxRepository(engine).ready()
        finally:
            await engine.dispose()
        return True

    async def run(
        name: str, check: Callable[[], Awaitable[bool]], failure: str
    ) -> tuple[str, str, str]:
        try:
            if await check():
                return name, "PASS", ""
        except Exception:
            # Driver and HTTP errors may include credential-bearing URLs or settings.
            pass
        return name, "FAIL", failure

    return [
        await run("Database", database, "Check DATABASE_URL and run g2chat migrate."),
        await run("Meta token", phone_access, "Check WA_TOKEN and WA_PHONE_ID.")
        if settings.wa_token and settings.wa_token.get_secret_value().strip()
        else ("Meta token", "FAIL", "Set WA_TOKEN."),
        await run("Webhook", webhook, "Check WA_CALLBACK_URL, server, and WA_VERIFY_TOKEN.")
        if settings.wa_callback_url
        else ("Webhook", "SKIP", "Set WA_CALLBACK_URL to check the public callback."),
        await run(
            "Template", template, "Check WABA access and the approved template name/language."
        )
        if settings.out_of_window_policy == "template"
        else ("Template", "SKIP", "Fallback templates are disabled."),
    ]
