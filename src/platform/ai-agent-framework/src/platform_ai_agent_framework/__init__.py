"""Microsoft Agent Framework integration: agents, workflow agents, MCP, A2A, AG-UI, ACP, A2UI."""

from platform_ai_agent_framework.adapters import (
    AgentFrameworkEmbedder,
    AgentFrameworkTextGenerator,
    to_framework_messages,
)
from platform_ai_agent_framework.agents import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    agent_as_tool,
    build_agent,
    create_mcp_tool,
    create_mcp_tools,
    create_remote_agent,
    remote_agent_as_tool,
    remote_card_as_tool,
)
from platform_ai_agent_framework.di import AgentFrameworkProvider
from platform_ai_agent_framework.hosting import (
    enable_observability,
    map_agent_a2a,
    map_agent_agui,
    register_agent,
    serve_agent_acp,
)
from platform_ai_agent_framework.models import (
    create_chat_client,
    create_chat_options,
    create_embedding_client,
)
from platform_ai_agent_framework.orchestration import (
    DEFAULT_MAX_ROUNDS,
    AgentTurn,
    OrchestrationResult,
    build_concurrent_workflow,
    build_group_chat_workflow,
    build_handoff_workflow,
    build_magentic_workflow,
    build_sequential_workflow,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_magentic,
    run_orchestration,
    run_sequential,
)
from platform_ai_agent_framework.streaming import agent_streamer
from platform_ai_agent_framework.workflows import (
    WorkflowRunner,
    orchestration_as_agent,
    workflow_as_agent,
)

__all__ = [
    "DEFAULT_MAX_ROUNDS",
    "LOCAL_AGENT_TOOL_SUFFIX",
    "REMOTE_AGENT_TOOL_SUFFIX",
    "AgentFrameworkEmbedder",
    "AgentFrameworkProvider",
    "AgentFrameworkTextGenerator",
    "AgentTurn",
    "OrchestrationResult",
    "WorkflowRunner",
    "agent_as_tool",
    "agent_streamer",
    "build_agent",
    "build_concurrent_workflow",
    "build_group_chat_workflow",
    "build_handoff_workflow",
    "build_magentic_workflow",
    "build_sequential_workflow",
    "create_chat_client",
    "create_chat_options",
    "create_embedding_client",
    "create_mcp_tool",
    "create_mcp_tools",
    "create_remote_agent",
    "enable_observability",
    "map_agent_a2a",
    "map_agent_agui",
    "orchestration_as_agent",
    "register_agent",
    "remote_agent_as_tool",
    "remote_card_as_tool",
    "run_concurrent",
    "run_group_chat",
    "run_handoff",
    "run_magentic",
    "run_orchestration",
    "run_sequential",
    "serve_agent_acp",
    "to_framework_messages",
    "workflow_as_agent",
]
