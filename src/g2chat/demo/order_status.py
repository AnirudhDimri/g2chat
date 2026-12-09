"""An offline order-support graph shipped with the simulator and starter."""

import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph  # pyright: ignore[reportMissingTypeStubs]

from g2chat.runners import escalate_to_human

ORDER_NUMBER = re.compile(r"\b\d{4}\b")


@tool
def lookup_order(order_number: str) -> str:
    """Find a sample order by its four-digit order number."""
    statuses = {"1001": "shipped and is due Friday", "1002": "being packed"}
    status = statuses.get(order_number)
    if status is None:
        return f"I couldn't find sample order #{order_number}. Try #1001 or #1002."
    return f"Order #{order_number} is {status}."


async def answer(state: MessagesState) -> dict[str, list[AIMessage]]:
    messages = [message.text for message in state["messages"] if isinstance(message, HumanMessage)]
    if messages[-1].strip().casefold() in {"human", "agent", "person"}:
        await escalate_to_human.ainvoke({"reason": "Customer requested an operator"})
        return {"messages": []}
    order_number = ORDER_NUMBER.search("\n".join(reversed(messages)))
    if order_number:
        reply = str(await lookup_order.ainvoke({"order_number": order_number[0]}))
    else:
        reply = "What's your four-digit order number? Try #1001 or #1002."
    return {"messages": [AIMessage(content=reply)]}


def build_graph(checkpointer: BaseCheckpointSaver[Any]) -> Any:
    graph: Any = StateGraph(MessagesState)
    graph.add_node("order_support", answer)
    graph.add_edge(START, "order_support")
    graph.add_edge("order_support", END)
    return graph.compile(checkpointer=checkpointer)
