"""Tests for the embedder and text generator adapters."""

from pydantic_ai import Agent
from pydantic_ai.embeddings import Embedder
from pydantic_ai.embeddings.test import TestEmbeddingModel
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from platform_ai import ChatMessage
from platform_ai_pydantic_ai import (
    PydanticAIEmbedder,
    PydanticAITextGenerator,
    to_message_history,
)


async def should_return_vector_of_model_dimensions_when_embedding_one_text() -> None:
    embedder = PydanticAIEmbedder(Embedder(TestEmbeddingModel(dimensions=4)))

    vector = await embedder.embed("hello")

    assert len(vector) == 4
    assert all(isinstance(v, float) for v in vector)


async def should_keep_order_when_embedding_many_texts() -> None:
    embedder = PydanticAIEmbedder(Embedder(TestEmbeddingModel(dimensions=3)))

    vectors = await embedder.embed_many(["a", "b", "c"])

    assert len(vectors) == 3
    assert all(len(v) == 3 for v in vectors)


async def should_return_empty_list_when_embedding_no_texts() -> None:
    embedder = PydanticAIEmbedder(Embedder(TestEmbeddingModel()))

    assert await embedder.embed_many([]) == []


def should_merge_consecutive_requests_when_converting_messages() -> None:
    history = to_message_history(
        [
            ChatMessage(role="system", content="be brief"),
            ChatMessage(role="user", content="hi"),
            ChatMessage(role="assistant", content="hello"),
            ChatMessage(role="user", content="and now?"),
        ]
    )

    assert len(history) == 3
    first, second, third = history
    assert isinstance(first, ModelRequest)
    assert [type(p) for p in first.parts] == [SystemPromptPart, UserPromptPart]
    assert isinstance(second, ModelResponse)
    assert isinstance(second.parts[0], TextPart)
    assert isinstance(third, ModelRequest)


async def should_pass_conversation_to_model_when_generating_text() -> None:
    seen: list[list[ModelMessage]] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(messages)
        return ModelResponse(parts=[TextPart(content="explained")])

    generator = PydanticAITextGenerator(Agent(FunctionModel(respond)))

    answer = await generator.generate(
        [
            ChatMessage(role="system", content="rules"),
            ChatMessage(role="system", content="User searched for: shoes"),
        ]
    )

    assert answer == "explained"
    request = seen[0][0]
    assert isinstance(request, ModelRequest)
    assert [str(getattr(p, "content", "")) for p in request.parts] == [
        "rules",
        "User searched for: shoes",
    ]
