"""Reliable WhatsApp delivery for agents (under development)."""

from importlib.metadata import version

from g2chat.app import G2Chat
from g2chat.settings import Settings

__version__ = version("g2chat")
__all__ = ["Settings", "G2Chat", "__version__"]
