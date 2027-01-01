from agent_framework import Agent

import platform_ai_agent_framework as framework
from eshop.prompts import (
    REVIEW_INSTRUCTIONS,
    ROUTER_INSTRUCTIONS,
    SUPPORT_INSTRUCTIONS,
    TOOL_DESCRIPTION,
    TRIAGE_PROMPT,
)
from platform_ai import A2uiSupport, AIOptions, ChatMessage, collect_text


def build_agents(options: AIOptions) -> tuple[Agent, Agent]:
    """Return the support assistant and the triage workflow agent."""
    assistant = framework.build_agent(
        options, name="support", instructions=A2uiSupport().instructions(SUPPORT_INSTRUCTIONS)
    )

    async def triage_task(task: str) -> str:
        message = ChatMessage(role="user", content=TRIAGE_PROMPT.format(task=task))
        return await collect_text(framework.agent_streamer(assistant)([message]))

    return assistant, framework.workflow_as_agent(triage_task, name="eshop_triage")


def build_reviewer(options: AIOptions) -> Agent:
    return framework.build_agent(options, name="reviewer", instructions=REVIEW_INSTRUCTIONS)


def build_tool_router(options: AIOptions) -> Agent:
    """Return an agent that calls the reviewer as a tool before answering."""
    reviewer = build_reviewer(options)
    return framework.build_agent(
        options,
        name="router",
        instructions=ROUTER_INSTRUCTIONS,
        tools=[framework.agent_as_tool(reviewer, description=TOOL_DESCRIPTION)],
    )


async def ask(agent: Agent, message: str) -> str:
    return await collect_text(
        framework.agent_streamer(agent)([ChatMessage(role="user", content=message)])
    )
