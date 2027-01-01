"""Workflows as Agent Framework agents.

Agent Framework wraps any workflow as an agent with ``Workflow.as_agent``. The helpers here add
the two cases that need glue: a plain async function and an orchestration of agents.
"""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Never

from agent_framework import (
    Agent,
    Message,
    Workflow,
    WorkflowAgent,
    WorkflowBuilder,
    WorkflowContext,
    executor,
)

from platform_ai import AgentOrchestrationType
from platform_ai_agent_framework.orchestration import (
    DEFAULT_MAX_ROUNDS,
    build_concurrent_workflow,
    build_group_chat_workflow,
    build_handoff_workflow,
    build_magentic_workflow,
    build_sequential_workflow,
)

type WorkflowRunner = Callable[[str], Awaitable[str]]


def _function_workflow(run: WorkflowRunner, *, name: str) -> Workflow:
    @executor(id=name)
    async def run_workflow(messages: list[Message], ctx: WorkflowContext[Never, str]) -> None:
        task = next((m.text for m in reversed(messages) if m.role == "user"), "")
        await ctx.yield_output(await run(task))

    return WorkflowBuilder(start_executor=run_workflow, name=name).build()


def workflow_as_agent(
    workflow: Workflow | WorkflowRunner,
    *,
    name: str,
    description: str | None = None,
) -> WorkflowAgent:
    """Wrap a workflow as an agent.

    Args:
        workflow: A workflow whose start executor accepts a list of messages, or an async function
            that answers the text of the latest user message.
        name: Agent name, also used to name tools derived from the agent.
        description: What the agent does, for tools and discovery.
    """
    resolved = (
        workflow if isinstance(workflow, Workflow) else _function_workflow(workflow, name=name)
    )
    return resolved.as_agent(name=name, description=description)


def orchestration_as_agent(  # noqa: PLR0913
    orchestration: AgentOrchestrationType,
    agents: Sequence[Agent[Any]],
    *,
    name: str,
    description: str | None = None,
    manager: Agent[Any] | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> WorkflowAgent | Agent[Any]:
    """Wrap an orchestration of agents as one agent.

    For ``HANDOFF`` the first agent is the router and the rest are specialists. ``MAGENTIC`` needs
    a ``manager`` agent. ``NORMAL`` returns the single agent unchanged.

    Raises:
        ValueError: When no agents are given, ``HANDOFF`` has no specialist, or ``MAGENTIC`` has
            no ``manager``.
    """
    if not agents:
        message = "At least 1 agent(s) required, got 0."
        raise ValueError(message)
    match orchestration:
        case AgentOrchestrationType.NORMAL:
            return agents[0]
        case AgentOrchestrationType.SEQUENTIAL:
            workflow = build_sequential_workflow(agents)
        case AgentOrchestrationType.CONCURRENT:
            workflow = build_concurrent_workflow(agents)
        case AgentOrchestrationType.HANDOFF:
            if len(agents) < 2:  # noqa: PLR2004
                message = "A handoff needs a router and at least 1 specialist."
                raise ValueError(message)
            workflow = build_handoff_workflow(agents[0], agents[1:])
        case AgentOrchestrationType.GROUP_CHAT:
            workflow = build_group_chat_workflow(agents, max_rounds=max_rounds)
        case AgentOrchestrationType.MAGENTIC:
            if manager is None:
                message = "A `manager` agent is required for a magentic orchestration."
                raise ValueError(message)
            workflow = build_magentic_workflow(agents, manager=manager, max_rounds=max_rounds)
    return workflow_as_agent(workflow, name=name, description=description)


__all__ = ["WorkflowRunner", "orchestration_as_agent", "workflow_as_agent"]
