"""Tests for workflows as agents, ACP, AG-UI and A2UI hosting."""

import json
import sys
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from acp import PROTOCOL_VERSION, spawn_agent_process
from acp.schema import TextContentBlock
from ag_ui.core import RunAgentInput
from fastapi import FastAPI

from platform_ai import (
    A2uiSupport,
    AgentOrchestrationType,
    AIOptions,
    ChatMessage,
    collect_text,
)
from platform_ai_agent_framework import (
    agent_as_tool,
    agent_streamer,
    build_agent,
    build_sequential_workflow,
    map_agent_agui,
    orchestration_as_agent,
    serve_agent_acp,
    workflow_as_agent,
)

USER_HI = [ChatMessage(role="user", content="hi")]


async def _shout(task: str) -> str:
    return task.upper()


def _agent(name: str, client: Any) -> Any:
    return build_agent(AIOptions(), name=name, instructions=f"You are {name}.", client=client)


async def should_answer_with_workflow_when_running_function_workflow_agent() -> None:
    agent = workflow_as_agent(_shout, name="shouter", description="Shouts")

    response = await agent.run("hello")

    assert response.text == "HELLO"
    assert (agent.name, agent.description) == ("shouter", "Shouts")


async def should_stream_workflow_answer_when_streaming_workflow_agent() -> None:
    agent = workflow_as_agent(_shout, name="shouter")

    assert await collect_text(agent_streamer(agent)(USER_HI)) == "HI"


async def should_use_latest_prompt_when_workflow_agent_has_history() -> None:
    agent = workflow_as_agent(_shout, name="shouter")

    text = await collect_text(
        agent_streamer(agent)(
            [
                ChatMessage(role="user", content="one"),
                ChatMessage(role="assistant", content="ONE"),
                ChatMessage(role="user", content="two"),
            ]
        )
    )

    assert text == "TWO"


async def should_wrap_existing_workflow_when_given_a_workflow(echo_client: Any) -> None:
    workflow = build_sequential_workflow([_agent("writer", echo_client)])

    agent = workflow_as_agent(workflow, name="pipeline")

    assert agent.name == "pipeline"
    assert "echo:" in await collect_text(agent_streamer(agent)(USER_HI))


async def should_run_orchestration_when_wrapped_as_agent(echo_client: Any) -> None:
    agent = orchestration_as_agent(
        AgentOrchestrationType.SEQUENTIAL,
        [_agent("writer", echo_client), _agent("editor", echo_client)],
        name="pipeline",
    )

    assert "echo:" in await collect_text(agent_streamer(agent)(USER_HI))
    assert agent.name == "pipeline"


async def should_return_the_agent_when_wrapping_normal_orchestration(echo_client: Any) -> None:
    solo = _agent("solo", echo_client)

    agent = orchestration_as_agent(AgentOrchestrationType.NORMAL, [solo], name="ignored")

    assert agent is solo


async def should_reject_orchestration_agent_when_no_agents_are_given() -> None:
    with pytest.raises(ValueError, match="At least 1"):
        orchestration_as_agent(AgentOrchestrationType.NORMAL, [], name="empty")


async def should_require_specialist_when_wrapping_handoff_orchestration(
    echo_client: Any,
) -> None:
    with pytest.raises(ValueError, match="router and at least 1 specialist"):
        orchestration_as_agent(
            AgentOrchestrationType.HANDOFF, [_agent("router", echo_client)], name="team"
        )


async def should_require_manager_when_wrapping_magentic_orchestration(
    echo_client: Any,
) -> None:
    with pytest.raises(ValueError, match="`manager` agent is required"):
        orchestration_as_agent(
            AgentOrchestrationType.MAGENTIC, [_agent("a", echo_client)], name="plan"
        )


async def should_call_workflow_as_tool_when_another_agent_delegates(
    tool_calling_client: Callable[..., Any],
) -> None:
    workflow = workflow_as_agent(_shout, name="shouter", description="Shouts")
    tool = agent_as_tool(workflow)
    caller = build_agent(
        AIOptions(),
        name="caller",
        instructions="x",
        client=tool_calling_client(tool.name, task="ping"),
        tools=[tool],
    )

    response = await caller.run("go")

    assert response.text == "tool said: PING"


def _run_input(text: str) -> dict[str, object]:
    return RunAgentInput.model_validate(
        {
            "threadId": "t",
            "runId": "r",
            "state": {},
            "messages": [{"id": "1", "role": "user", "content": text}],
            "tools": [],
            "context": [],
            "forwardedProps": {},
        }
    ).model_dump(mode="json", by_alias=True)


async def _post_agui(app: FastAPI, text: str) -> list[dict[str, object]]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/agui", json=_run_input(text))
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


async def should_stream_agui_events_when_agent_is_mapped(
    text_client: Callable[[str], Any],
) -> None:
    app = FastAPI()
    map_agent_agui(app, agent=_agent("writer", text_client("one two")), path="/agui")

    events = await _post_agui(app, "hi")

    assert events[0]["type"] == "RUN_STARTED"
    assert "".join(str(e["delta"]) for e in events if e["type"] == "TEXT_MESSAGE_CONTENT") == (
        "one two"
    )
    assert events[-1]["type"] == "RUN_FINISHED"


async def should_serve_workflow_agent_over_agui_when_mapped() -> None:
    app = FastAPI()
    map_agent_agui(app, agent=workflow_as_agent(_shout, name="shouter"), path="/agui")

    events = await _post_agui(app, "quiet")

    assert [e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT"] == ["QUIET"]


async def should_emit_a2ui_surface_when_model_writes_ui() -> None:
    async def build_ui(task: str) -> str:
        return 'Here <a2ui>root = Column([Text("Hello")])</a2ui>'

    app = FastAPI()
    map_agent_agui(
        app,
        agent=workflow_as_agent(build_ui, name="ui"),
        path="/agui",
        a2ui=A2uiSupport(),
    )

    events = await _post_agui(app, "show ui")

    surfaces = [e for e in events if e["type"] == "ACTIVITY_SNAPSHOT"]
    assert surfaces
    assert surfaces[0]["activityType"] == "a2ui-surface"
    text = "".join(str(e["delta"]) for e in events if e["type"] == "TEXT_MESSAGE_CONTENT")
    assert "<a2ui>" not in text


async def should_require_name_when_serving_unnamed_agent_over_acp(echo_client: Any) -> None:
    agent = _agent("x", echo_client)
    agent.name = None

    with pytest.raises(ValueError, match="needs a name"):
        await serve_agent_acp(agent)


_ACP_SCRIPT = """
import asyncio
from platform_ai_agent_framework import serve_agent_acp, workflow_as_agent

async def shout(task):
    return task.upper()

asyncio.run(serve_agent_acp(workflow_as_agent(shout, name="shouter")))
"""


class _RecordingClient:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def session_update(self, session_id: str, update: object, **kwargs: object) -> None:
        content = getattr(update, "content", None)
        self.texts.append(getattr(content, "text", ""))


async def should_serve_workflow_agent_over_acp_when_run_on_stdio() -> None:
    client = _RecordingClient()

    async with spawn_agent_process(client, sys.executable, "-c", _ACP_SCRIPT) as (conn, _):  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
        initialized = await conn.initialize(protocol_version=PROTOCOL_VERSION)
        session = await conn.new_session(cwd=".")
        response = await conn.prompt(
            prompt=[TextContentBlock(text="hello", type="text")],
            session_id=session.session_id,
        )

    assert initialized.agent_info is not None
    assert initialized.agent_info.name == "shouter"
    assert response.stop_reason == "end_turn"
    assert client.texts == ["HELLO"]
