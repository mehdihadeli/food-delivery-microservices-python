"""Shared fixtures for Agent Framework integration tests."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

import pytest
from agent_framework import (
    BaseChatClient,
    ChatResponse,
    ChatResponseUpdate,
    Content,
    FunctionInvocationLayer,
    Message,
    ResponseStream,
)

from platform_ai import AIOptions, ModelOptions, ProviderType


class FakeChatClient(FunctionInvocationLayer, BaseChatClient):
    """Scripted chat client that supports function calling and streaming.

    It answers with ``reply`` (or ``echo: <last prompt>`` without one). With ``tool_call`` it first
    requests that tool, then answers ``tool said: <tool result>``.
    """

    def __init__(
        self,
        *,
        reply: str | None = None,
        tool_call: tuple[str, dict[str, Any]] | None = None,
    ) -> None:
        super().__init__()
        self.reply = reply
        self.tool_call = tool_call
        self.prompts: list[str] = []

    def _contents(self, messages: Sequence[Message]) -> list[Content]:
        last = messages[-1]
        self.prompts.append(last.text)
        if last.contents and last.contents[0].type == "function_result":
            return [Content.from_text(f"tool said: {last.contents[0].result}")]
        if self.tool_call is not None:
            name, arguments = self.tool_call
            return [Content.from_function_call(call_id="call-1", name=name, arguments=arguments)]
        return [Content.from_text(self.reply if self.reply is not None else f"echo: {last.text}")]

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any],
        **kwargs: Any,
    ) -> Awaitable[ChatResponse] | ResponseStream[ChatResponseUpdate, ChatResponse]:
        contents = self._contents(messages)
        if stream:

            async def updates() -> Any:
                for content in contents:
                    if content.type != "text":
                        yield ChatResponseUpdate(contents=[content], role="assistant")
                        continue
                    words = (content.text or "").split(" ")
                    for index, word in enumerate(words):
                        piece = word if index == len(words) - 1 else f"{word} "
                        yield ChatResponseUpdate(
                            contents=[Content.from_text(piece)], role="assistant"
                        )

            return ResponseStream(updates(), finalizer=ChatResponse.from_updates)

        async def respond() -> ChatResponse:
            return ChatResponse(messages=[Message(role="assistant", contents=contents)])

        return respond()


@pytest.fixture
def ollama_options() -> AIOptions:
    return AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="qwen3:0.6b"),
        embedding=ModelOptions(provider=ProviderType.OLLAMA, model="all-minilm"),
    )


@pytest.fixture
def echo_client() -> FakeChatClient:
    return FakeChatClient()


@pytest.fixture
def text_client() -> Callable[[str], FakeChatClient]:
    """Creates a client that always answers with fixed text."""

    def create(text: str) -> FakeChatClient:
        return FakeChatClient(reply=text)

    return create


@pytest.fixture
def tool_calling_client() -> Callable[..., FakeChatClient]:
    """Creates a client that calls ``tool_name`` once, then reports what the tool returned."""

    def create(tool_name: str, **arguments: Any) -> FakeChatClient:
        return FakeChatClient(tool_call=(tool_name, arguments))

    return create
