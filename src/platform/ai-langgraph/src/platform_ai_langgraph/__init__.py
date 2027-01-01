"""LangChain and LangGraph integration: agents, workflow agents, MCP, A2A, AG-UI, ACP, A2UI."""

from langgraph_swarm import create_handoff_tool as create_swarm_handoff_tool

from platform_ai_langgraph.adapters import (
    LangChainEmbedder,
    LangChainTextGenerator,
    message_text,
    to_langchain_messages,
)
from platform_ai_langgraph.agents import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    Agent,
    agent_as_tool,
    build_agent,
    create_mcp_tools,
    remote_agent_as_tool,
    remote_card_as_tool,
    run_agent,
)
from platform_ai_langgraph.di import LangChainProvider
from platform_ai_langgraph.hosting import (
    map_agent_a2a,
    map_agent_agui,
    register_agent,
    serve_agent_acp,
)
from platform_ai_langgraph.models import create_chat_model, create_embeddings
from platform_ai_langgraph.orchestration import (
    DEFAULT_MAX_ROUNDS,
    AgentTurn,
    OrchestrationResult,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_orchestration,
    run_sequential,
    run_swarm,
)
from platform_ai_langgraph.streaming import agent_streamer
from platform_ai_langgraph.workflows import (
    WorkflowRunner,
    orchestration_as_agent,
    workflow_as_agent,
)

__all__ = [
    "DEFAULT_MAX_ROUNDS",
    "LOCAL_AGENT_TOOL_SUFFIX",
    "REMOTE_AGENT_TOOL_SUFFIX",
    "Agent",
    "AgentTurn",
    "LangChainEmbedder",
    "LangChainProvider",
    "LangChainTextGenerator",
    "OrchestrationResult",
    "WorkflowRunner",
    "agent_as_tool",
    "agent_streamer",
    "build_agent",
    "create_chat_model",
    "create_embeddings",
    "create_mcp_tools",
    "create_swarm_handoff_tool",
    "map_agent_a2a",
    "map_agent_agui",
    "message_text",
    "orchestration_as_agent",
    "register_agent",
    "remote_agent_as_tool",
    "remote_card_as_tool",
    "run_agent",
    "run_concurrent",
    "run_group_chat",
    "run_handoff",
    "run_orchestration",
    "run_sequential",
    "run_swarm",
    "serve_agent_acp",
    "to_langchain_messages",
    "workflow_as_agent",
]
