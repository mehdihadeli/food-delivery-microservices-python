import asyncio

from pydantic_ai import Agent

import platform_ai_pydantic_ai as framework
from eshop.agents import ask
from eshop.prompts import SUPPORT_INSTRUCTIONS
from platform_ai import create_mcp_server, register_agent_as_mcp_tool


def run_mcp(triage: Agent[None, str]) -> None:
    server = create_mcp_server("eshop-support")

    async def run(task: str) -> str:
        return await ask(triage, task)

    register_agent_as_mcp_tool(
        server, name="eshop_triage", description=SUPPORT_INSTRUCTIONS, run=run
    )
    server.run()


def run_acp(triage: Agent[None, str]) -> None:
    asyncio.run(framework.serve_agent_acp(triage))
