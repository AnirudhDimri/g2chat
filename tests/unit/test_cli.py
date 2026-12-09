"""Smoke tests for the installed public CLI."""

import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from g2chat import __version__
from g2chat.cli import app


def test_version() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"g2chat {__version__}"


def test_module_entrypoint() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "g2chat", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == f"g2chat {__version__}"


def test_init_refuses_to_overwrite(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["init", "--directory", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "LangGraphRunner" in (tmp_path / "app.py").read_text()
    env = tmp_path / ".env"
    env.write_text("WA_TOKEN=existing\n")
    assert runner.invoke(app, ["init", "--directory", str(tmp_path)]).exit_code == 1
    assert env.read_text() == "WA_TOKEN=existing\n"


def test_offline_chat_remembers_order() -> None:
    result = CliRunner().invoke(
        app, ["dev"], input="Where is order 1001?\nWhen will it arrive?\nhuman\n/quit\n"
    )
    assert result.exit_code == 0, result.output
    assert result.output.count("Order #1001 is shipped and is due Friday.") == 2
    assert "[No automated reply]" in result.output
