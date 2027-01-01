import platform_ai_pydantic_ai as framework
from eshop.agents import ask, build_agents, build_reviewer, build_tool_router
from platform_ai import AgentOrchestrationType, AIOptions


async def run_local(mode: str, options: AIOptions, message: str) -> None:
    """Run one local mode and print the answer; serve, acp and mcp are handled by main."""
    assistant, triage = build_agents(options)
    if mode == "chat":
        print(await ask(assistant, message))  # noqa: T201 CLI output
    elif mode == "workflow":
        print(await ask(triage, message))  # noqa: T201 CLI output
    elif mode == "team":
        reviewer = build_reviewer(options)
        result = await framework.run_orchestration(
            AgentOrchestrationType.SEQUENTIAL, [assistant, reviewer], message
        )
        for turn in result.turns:
            print(f"{turn.agent}: {turn.text}")  # noqa: T201 CLI output
    else:
        print(await ask(build_tool_router(options), message))  # noqa: T201 CLI output
