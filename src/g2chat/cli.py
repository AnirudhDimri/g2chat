"""Command-line entry point."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from pydantic_settings import BaseSettings, SettingsConfigDict

from g2chat import __version__

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)

STARTER_APP = """from g2chat import G2Chat
from g2chat.runners import LangGraphRunner
from g2chat.demo.order_status import build_graph

app = G2Chat(runner=LangGraphRunner(build_graph, escalation_tool=True)).fastapi_app
"""
STARTER_ENV = """WA_PHONE_ID=
WA_APP_SECRET=
WA_VERIFY_TOKEN=
WA_TOKEN=
WA_WABA_ID=
WA_CALLBACK_URL=
DATABASE_URL=sqlite+aiosqlite:///./wagent.db
"""


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    database_url: str = "sqlite+aiosqlite:///./wagent.db"


def _version(value: bool) -> None:
    if value:
        typer.echo(f"g2chat {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Connect a LangGraph agent to WhatsApp."""


@app.command("init")
def init_project(directory: Path = Path(".")) -> None:
    """Create app.py and .env with a working sample graph and credential placeholders."""
    files = {directory / "app.py": STARTER_APP, directory / ".env": STARTER_ENV}
    if any(path.exists() or path.is_symlink() for path in files):
        typer.echo("app.py or .env already exists. Choose an empty directory.", err=True)
        raise typer.Exit(1)
    created: list[Path] = []
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for path, content in files.items():
            with path.open("x", encoding="utf-8") as file:
                created.append(path)
                file.write(content)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        typer.echo("Could not create starter files.", err=True)
        raise typer.Exit(1) from None
    typer.echo("Created app.py and .env.")


@app.command()
def migrate() -> None:
    """Apply the bundled database migrations."""
    from g2chat.store.migrate import upgrade_database

    try:
        upgrade_database(DatabaseSettings().database_url)
    except Exception:
        typer.echo("Migration failed. Check DATABASE_URL and database access.", err=True)
        raise typer.Exit(1) from None
    typer.echo("Database is at the latest revision.")


@app.command()
def doctor() -> None:
    """Check configuration, database, Meta access, and the webhook without sending messages."""
    import httpx
    from pydantic import ValidationError

    from g2chat import Settings
    from g2chat.doctor import check_setup

    try:
        settings = Settings()  # pyright: ignore[reportCallIssue]
    except ValidationError as error:
        for issue in error.errors(include_input=False, include_context=False, include_url=False):
            path = ".".join(str(part).upper() for part in issue["loc"]) or "settings"
            typer.echo(f"FAIL {path} — {issue['msg']}", err=True)
        raise typer.Exit(1) from None

    async def report() -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            checks = await check_setup(settings, client)
        typer.echo("PASS Environment")
        for name, status, detail in checks:
            typer.echo(f"{status} {name}" + (f" — {detail}" if detail else ""))
        return all(status != "FAIL" for _, status, _ in checks)

    if not asyncio.run(report()):
        raise typer.Exit(1)


@app.command()
def dev() -> None:
    """Chat with the sample LangGraph agent in an offline WhatsApp simulator."""
    from g2chat.demo.simulator import local_simulator

    async def chat() -> None:
        async with local_simulator() as simulator:
            typer.echo("Offline order support. Try: Where is order 1001? Type /quit to exit.")
            while True:
                try:
                    message = (await asyncio.to_thread(input, "You: ")).strip()
                except EOFError:
                    break
                if message == "/quit":
                    break
                if message:
                    replies = await simulator.send(message)
                    typer.echo("\n".join(replies) or "[No automated reply]")

    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        pass


@app.command()
def simulate(
    messages: Annotated[list[str], typer.Argument(help="One or more inbound messages.")],
) -> None:
    """Send scripted messages through the offline simulator as one conversation."""
    from g2chat.demo.simulator import local_simulator

    async def replay() -> None:
        async with local_simulator() as simulator:
            for message in messages:
                replies = await simulator.send(message)
                typer.echo("\n".join(replies) or "[No automated reply]")

    asyncio.run(replay())


@app.command()
def purge(
    wa_id: Annotated[str, typer.Option("--wa-id", help="Sender identifier to erase.")],
) -> None:
    """Erase this sender's conversations and persisted LangGraph memory."""
    from sqlalchemy import select

    from g2chat.store.erasure import ErasureService
    from g2chat.store.models import Conversation
    from g2chat.store.repository import InboxRepository, create_engine

    async def erase() -> int:
        settings = DatabaseSettings()
        engine = create_engine(settings.database_url)
        try:
            inbox = InboxRepository(engine)
            async with inbox.sessions() as session:
                ids = list(
                    (
                        await session.scalars(
                            select(Conversation.id).where(Conversation.wa_id == wa_id)
                        )
                    ).all()
                )
            service = ErasureService(inbox, settings.database_url)
            count = 0
            for conversation_id in ids:
                count += int(await service.erase(conversation_id))
            return count
        finally:
            await engine.dispose()

    try:
        count = asyncio.run(erase())
    except Exception:
        typer.echo(
            "Erasure incomplete or conversation busy. Retry after active work finishes.", err=True
        )
        raise typer.Exit(1) from None
    typer.echo(f"Erased {count} conversation(s).")
