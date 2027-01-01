"""Workflows as Pydantic AI agents.

A workflow is anything that turns a task into an answer: an orchestration of several agents, a
``pydantic-graph`` run or plain code. ``workflow_as_agent`` wraps it in a real Pydantic AI ``Agent``
(a function model), so the workflow can be called as a tool, hosted over A2A, AG-UI or ACP and
registered like any other agent.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from platform_ai import AgentOrchestrationType
from platform_ai_pydantic_ai.orchestration import DEFAULT_MAX_ROUNDS, TextAgent, run_orchestration

type WorkflowRunner = Callable[[str], Awaitable[str]]


def _task(messages: list[ModelMessage]) -> str:
    """Return the text of the latest user prompt."""
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            prompts = [
                part.content if isinstance(part.content, str) else str(part.content)
                for part in message.parts
                if part.part_kind == "user-prompt"
            ]
            if prompts:
                return "\n".join(prompts)
    return ""


def workflow_as_agent(
    run: WorkflowRunner,
    *,
    name: str,
    description: str | None = None,
) -> Agent[None, str]:
    """Wrap a workflow as an agent that answers every prompt with ``run``.

    Args:
        run: Runs the workflow for the text of the latest user prompt and returns its answer.
        name: Agent name, also used to name tools derived from the agent.
        description: What the workflow does; shown to agents that can call it as a tool.
    """

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:  # noqa: ARG001
        return ModelResponse(parts=[TextPart(content=await run(_task(messages)))])

    async def respond_stream(
        messages: list[ModelMessage],
        info: AgentInfo,  # noqa: ARG001
    ) -> AsyncIterator[str]:
        yield await run(_task(messages))

    return Agent(
        FunctionModel(respond, stream_function=respond_stream, model_name=name),
        name=name,
        description=description,
    )


def orchestration_as_agent(
    orchestration: AgentOrchestrationType,
    agents: Sequence[TextAgent],
    *,
    name: str,
    description: str | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> Agent[None, str]:
    """Wrap an orchestration of agents as one agent.

    The orchestration runs for every prompt; its final answer is the agent's answer. See
    ``run_orchestration`` for how each orchestration uses the agents.

    Raises:
        ValueError: When no agents are given.
    """
    if not agents:
        message = "At least 1 agent(s) required, got 0."
        raise ValueError(message)

    async def run(task: str) -> str:
        result = await run_orchestration(orchestration, agents, task, max_rounds=max_rounds)
        return result.output

    return workflow_as_agent(run, name=name, description=description)


__all__ = ["WorkflowRunner", "orchestration_as_agent", "workflow_as_agent"]
