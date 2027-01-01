import asyncio

from eshop.agents import run_support, support_stream
from eshop.prompts import INSTRUCTIONS
from platform_ai import create_mcp_server, register_agent_as_mcp_tool, run_acp_agent


def run_mcp() -> None:
    server = create_mcp_server("eshop-support", instructions=INSTRUCTIONS)
    register_agent_as_mcp_tool(
        server, name="support", description="Handle an e-shop question", run=run_support
    )
    server.run()


def run_acp() -> None:
    asyncio.run(run_acp_agent(support_stream, name="eshop_support"))
