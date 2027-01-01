import asyncio

import platform_ai_langgraph as framework
from eshop.prompts import SUPPORT_INSTRUCTIONS
from platform_ai import (
    ChatMessage,
    collect_text,
    create_mcp_server,
    register_agent_as_mcp_tool,
)


def run_mcp(triage: framework.Agent) -> None:
    server = create_mcp_server("eshop-support")

    async def run(task: str) -> str:
        return await collect_text(
            framework.agent_streamer(triage)([ChatMessage(role="user", content=task)])
        )

    register_agent_as_mcp_tool(
        server, name="eshop_triage", description=SUPPORT_INSTRUCTIONS, run=run
    )
    server.run()


def run_acp(triage: framework.Agent) -> None:
    asyncio.run(framework.serve_agent_acp(triage))
