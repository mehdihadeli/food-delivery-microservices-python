"""Shared fixtures for LangChain / LangGraph integration tests."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable
from pydantic import Field

from platform_ai import AIOptions, ModelOptions, ProviderType


class FakeChatModel(BaseChatModel):
    """Scripted chat model that supports tool binding.

    It answers with ``reply`` (or ``echo: <last prompt>`` without one). With ``tool_call`` it first
    requests that tool, then answers ``final`` (or ``tool said: <tool result>``).
    """

    reply: str | None = None
    tool_call: dict[str, Any] | None = None
    final: str | None = None
    prompts: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Runnable[Any, Any]:
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        last = messages[-1]
        text = last.content if isinstance(last.content, str) else str(last.content)
        self.prompts.append(text)
        if isinstance(last, ToolMessage) and self.tool_call is not None:
            message = AIMessage(content=self.final or f"tool said: {text}")
        elif self.tool_call is not None:
            message = AIMessage(content="", tool_calls=[self.tool_call])
        else:
            message = AIMessage(content=self.reply if self.reply is not None else f"echo: {text}")
        return ChatResult(generations=[ChatGeneration(message=message)])


class ChunkingChatModel(FakeChatModel):
    """``FakeChatModel`` that streams its answer word by word and its tool call as one chunk."""

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        message = self._generate(messages, stop, run_manager, **kwargs).generations[0].message
        assert isinstance(message, AIMessage)
        for call in message.tool_calls:
            chunk = AIMessageChunk(
                content="",
                tool_call_chunks=[
                    {
                        "name": call["name"],
                        "args": json.dumps(call["args"]),
                        "id": call["id"],
                        "index": 0,
                    }
                ],
            )
            yield ChatGenerationChunk(message=chunk)
        text = message.content if isinstance(message.content, str) else ""
        words = text.split(" ")
        for index, word in enumerate(words if text else []):
            piece = word if index == len(words) - 1 else f"{word} "
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


@pytest.fixture
def ollama_options() -> AIOptions:
    return AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="qwen3:0.6b"),
        embedding=ModelOptions(provider=ProviderType.OLLAMA, model="all-minilm"),
    )


@pytest.fixture
def echo_model() -> FakeChatModel:
    return FakeChatModel()


@pytest.fixture
def text_model() -> Callable[[str], FakeChatModel]:
    """Creates a model that always answers with fixed text."""

    def create(text: str) -> FakeChatModel:
        return FakeChatModel(reply=text)

    return create


@pytest.fixture
def tool_calling_model() -> Callable[..., FakeChatModel]:
    """Creates a model that calls ``tool_name`` once, then reports what the tool returned."""

    def create(
        tool_name: str, arguments: dict[str, Any], *, final: str | None = None
    ) -> FakeChatModel:
        return FakeChatModel(
            tool_call={"name": tool_name, "args": arguments, "id": "call-1"},
            final=final,
        )

    return create


@pytest.fixture
def chunking_model() -> Callable[[str], ChunkingChatModel]:
    """Creates a model that streams a fixed answer word by word."""

    def create(text: str) -> ChunkingChatModel:
        return ChunkingChatModel(reply=text)

    return create


@pytest.fixture
def chunking_tool_model() -> Callable[..., ChunkingChatModel]:
    """Creates a streaming model that calls ``tool_name`` once, then reports the tool result."""

    def create(tool_name: str, arguments: dict[str, Any]) -> ChunkingChatModel:
        return ChunkingChatModel(tool_call={"name": tool_name, "args": arguments, "id": "call-1"})

    return create
