"""Shared fixtures for Pydantic AI integration tests."""

from collections.abc import AsyncIterator, Callable

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from platform_ai import AIOptions, ModelOptions, ProviderType


@pytest.fixture
def ollama_options() -> AIOptions:
    return AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="qwen3:0.6b"),
        embedding=ModelOptions(provider=ProviderType.OLLAMA, model="all-minilm"),
    )


@pytest.fixture
def text_model() -> Callable[[str], FunctionModel]:
    """Creates a model that always answers with fixed text."""

    def create(text: str) -> FunctionModel:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            return ModelResponse(parts=[TextPart(content=text)])

        return FunctionModel(respond)

    return create


@pytest.fixture
def echo_model() -> FunctionModel:
    """Answers with the text of the last user prompt, prefixed with ``echo:``."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        request = messages[-1]
        assert isinstance(request, ModelRequest)
        prompt = next(
            str(p.content) for p in reversed(request.parts) if p.part_kind == "user-prompt"
        )
        return ModelResponse(parts=[TextPart(content=f"echo: {prompt}")])

    return FunctionModel(respond)


@pytest.fixture
def tool_calling_model() -> Callable[[dict[str, str]], FunctionModel]:
    """Creates a model that calls the first available tool, then reports what the tool returned."""

    def create(arguments: dict[str, str]) -> FunctionModel:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            last = messages[-1]
            returned = [p for p in last.parts if isinstance(p, ToolReturnPart)]
            if returned:
                return ModelResponse(parts=[TextPart(content=f"tool said: {returned[0].content}")])
            return ModelResponse(
                parts=[ToolCallPart(tool_name=info.function_tools[0].name, args=arguments)]
            )

        return FunctionModel(respond)

    return create


def _last_prompt(messages: list[ModelMessage]) -> str:
    request = messages[-1]
    assert isinstance(request, ModelRequest)
    return next(str(p.content) for p in reversed(request.parts) if p.part_kind == "user-prompt")


@pytest.fixture
def streaming_echo_model() -> FunctionModel:
    """Streams ``echo: `` and then the last user prompt as two text chunks."""

    async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        yield "echo: "
        yield _last_prompt(messages)

    return FunctionModel(stream_function=stream)


@pytest.fixture
def streaming_tool_model() -> Callable[[str, str], FunctionModel]:
    """Creates a streaming model that calls ``tool_name`` once, then reports the tool result."""

    def create(tool_name: str, arguments: str) -> FunctionModel:
        async def stream(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[str | DeltaToolCalls]:
            returned = [p for p in messages[-1].parts if isinstance(p, ToolReturnPart)]
            if returned:
                yield "tool said: "
                yield str(returned[0].content)
                return
            yield {0: DeltaToolCall(name=tool_name, json_args=arguments, tool_call_id="call-1")}

        return FunctionModel(stream_function=stream)

    return create
