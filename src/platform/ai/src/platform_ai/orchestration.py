"""Orchestration vocabulary shared by every framework integration."""

from enum import StrEnum


class AgentOrchestrationType(StrEnum):
    """How several agents cooperate to answer one request."""

    NORMAL = "normal"
    SEQUENTIAL = "sequential"
    CONCURRENT = "concurrent"
    HANDOFF = "handoff"
    GROUP_CHAT = "group_chat"
    MAGENTIC = "magentic"


class UnsupportedOrchestrationError(NotImplementedError):
    """Raised when a framework has no implementation for an orchestration type."""

    def __init__(self, *, framework: str, orchestration: AgentOrchestrationType) -> None:
        super().__init__(f"{framework} does not support the '{orchestration.value}' orchestration.")
        self.framework = framework
        self.orchestration = orchestration
