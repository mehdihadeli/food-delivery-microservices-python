"""HTTP endpoint that lists the registered agents."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from platform_ai.registry import AgentRegistry


class AgentDiscoveryCard(BaseModel):
    """Public summary of one agent."""

    name: str = Field(description="Agent name.")
    description: str | None = Field(default=None, description="What the agent does.")


def create_agent_discovery_router(registry: AgentRegistry, *, path: str) -> APIRouter:
    """Build a router with ``GET {path}`` returning the registered agents.

    Args:
        registry: Registry that is read on every request, so late registrations are visible.
        path: Route prefix, for example ``"/agents"``.
    """
    router = APIRouter(prefix=path, tags=["agents"])

    @router.get(
        "",
        name="GetAgents",
        response_model_exclude_none=True,
    )
    async def get_agents() -> list[AgentDiscoveryCard]:
        return [
            AgentDiscoveryCard(name=item.name, description=item.description) for item in registry
        ]

    return router
