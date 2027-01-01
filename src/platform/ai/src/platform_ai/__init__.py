"""Framework-neutral AI building blocks.

Settings, provider defaults, an agent registry with an HTTP discovery endpoint, A2A hosting and
client helpers, and MCP server/client helpers. The ``platform-ai-*`` packages add one framework
each (Pydantic AI, LangGraph, Microsoft Agent Framework) on top of these contracts.

Agent front ends are served from one neutral streaming contract (``AgentStreamer``): AG-UI over
HTTP, ACP over stdio, and A2UI surfaces carried through AG-UI.
"""

from platform_ai.a2a import (
    A2A_PROTOCOL_VERSION,
    AGENT_CARD_PATH,
    A2AAgentSpec,
    A2ASkill,
    TextAgentExecutor,
    TextRunner,
    agent_card_route,
    build_agent_card,
    map_a2a_agent,
    resolve_agent_card,
    send_a2a_text,
)
from platform_ai.a2ui import DEFAULT_PROTOCOL_VERSION as A2UI_PROTOCOL_VERSION
from platform_ai.a2ui import A2uiSupport
from platform_ai.acp import AcpStreamerAgent, prompt_text, run_acp_agent
from platform_ai.agui import (
    A2UI_ACTIVITY_TYPE,
    agui_events,
    agui_messages,
    map_agui_agent,
)
from platform_ai.chat_defaults import (
    MAX_OUTPUT_TOKENS,
    ChatDefaults,
    get_default_chat_defaults,
    get_provider_chat_defaults,
)
from platform_ai.di import AIProvider
from platform_ai.discovery import AgentDiscoveryCard, create_agent_discovery_router
from platform_ai.mcp import (
    McpClientOptions,
    McpClientRegistry,
    McpServerSpec,
    McpToolInfo,
    McpTransport,
    create_mcp_http_app,
    create_mcp_server,
    register_agent_as_mcp_tool,
)
from platform_ai.options import AIConfigurationError, AIOptions, ModelOptions, ProviderType
from platform_ai.orchestration import AgentOrchestrationType, UnsupportedOrchestrationError
from platform_ai.protocols import ChatMessage, ChatRole, Embedder, TextGenerator
from platform_ai.registry import AgentRegistry, RegisteredAgent
from platform_ai.streaming import (
    A2uiMessages,
    AgentStreamer,
    AgentStreamEvent,
    StateSnapshot,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    collect_text,
)

__all__ = [
    "A2A_PROTOCOL_VERSION",
    "A2UI_ACTIVITY_TYPE",
    "A2UI_PROTOCOL_VERSION",
    "AGENT_CARD_PATH",
    "MAX_OUTPUT_TOKENS",
    "A2AAgentSpec",
    "A2ASkill",
    "A2uiMessages",
    "A2uiSupport",
    "AIConfigurationError",
    "AIOptions",
    "AIProvider",
    "AcpStreamerAgent",
    "AgentDiscoveryCard",
    "AgentOrchestrationType",
    "AgentRegistry",
    "AgentStreamEvent",
    "AgentStreamer",
    "ChatDefaults",
    "ChatMessage",
    "ChatRole",
    "Embedder",
    "McpClientOptions",
    "McpClientRegistry",
    "McpServerSpec",
    "McpToolInfo",
    "McpTransport",
    "ModelOptions",
    "ProviderType",
    "RegisteredAgent",
    "StateSnapshot",
    "TextAgentExecutor",
    "TextDelta",
    "TextGenerator",
    "TextRunner",
    "ToolCallFinished",
    "ToolCallStarted",
    "UnsupportedOrchestrationError",
    "agent_card_route",
    "agui_events",
    "agui_messages",
    "build_agent_card",
    "collect_text",
    "create_agent_discovery_router",
    "create_mcp_http_app",
    "create_mcp_server",
    "get_default_chat_defaults",
    "get_provider_chat_defaults",
    "map_a2a_agent",
    "map_agui_agent",
    "prompt_text",
    "register_agent_as_mcp_tool",
    "resolve_agent_card",
    "run_acp_agent",
    "send_a2a_text",
]
