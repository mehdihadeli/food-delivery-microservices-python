from collections.abc import AsyncIterator, Sequence

from eshop.catalog import PRODUCTS
from platform_ai import (
    AgentStreamEvent,
    ChatMessage,
    TextDelta,
    collect_text,
)


async def support_stream(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
    """Answer support questions from the catalog without a model or network."""
    question = messages[-1].content if messages else ""
    mentioned = [product for product in PRODUCTS if product.name.lower() in question.lower()]
    if mentioned:
        product = mentioned[0]
        price = product.price_cents / 100
        yield TextDelta(f"{product.name} costs {price:.2f} EUR. {product.description}")
        return
    yield TextDelta(
        f"Thanks for your message. Please share your order number. You wrote: {question}"
    )


async def run_support(task: str) -> str:
    return await collect_text(support_stream([ChatMessage(role="user", content=task)]))
