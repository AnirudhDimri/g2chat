"""Tool that asks G2Chat to transfer a LangGraph turn to a human."""

from contextvars import ContextVar
from dataclasses import dataclass

from langchain_core.tools import tool


@dataclass
class Escalation:
    requested: bool = False


current_escalation: ContextVar[Escalation | None] = ContextVar("current_escalation", default=None)


@tool(response_format="content_and_artifact")
async def escalate_to_human(reason: str) -> tuple[str, str | None]:
    """Transfer the conversation to a human operator and explain why."""
    escalation = current_escalation.get()
    if escalation is None:
        return "Human handoff is unavailable.", None
    escalation.requested = True
    return "Human handoff requested.", "wagent.handoff"
