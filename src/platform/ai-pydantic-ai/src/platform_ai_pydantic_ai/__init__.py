"""Pydantic AI integration: models, agents, workflows as agents, MCP, A2A, AG-UI, ACP, A2UI."""

from platform_ai_pydantic_ai.adapters import (
    PydanticAIEmbedder,
    PydanticAITextGenerator,
    to_message_history,
)
from platform_ai_pydantic_ai.agents import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    agent_as_tool,
    build_agent,
    create_mcp_toolset,
    create_mcp_toolsets,
    remote_agent_as_tool,
    remote_card_as_tool,
)
from platform_ai_pydantic_ai.di import PydanticAIProvider
from platform_ai_pydantic_ai.hosting import (
    map_agent_a2a,
    map_agent_agui,
    register_agent,
    serve_agent_acp,
)
from platform_ai_pydantic_ai.models import (
    create_chat_model,
    create_embedder,
    create_model_settings,
    create_provider,
)
from platform_ai_pydantic_ai.orchestration import (
    DEFAULT_MAX_ROUNDS,
    AgentTurn,
    OrchestrationResult,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_orchestration,
    run_sequential,
)
from platform_ai_pydantic_ai.streaming import agent_streamer
from platform_ai_pydantic_ai.workflows import (
    WorkflowRunner,
    orchestration_as_agent,
    workflow_as_agent,
)

__all__ = [
    "DEFAULT_MAX_ROUNDS",
    "LOCAL_AGENT_TOOL_SUFFIX",
    "REMOTE_AGENT_TOOL_SUFFIX",
    "AgentTurn",
    "OrchestrationResult",
    "PydanticAIEmbedder",
    "PydanticAIProvider",
    "PydanticAITextGenerator",
    "WorkflowRunner",
    "agent_as_tool",
    "agent_streamer",
    "build_agent",
    "create_chat_model",
    "create_embedder",
    "create_mcp_toolset",
    "create_mcp_toolsets",
    "create_model_settings",
    "create_provider",
    "map_agent_a2a",
    "map_agent_agui",
    "orchestration_as_agent",
    "register_agent",
    "remote_agent_as_tool",
    "remote_card_as_tool",
    "run_concurrent",
    "run_group_chat",
    "run_handoff",
    "run_orchestration",
    "run_sequential",
    "serve_agent_acp",
    "to_message_history",
    "workflow_as_agent",
]
