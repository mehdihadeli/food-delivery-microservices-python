"""Tests for the embedding and text-generation adapters."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from platform_ai import ChatMessage
from platform_ai_agent_framework import (
    AgentFrameworkEmbedder,
    AgentFrameworkTextGenerator,
    to_framework_messages,
)


class StubEmbeddingClient:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def get_embeddings(self, values: list[str]) -> list[Any]:
        self.calls.append(values)
        return [SimpleNamespace(vector=[float(len(value)), 1.0]) for value in values]


async def should_embed_single_text_when_calling_embed() -> None:
    embedder = AgentFrameworkEmbedder(StubEmbeddingClient())

    assert await embedder.embed("abc") == [3.0, 1.0]


async def should_keep_order_when_embedding_many_texts() -> None:
    client = StubEmbeddingClient()
    embedder = AgentFrameworkEmbedder(client)

    vectors = await embedder.embed_many(["a", "bbb"])

    assert vectors == [[1.0, 1.0], [3.0, 1.0]]
    assert client.calls == [["a", "bbb"]]


async def should_skip_client_when_embedding_no_texts() -> None:
    client = StubEmbeddingClient()

    assert await AgentFrameworkEmbedder(client).embed_many([]) == []
    assert client.calls == []


def should_convert_roles_and_text_when_building_framework_messages() -> None:
    messages = to_framework_messages(
        [ChatMessage(role="system", content="be brief"), ChatMessage(role="user", content="hi")]
    )

    assert [message.role for message in messages] == ["system", "user"]
    assert [message.text for message in messages] == ["be brief", "hi"]


async def should_return_model_text_when_generating(text_client: Callable[[str], Any]) -> None:
    generator = AgentFrameworkTextGenerator(text_client("done"))

    assert await generator.generate([ChatMessage(role="user", content="go")]) == "done"
